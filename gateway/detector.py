#!/usr/bin/env python3
"""场景A · 异常检测服务：温湿度 z-score + 跌倒标志，写告警表 + 推送（带冷却防洪泛）"""
import json
import time
import statistics
import paho.mqtt.client as mqtt
import pymysql

import config

MQTT_BROKER = config.get('MQTT_BROKER', 'localhost')
MQTT_TOPIC = config.TOPIC_SENSORS
MQTT_USER = config.MQTT_USER
MQTT_PASS = config.MQTT_PASSWORD
DB = config.DB

SERVERCHAN_KEY = ''

WINDOW = 60
TEMP_ABS = 3.0
HUMI_ABS = 15.0
COOLDOWN = 30          # 同类型告警冷却（秒），防冷启动/突变洪泛

temps, humis = [], []
last_alarm = {}        # type -> 上次告警时间
last_temp = None       # 上次处理的温湿度（去重：DHT11 1Hz，帧 50Hz，避免窗口存重复值）
last_humi = None

def save_alarm(atype, detail):
    try:
        conn = pymysql.connect(**DB)
        cur = conn.cursor()
        cur.execute("INSERT INTO alarm (type, detail) VALUES (%s, %s)", (atype, detail))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[告警落库失败] {e}", flush=True)

def push(title, desp):
    if not SERVERCHAN_KEY:
        return
    import urllib.request, urllib.parse
    try:
        url = f"https://sctapi.ftqq.com/{SERVERCHAN_KEY}.send"
        data = urllib.parse.urlencode({'title': title, 'desp': desp}).encode()
        urllib.request.urlopen(url, data=data, timeout=5)
    except Exception as e:
        print(f"[推送失败] {e}", flush=True)

def raise_alarm(atype, detail, title):
    """带冷却的告警（防洪泛）"""
    now = time.time()
    if now - last_alarm.get(atype, 0) < COOLDOWN:
        return
    last_alarm[atype] = now
    print(f"[告警] {detail}", flush=True)
    save_alarm(atype, detail)
    push(title, detail)

last_feed = {}         # metric -> 上次入窗口时间（时间节流）

def check(metric_name, values, new_val, abs_th, atype):
    now = time.time()
    if now - last_feed.get(metric_name, 0) < 1.0:
        return                      # 每秒最多入一次（把 50Hz 降采样到 1Hz）
    last_feed[metric_name] = now
    values.append(new_val)
    if len(values) > WINDOW:
        values.pop(0)
    if len(values) < 20:
        return
    mean = statistics.mean(values[:-1])
    std = statistics.stdev(values[:-1])
    dev = new_val - mean
    threshold = max(3 * std, abs_th)
    if abs(dev) > threshold:
        values.pop()
        raise_alarm(atype, f"{metric_name}异常: {new_val:.1f}（偏离{dev:+.1f}，阈值±{threshold:.1f}）", "宿舍环境告警")

def on_connect(client, userdata, flags, rc):
    print(f"[检测] 已连接 rc={rc}", flush=True)
    client.subscribe(MQTT_TOPIC)

def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode())
        # 跌倒（测试阶段：每次冲击都报，不走冷却）
        if data.get('fall') == 1:
            print("[告警] 疑似跌倒！", flush=True)
            save_alarm("跌倒", "检测到剧烈冲击，疑似跌倒")
            push("跌倒告警", "端侧检测到剧烈冲击，疑似跌倒")
            return
        temp, humi = data.get('temp'), data.get('humi')
        if temp is None or humi is None:
            return
        temp, humi = float(temp), float(humi)
        if temp <= 0 or humi <= 0:      # 忽略非法 0 值（DHT11 未就绪）
            return
        check("温度", temps, temp, TEMP_ABS, "温度异常")
        check("湿度", humis, humi, HUMI_ABS, "湿度异常")
    except Exception as e:
        print(f"[检测异常] {e}", flush=True)

client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message
client.username_pw_set(MQTT_USER, MQTT_PASS)
client.connect(MQTT_BROKER, 1883, keepalive=60)
print("[异常检测] 运行中...", flush=True)
client.loop_forever()
