#!/usr/bin/env python3
"""端侧 / 训练端 / 复核端共用的 24 维朝向无关时序特征。

⚠️ 特征契约：本函数定义必须与固件 C 实现（firmware/Core/Src 中的 gesture_extract）
   以及训练脚本保持一致，否则端云级联会出现"端侧恒判同一类"的退化。

每轴 4 维（顺序固定）: [方差 var, 峰峰值 ptp, 平均绝对差分 mad, 过零率 zcr]
"""
import numpy as np

T, C, NF = 50, 6, 24          # 窗口长度 / 轴数 / 特征维数


def window_features(win):
    """win: (T, C) 数组 → 24 维 float32 特征向量。"""
    f = []
    for c in range(C):
        s = win[:, c]
        mean = s.mean()
        f.append(s.var())                        # 方差
        f.append(s.max() - s.min())              # 峰峰值
        f.append(np.abs(np.diff(s)).mean())      # 平均绝对差分
        z = np.sign(s - mean)
        f.append(np.sum(z[1:] != z[:-1]) / (T - 1))  # 过零率
    return np.array(f, dtype=np.float32)
