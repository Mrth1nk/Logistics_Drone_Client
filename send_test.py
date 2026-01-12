from pymavlink import mavutil
import time




SERIAL_PORT = '/dev/ttyACM0'
BAUDRATE = 57600

master = mavutil.mavlink_connection(
    SERIAL_PORT,
    baud = BAUDRATE,
    source_system = 1,
    soutce_component = 1,
    dialect = 'ardupilotmega',
    force_mavlink2 = True,
    use_native = False
)


print("\nWaiting Heartbeat...")
hb = master.wait_heartbeat()

def upload_waypoints_mavlink2(wps):
    count = len(wps)

    print(f"{count} waypoints")

    print("clearing all mission\n")
    master.mav.mission_clear_all_send(
        master.target_system,
        master.target_component,
    )
    time.sleep(0.5)

    print("Sending mission\n")
    master.mav.mission_count_send(
        master.target_system,
        master.target_component,
        count,
        
    )

    while True:
        msg = master.recv_match(blocking = True, timeout = 10)
        if msg is None:
            print("Timeout!")
            return
        msg_type = msg.get_type()
        print("receive from FC:", msg)

        if msg_type.startswith("MISSION_REQUEST"):
            seq = msg.seq
            print(f"ask for waypoints seq={seq}")
            wp = wps[seq]

            master.mav.mission_item_int_send(
                master.target_system,
                master.target_component,
                seq,
                mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT,
                mavutil.mavlink.MAV_CMD_NAV_WAYPOINT,
                1 if seq == 0 else 0,
                1,
                0, 2, 0, 0,
                int(wp["lat"] * 1e7),
                int(wp["lng"] * 1e7),
                float(wp["alt"]),
                
            )

            print(f"Successful!")
   
        elif msg_type == "MISSION_ACK":
            print("\nFC comfirm MISSION_ACK mssion succeed!")

if __name__ == "__main__":
    print("\nPlease input waypoint:")
    lat = float(input("LAT:"))
    lng = float(input("LNG:"))
    alt = float(input("ALT:"))

    
    home_wp = {
        "lat": 37.114514,
        "lng": 114.779799,
        "alt":0
    }
    user_wp = {
        "lat": lat,
        "lng": lng,
        "alt": alt
    }
    waypoints = [home_wp, user_wp]

    upload_waypoints_mavlink2(waypoints)
