#!/usr/bin/env python3
"""
端-边-云项目 · 边缘网关
功能：读 F103 串口数据（JSON 帧）→ 解析 → 通过 MQTT 转发上云
依赖：pyserial, paho-mqtt
"""
import serial
import json
import time
import sys
import paho.mqtt.client as mqtt
from recorder import Recorder

# 关键：Windows 控制台默认 GBK，遇到乱码字符会崩溃；强制 UTF-8 容错
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# ===== 配置区（优先环境变量/.env，见 config.py 与 .env.example）=====
import config
SERIAL_PORT = config.SERIAL_PORT            # CH340 串口
BAUD = config.SERIAL_BAUD
MQTT_BROKER = config.get('MQTT_BROKER', 'localhost')  # 云端 mosquitto（由 .env 的 MQTT_BROKER 配置）
MQTT_PORT = config.MQTT_PORT
MQTT_USER = config.MQTT_USER
MQTT_PASS = config.MQTT_PASSWORD
MQTT_TOPIC = config.TOPIC_SENSORS           # 发布主题
TOPIC_CONFIRM = config.TOPIC_CONFIRM        # 订阅：云端复核结果
# ==================

ser = None   # 全局串口（供 MQTT 回调写回）

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print(f"[MQTT] 已连接 broker {MQTT_BROKER}:{MQTT_PORT}")
        client.subscribe(TOPIC_CONFIRM)   # 订阅云端复核结果
        print(f"[MQTT] 已订阅 {TOPIC_CONFIRM}（等待云端正回）")
    else:
        print(f"[MQTT] 连接失败 rc={rc}")

def on_message(client, userdata, msg):
    """收到云端复核结果 -> 下发串口给 F103"""
    try:
        d = json.loads(msg.payload.decode())
        idx = d.get('idx')
        if idx is not None and ser is not None:
            ser.write(f"C:{idx}\n".encode())
            print(f"[下发端侧] 云端确认={d.get('confirmed')} -> C:{idx}")
    except Exception as e:
        print(f"[下发失败] {e}")

def parse_frame(raw):
    """解析一帧串口文本为 dict。

    支持格式：
      1) JSON 帧：  {"temp":25, "ax":-15424, ...}
      2) CSV 帧：
         10 字段 temp,humi,ax,ay,az,gx,gy,gz,gesture,fall
          9 字段 temp,humi,ax,ay,az,gx,gy,gz,gesture
          7 字段 ax,ay,az,gx,gy,gz,gesture
          6 字段 ax,ay,az,gx,gy,gz
    其中六轴原始数据带 +32768 偏移，此处还原为有符号原值。
    解析失败返回 None。
    """
    raw = raw.strip()
    if not raw:
        return None

    if raw.startswith('{'):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    if raw.count(',') not in (5, 6, 8, 9):
        return None
    try:
        v = [int(x) for x in raw.split(',')]
    except ValueError:
        return None

    if len(v) == 10:
        d = {"temp": v[0], "humi": v[1],
             "ax": v[2] - 32768, "ay": v[3] - 32768, "az": v[4] - 32768,
             "gx": v[5] - 32768, "gy": v[6] - 32768, "gz": v[7] - 32768}
        if v[8] != 255:
            d["gesture"] = v[8]
        if v[9] == 1:
            d["fall"] = 1
        return d
    if len(v) == 9:
        d = {"temp": v[0], "humi": v[1],
             "ax": v[2] - 32768, "ay": v[3] - 32768, "az": v[4] - 32768,
             "gx": v[5] - 32768, "gy": v[6] - 32768, "gz": v[7] - 32768}
        if v[8] != 255:
            d["gesture"] = v[8]
        return d
    if len(v) == 7:
        d = {"ax": v[0] - 32768, "ay": v[1] - 32768, "az": v[2] - 32768,
             "gx": v[3] - 32768, "gy": v[4] - 32768, "gz": v[5] - 32768}
        if v[6] != 255:
            d["gesture"] = v[6]
        return d
    return {"ax": v[0] - 32768, "ay": v[1] - 32768, "az": v[2] - 32768,
            "gx": v[3] - 32768, "gy": v[4] - 32768, "gz": v[5] - 32768}


def main():
    global ser
    rec = Recorder()   # 本地落地（训练集来源，标签见 data/label.txt）
    # 打开串口
    try:
        ser = serial.Serial(SERIAL_PORT, BAUD, timeout=1)
        print(f"[串口] 已打开 {SERIAL_PORT} @ {BAUD}")
    except Exception as e:
        print(f"[串口] 打开失败: {e}")
        return

    # 连接 MQTT
    client = mqtt.Client()
    client.on_connect = on_connect
    client.on_message = on_message
    client.username_pw_set(MQTT_USER, MQTT_PASS)
    try:
        client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
        client.loop_start()
    except Exception as e:
        print(f"[MQTT] 连接异常（broker 可能未启动）: {e}")
        print("[提示] 本地测试需先启动 mosquitto；上云则改 MQTT_BROKER 为服务器 IP")

    print("[网关] 运行中，Ctrl+C 退出...")
    try:
        while True:
            line = ser.readline()
            if line:
                raw = line.decode('utf-8', errors='replace').strip()
                if not raw:
                    continue
                data = parse_frame(raw)
                if data is not None:
                    client.publish(MQTT_TOPIC, json.dumps(data))
                    n = rec.write(data)
                    if n % 250 == 0:
                        print(f"[网关] 已转发并本地存 {n} 帧 | 当前标签={rec.label()}", flush=True)
                else:
                    print(f"[丢弃] 无法解析: {raw[:40]!r}", flush=True)
    except KeyboardInterrupt:
        print("\n[网关] 停止")
    finally:
        ser.close()
        client.loop_stop()
        client.disconnect()

if __name__ == '__main__':
    main()
