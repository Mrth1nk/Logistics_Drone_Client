# 5G Remote Connection - Drone Client

用于通过 TCP 接收任务并使用 MAVLink 上传航点，同时周期性上报位置信息。

## 功能
- MAVLink 任务上传 (MISSION_* )
- 位置上报 (GLOBAL_POSITION_INT -> TCP JSON)
- TCP 任务接收与断线重连

## 环境要求
- Python 3.8+
- pymavlink

## 安装依赖
```bash
pip install -r requirements.txt
```

## 配置
在 `client.py` 中修改以下参数：
- `SERVER_IP`: TCP 服务器 IP/域名（不要带 `http://` 或 `https://`）
- `SERVER_PORT`: TCP 端口
- `SERIAL_PORT`: 飞控串口设备，如 `/dev/ttyACM0`
- `BAUDRATE`: 串口波特率

## 运行
```bash
python client.py
```

## 任务发送测试
```bash
python send_test.py
```

## TCP JSON 协议
- 任务下发（客户端接收）：
```json
{
  "type": "mission",
  "home_wp": {"lat": 37.114514, "lng": 114.779799, "alt": 0},
  "user_wp": {"lat": 37.000000, "lng": 114.000000, "alt": 50}
}
```

- 位置上报（客户端发送）：
```json
{
  "type": "position",
  "lat": 37.114514,
  "lng": 114.779799,
  "alt": 12.3
}
```

## 目录结构
- `client.py`: 主客户端（MAVLink + TCP）
- `send_test.py`: MAVLink 任务上传测试脚本

## systemd 自启动（可选）
如需开机自启动，可在 `/etc/systemd/system/client.service` 配置服务。

4G 模块拨号脚本示例路径：`/usr/local/bin/l610_start.sh`

## 许可证
MIT License
