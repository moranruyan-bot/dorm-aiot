#!/usr/bin/env python3
"""
本地数据集录制器（边缘侧落地，训练集来源）
- 每次收到一帧就追加到 data/raw.csv
- 标签从 data/label.txt 实时读取（改文件即可切换场景，不用重启网关）
- 用途：为云端 XGBoost 异常检测积累「正常/异常」带标注数据
"""
import os
import time

COLS = ['temp', 'humi', 'ax', 'ay', 'az', 'gx', 'gy', 'gz', 'gesture', 'fall']


class Recorder:
    def __init__(self, out_csv=None, label_file=None):
        base = os.path.dirname(os.path.abspath(__file__))
        self.out = out_csv or os.path.join(base, 'data', 'raw.csv')
        self.label_file = label_file or os.path.join(base, 'data', 'label.txt')
        os.makedirs(os.path.dirname(self.out), exist_ok=True)
        self._label = 'idle'
        self._label_ts = 0.0
        self._n = 0
        if not os.path.exists(self.out):
            with open(self.out, 'w', encoding='utf-8') as f:
                f.write('ts,label,' + ','.join(COLS) + '\n')

    def label(self):
        """每 2 秒重新读一次标签文件"""
        now = time.time()
        if now - self._label_ts > 2.0:
            self._label_ts = now
            try:
                with open(self.label_file, encoding='utf-8') as f:
                    v = f.read().strip()
                if v:
                    self._label = v
            except FileNotFoundError:
                pass
        return self._label

    def write(self, d):
        ts = time.strftime('%Y-%m-%d %H:%M:%S')
        row = [ts, self.label()] + [str(d.get(c, '')) for c in COLS]
        with open(self.out, 'a', encoding='utf-8') as f:
            f.write(','.join(row) + '\n')
        self._n += 1
        return self._n

    @property
    def count(self):
        return self._n
