import socket
import threading
import time
import json
from queue import Queue, Empty
from pymavlink import mavutil

# -------------------------
# 配置区域（请按需修改）
# -------------------------
SERVER_IP = "http://8.130.130.28"
SERVER_PORT = 3000

SERIAL_PORT = "/dev/ttyACM0"
BAUDRATE = 115200


# -------------------------
# 队列：跨线程事件传递
# -------------------------
tcp_task_queue = Queue()          # 从 TCP 收到的任务 JSON
mission_event_queue = Queue()     # 从 MAVLink（飞控）收到的任务相关事件
position_queue = Queue()          # GLOBAL_POSITION_INT 推流


# -------------------------
# 连接 MAVLink（串口）
# -------------------------
master = mavutil.mavlink_connection(
    SERIAL_PORT,
    baud=BAUDRATE,
    autoreconnect=True,
    source_system=255,
    source_component=1,
    force_connected=True
)

print("✔ MAVLink Serial Connected!")

# 启动位置推流
master.mav.request_data_stream_send(
    master.target_system,
    master.target_component,
    mavutil.mavlink.MAV_DATA_STREAM_POSITION,
    5,   # 5Hz
    1
)


# ============================================================
# 1) MAVLink 主线程：唯一读取串口的地方（绝不允许其他线程读 master）
# ============================================================
def mavlink_reader():
    while True:
        msg = master.recv_msg()
        if msg is None:
            continue

        mtype = msg.get_type()

        # 推送位置信息（可选）
        if mtype == "GLOBAL_POSITION_INT":
            position_queue.put(msg)

        # 推送任务相关事件
        elif mtype.startswith("MISSION_REQUEST") or mtype == "MISSION_ACK":
            mission_event_queue.put(msg)


# ============================================================
# 2) 上传任务流程 —— 完全复制 send_test.py 的逻辑（100% 可用）
# ============================================================
def upload_mission(obj):
    print("\n================== 开始上传任务 ==================")

    home = obj["home_wp"]
    user = obj["user_wp"]

    mission = [
        {"lat": home["lat"], "lng": home["lng"], "alt": home["alt"]},     # seq 0
        {"lat": user["lat"], "lng": user["lng"], "alt": user["alt"]},     # seq 1
    ]
    total = len(mission)

    # ---------- STEP 1：清空任务 ----------
    print("→ 发送 MISSION_CLEAR_ALL")
    master.mav.mission_clear_all_send(
        master.target_system,
        master.target_component
    )

    # 等 ACK（send_test.py 的严格行为）
    while True:
        ev = mission_event_queue.get()
        if ev.get_type() == "MISSION_ACK":
            print(f"✔ 清空任务成功 (ACK result={ev.type})")
            break

    # ---------- STEP 2：发送任务数量 ----------
    print(f"→ 发送 MISSION_COUNT: {total}")
    master.mav.mission_count_send(
        master.target_system,
        master.target_component,
        total
    )

    # ---------- STEP 3：等待 REQUEST 并逐个发送航点 ----------
    expect_seq = 0

    while True:
        ev = mission_event_queue.get()
        etype = ev.get_type()

        # 请求航点
        if etype.startswith("MISSION_REQUEST"):
            seq = ev.seq
            print(f"→ 飞控请求 MISSION_REQUEST seq={seq}")

            if seq != expect_seq:
                print(f"⚠ WARNING：飞控请求 seq={seq} 但预期为 {expect_seq}，自动调整")
                expect_seq = seq

            wp = mission[seq]

            master.mav.mission_item_int_send(
                master.target_system,
                master.target_component,
                seq,
                mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT,
                mavutil.mavlink.MAV_CMD_NAV_WAYPOINT,
                1 if seq == 0 else 0,  # seq=0，标记为当前航点
                1,                    # autocontinue
                0, 2, 0, 0,
                int(wp["lat"] * 1e7),
                int(wp["lng"] * 1e7),
                float(wp["alt"])
            )

            print(f"✔ 已发送航点 seq={seq}")
            expect_seq += 1
            continue

        # 写入完成
        elif etype == "MISSION_ACK":
            print(f"✔ 飞控确认任务上传完成 (ACK result={ev.type})")
            print("================== 上传成功 ==================\n")
            return


# ============================================================
# 3) TCP Reader：只负责接收 JSON，不与 MAVLink 接触
# ============================================================
def tcp_reader():
    global sock

    while True:
        try:
            data = sock.recv(2048)
            if not data:
                print("TCP 断开，重连中...")
                connect_tcp()
                continue

            print("收到 TCP JSON:", data)
            tcp_task_queue.put(data)

        except Exception as e:
            print("TCP 错误:", e)
            time.sleep(2)
            connect_tcp()


# ============================================================
# 4) TCP Task Handler：执行 JSON 的任务
# ============================================================
def tcp_task_handler():
    while True:
        raw = tcp_task_queue.get()
        try:
            obj = json.loads(raw.decode())

            if obj["type"] == "mission":
                upload_mission(obj)

        except Exception as e:
            print("任务执行异常:", e)


# ============================================================
# 5) TCP 连接
# ============================================================
def connect_tcp():
    global sock
    while True:
        try:
            sock = socket.socket()
            sock.connect((SERVER_IP, SERVER_PORT))
            print("✔ TCP 已连接服务器")
            return
        except Exception as e:
            print("TCP 连接失败，重试中:", e)
            time.sleep(2)


# ============================================================
# 程序入口
# ============================================================
connect_tcp()

def position_pusher():
    last_send = 0

    while True:
        try:
            msg = position_queue.get(timeout=1)

            # 限速：2Hz 推流，防止刷爆 TCP
            now = time.time()
            if now - last_send < 0.5:
                continue
            last_send = now

            # 室内时 lat/lon = 0，是否推由你决定
            lat = msg.lat / 1e7
            lon = msg.lon / 1e7
            alt = msg.relative_alt / 1000.0  # mm → m

            payload = {
                "type": "position",
                "lat": lat,
                "lng": lon,
                "alt": alt,
            }

            try:
                sock.sendall((json.dumps(payload) + "\n").encode())
            except Exception as e:
                print("位置推流失败:", e)

        except Empty:
            continue


# 启动 MAVLink 主循环（唯一读串口者）
threading.Thread(target=mavlink_reader, daemon=True).start()

# 启动 TCP 收包线程
threading.Thread(target=tcp_reader, daemon=True).start()

# 启动任务处理线程
threading.Thread(target=tcp_task_handler, daemon=True).start()


threading.Thread(target=position_pusher, daemon=True).start()


print("系统已启动，等待任务...")

while True:
    time.sleep(1)
