#!/usr/bin/env python3
"""
端云级联推理 · 云端复核服务（第二级）
- 订阅原始六轴流，累积 50 帧窗口
- 云端模型: XGBoost(梯度提升树, 与端侧 MLP 不同范式, 测试集96%)
- 时序确认：连续 N 次一致才"确认"，消除端侧瞬时误判
- 发布确认结果 -> dorm/gesture_confirmed
"""
import json
import os
import time
import collections
import numpy as np
import xgboost as xgb
import paho.mqtt.client as mqtt

import config

MQTT_BROKER = config.get('MQTT_BROKER', 'localhost')
MQTT_USER = config.MQTT_USER
MQTT_PASS = config.MQTT_PASSWORD
TOPIC_IN = config.TOPIC_SENSORS
TOPIC_OUT = config.TOPIC_CONFIRM
NAMES = ['wave', 'circle', 'nod', 'flip', 'still']
T, C = 50, 6
CONFIRM_N = 3

MODEL_PATH = os.environ.get('XGB_MODEL_PATH',
                            os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model_xgb.ubj'))
BOOSTER = xgb.Booster()
BOOSTER.load_model(MODEL_PATH)

buf = collections.deque(maxlen=T)
hist = collections.deque(maxlen=CONFIRM_N)
last_confirmed = -1
last_infer = 0.0        # 上次推理时间（节流：每秒最多推理一次，避免 50Hz 狂跑 XGBoost）
last_beat = 0.0         # 上次心跳打印时间（每 5 秒打印一次，证明模型在持续推理）

from features import window_features as feats   # 与端侧 C / 训练端共用，保证特征契约

def infer(win):
    d = xgb.DMatrix(feats(win).reshape(1, -1))
    return int(BOOSTER.predict(d)[0])

def on_connect(client, userdata, flags, rc):
    print(f"[云端复核] 已连接 rc={rc}", flush=True)
    client.subscribe(TOPIC_IN)

def on_message(client, userdata, msg):
    global last_confirmed, last_infer, last_beat
    try:
        d = json.loads(msg.payload.decode())
        if 'ax' not in d:
            return
        buf.append([d['ax'], d['ay'], d['az'], d['gx'], d['gy'], d['gz']])
        if len(buf) < T:
            return
        now = time.time()
        if now - last_infer < 1.0:
            return                              # 节流：每秒最多推理一次
        last_infer = now
        cloud_g = infer(np.array(buf, dtype=np.float32))
        hist.append(cloud_g)
        edge_g = d.get('gesture', -1)
        edge_name = NAMES[edge_g] if 0 <= edge_g < len(NAMES) else "?"

        # 心跳：每 5 秒打印一次，证明云端模型在持续推理（否则只在结果变化时才输出）
        if now - last_beat >= 5.0:
            last_beat = now
            print(f"[推理心跳] 云端(xgb)={NAMES[cloud_g]} | 端侧={edge_name}", flush=True)

        if len(hist) == CONFIRM_N and len(set(hist)) == 1:
            if cloud_g != last_confirmed:
                last_confirmed = cloud_g
                out = {"confirmed": NAMES[cloud_g], "idx": cloud_g,
                       "edge": edge_name,
                       "agree": (cloud_g == edge_g), "model": "xgb"}
                client.publish(TOPIC_OUT, json.dumps(out))
                print(f"[确认] 云端(xgb)={NAMES[cloud_g]} 端侧={out['edge']} "
                      f"{'一致' if out['agree'] else '不一致(以云端为准)'}", flush=True)
    except Exception as e:
        print(f"[复核异常] {e}", flush=True)

client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message
client.username_pw_set(MQTT_USER, MQTT_PASS)
client.connect(MQTT_BROKER, 1883, keepalive=60)
print("[云端复核] 运行中 (XGBoost)...", flush=True)
client.loop_forever()
