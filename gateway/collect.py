#!/usr/bin/env python3
"""
手势数据采集 v5
- 每样本立即存盘 + 断点续采（重跑自动接着采，不重头）
- 全 0 检测：接线松动时暂停，修好按回车重采本次
- Ctrl+C 保存退出
"""
import serial
import numpy as np
import time
import os

PORT = 'COM6'
BAUD = 115200
GESTURES = ['wave', 'circle', 'nod', 'flip', 'still']
GUIDE = {
    'wave':   '手腕左右快速摆动',
    'circle': '手腕画小圆',
    'nod':    '上下小幅点头',
    'flip':   '手腕翻转 180 度',
    'still':  '放稳不动',
}
SAMPLES_PER = 25
WINDOW = 50
BASE = os.path.dirname(os.path.abspath(__file__))
XPATH = os.path.join(BASE, 'X_gesture.npy')
YPATH = os.path.join(BASE, 'y_gesture.npy')

def read_window(ser):
    ser.reset_input_buffer()          # 清空准备期间堆积的旧帧
    frames = []
    while len(frames) < WINDOW:
        line = ser.readline()
        if not line:
            continue
        parts = line.decode(errors='replace').strip().split(',')
        if len(parts) == 6:
            try:
                frames.append([int(x) - 32768 for x in parts])
            except ValueError:
                continue
    return frames

def main():
    try:
        ser = serial.Serial(PORT, BAUD, timeout=1)
    except Exception as e:
        print(f"[错误] 打不开 {PORT}: {e}"); return

    # 断点续采：载入已有数据
    X, y = [], []
    if os.path.exists(XPATH) and os.path.exists(YPATH):
        X = list(np.load(XPATH))
        y = list(np.load(YPATH))
        if len(X) > 0:
            print(f"[续采] 已有 {len(X)} 样本，将接着采", flush=True)
    counts = [0] * len(GESTURES)
    for lab in y:
        counts[int(lab)] += 1

    print("=" * 52, flush=True)
    print("  手势采集 v5 · 每类 25 次（支持断点续采）", flush=True)
    print("=" * 52, flush=True)

    try:
        for gi, g in enumerate(GESTURES):
            if counts[gi] >= SAMPLES_PER:
                print(f"\n{g} 已完成 ({counts[gi]}/{SAMPLES_PER})，跳过", flush=True)
                continue
            print(f"\n{'#' * 52}", flush=True)
            print(f"###  {g.upper()}  —— {GUIDE[g]}", flush=True)
            print(f"{'#' * 52}", flush=True)
            si = counts[gi]
            while si < SAMPLES_PER:
                print(f"\n  [{g}] 第 {si+1}/{SAMPLES_PER} 次 —— 准备...", flush=True)
                time.sleep(3.0)
                print(f"  >>>>>> 现在做【{g}】！！！（{GUIDE[g]}）", flush=True)
                frames = read_window(ser)
                arr = np.array(frames, dtype=np.int16)
                if np.abs(arr).max() < 5:
                    print("  ⚠⚠ 数据全 0！检查 MPU6050 接线（SCL/SDA/VCC/GND）。", flush=True)
                    input("     修好后按【回车】重采本次... ")
                    continue
                X.append(frames)
                y.append(gi)
                # 立即存盘（断点续采）
                np.save(XPATH, np.array(X, dtype=np.int16))
                np.save(YPATH, np.array(y, dtype=np.int8))
                print(f"  ✓ 完成（累计 {len(X)}）", flush=True)
                si += 1
    except KeyboardInterrupt:
        print("\n\n[中断] 已保存当前进度", flush=True)
    finally:
        ser.close()

    print(f"\n完成！共 {len(X)} 样本 -> {XPATH}", flush=True)

if __name__ == '__main__':
    main()
