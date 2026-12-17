#!/usr/bin/env python3
"""
从 gateway.log 抢救原始传感器数据（云端被误删后的本地兜底）
日志行格式: [发布] dorm/sensors -> {'temp': 25, 'humi': 85, 'ax': -15302, ...}
输出: data/raw_recovered.npy  (float32, 列为 temp,humi,ax,ay,az,gx,gy,gz,gesture,fall)
用法: python recover_log.py [日志路径]
"""
import ast
import os
import re
import sys
import numpy as np

LOG = sys.argv[1] if len(sys.argv) > 1 else 'gateway.log'
OUT_DIR = 'data'
OUT = os.path.join(OUT_DIR, 'raw_recovered.npy')

PAT = re.compile(r"\[发布\]\s+\S+\s+->\s+(\{.*\})")
COLS = ['temp', 'humi', 'ax', 'ay', 'az', 'gx', 'gy', 'gz', 'gesture', 'fall']

rows = []
bad = 0
with open(LOG, encoding='utf-8', errors='replace') as f:
    for line in f:
        m = PAT.search(line)
        if not m:
            continue
        try:
            d = ast.literal_eval(m.group(1))
        except Exception:
            bad += 1
            continue
        rows.append([d.get(c, 0) for c in COLS])

if not rows:
    print('[恢复] 没找到任何数据帧，检查日志路径')
    sys.exit(1)

arr = np.asarray(rows, dtype=np.float32)
os.makedirs(OUT_DIR, exist_ok=True)
np.save(OUT, arr)
print(f'[恢复] 解析成功 {arr.shape[0]} 帧，丢弃残缺 {bad} 行')
print(f'[恢复] 已保存 -> {OUT}  shape={arr.shape}')
print(f'[恢复] 温度范围 {arr[:, 0].min():.0f}~{arr[:, 0].max():.0f}℃  '
      f'湿度 {arr[:, 1].min():.0f}~{arr[:, 1].max():.0f}%')
print(f'[恢复] 加速度 az 范围 {arr[:, 4].min():.0f}~{arr[:, 4].max():.0f} (1g=16384)')
