#!/usr/bin/env python3
"""云端订阅者：订阅 dorm/sensors，数据写 MySQL（每秒最多1条，降采样）"""
import json
import time
import paho.mqtt.client as mqtt
import pymysql
import config

MQTT_BROKER = config.get('MQTT_BROKER', 'localhost')
MQTT_TOPIC = config.TOPIC_SENSORS
MQTT_USER = config.MQTT_USER
MQTT_PASS = config.MQTT_PASSWORD

DB_HOST = config.DB['host']
DB_USER = config.DB['user']
DB_PASS = config.DB['password']
DB_NAME = config.DB['database']

_conn = None

def get_conn():
    """持久连接（避免每帧新建连接的开销）"""
    global _conn
    if _conn is None:
        _conn = pymysql.connect(host=DB_HOST, user=DB_USER, password=DB_PASS,
                                database=DB_NAME, autocommit=True)
    return _conn

def save(data):
    global _conn
    try:
        cur = get_conn().cursor()
        cur.execute(
            "INSERT INTO sensor_data "
            "(temp, humi, ax, ay, az, gx, gy, gz, gesture, fall) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (data.get('temp'), data.get('humi'),
             data.get('ax'), data.get('ay'), data.get('az'),
             data.get('gx'), data.get('gy'), data.get('gz'),
             data.get('gesture'), data.get('fall'))
        )
        cur.close()
    except Exception as e:
        print(f"[落库失败] {e}", flush=True)
        try:
            _conn = None      # 连接坏了，下次重连
        except Exception:
            pass

def on_connect(client, userdata, flags, rc):
    print(f"[订阅] 已连接 rc={rc}")
    client.subscribe(MQTT_TOPIC)

last_save = 0.0

def on_message(client, userdata, msg):
    global last_save
    try:
        now = time.time()
        if now - last_save < 1.0:
            return          # 每秒最多存一条（50Hz 降采样，减轻 2C2G 服务器压力）
        last_save = now
        data = json.loads(msg.payload.decode())
        save(data)
    except Exception as e:
        print(f"[解析失败] {e}", flush=True)

client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message
client.username_pw_set(MQTT_USER, MQTT_PASS)
client.connect(MQTT_BROKER, 1883, keepalive=60)
print("[落库服务] 运行中，Ctrl+C 退出...")
client.loop_forever()
