#!/usr/bin/env python3
"""
端侧时序手势模型 v2 · 训练 + INT8 量化 + 导出 C
改进：① 特征加 ZCR(过零率) ② 数据增强 ③ 训练/测试划分(诚实评估)
特征(每轴7个): mean, var, min, max, ptp, mad, zcr
"""
import os
import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
np.random.seed(42)
GESTURES = ['wave', 'circle', 'nod', 'flip', 'still']
T, C = 50, 6
NF = C * 4            # 4维/轴：方差/峰峰值/平均差分/过零率（均为朝向无关的动态特征）
HID = 32
NCLS = len(GESTURES)

X = np.load(os.path.join(BASE, 'X_gesture.npy')).astype(np.float32)  # (N,50,6)
y = np.load(os.path.join(BASE, 'y_gesture.npy')).astype(np.int64)
print(f"数据 X{X.shape} y{y.shape}")

# ---------- 特征提取（与端侧 C 代码一致；共用 features.py 保证特征契约）----------
from features import window_features as feats      # noqa: E402  (须与 firmware 的 C 实现一致)

# ---------- 数据增强 ----------
def augment(win):
    out = [win]
    # 加噪声
    out.append(win + np.random.randn(*win.shape).astype(np.float32) * 500)
    # 时间平移
    out.append(np.roll(win, 5, axis=0))
    out.append(np.roll(win, -5, axis=0))
    # 幅度缩放
    out.append(win * 0.9)
    out.append(win * 1.1)
    return out

Xa, ya = [], []
for w, lab in zip(X, y):
    for ww in augment(w):
        Xa.append(ww); ya.append(lab)
Xa = np.array(Xa, dtype=np.float32); ya = np.array(ya, dtype=np.int64)
print(f"增强后 {Xa.shape}")

F = np.array([feats(w) for w in Xa])
# 归一化参数（只用原始数据统计，避免增强污染）
F0 = np.array([feats(w) for w in X])
Fmu = F0.mean(axis=0); Fsd = F0.std(axis=0) + 1e-6
Fn = (F - Fmu) / Fsd

# ---------- 训练/测试划分（按原始样本，避免增强泄漏）----------
N0 = len(X)
idx = np.random.permutation(N0)
n_tr = int(N0 * 0.8)
# 每个原始样本对应 6 个增强样本
def expanded_indices(orig_idx):
    out = []
    for i in orig_idx:
        out += [i*6 + k for k in range(6)]
    return out
tr = expanded_indices(idx[:n_tr])
te = expanded_indices(idx[n_tr:])
# 保存"原始样本"的测试集索引，供 analyze_quant.py 复现同一测试集
np.save(os.path.join(BASE, 'test_idx.npy'), idx[n_tr:])

W1 = (np.random.randn(NF, HID) * 0.1).astype(np.float32); b1 = np.zeros(HID, np.float32)
W2 = (np.random.randn(HID, NCLS) * 0.1).astype(np.float32); b2 = np.zeros(NCLS, np.float32)

lr = 0.05
for ep in range(5000):
    Fn_t, y_t = Fn[tr], ya[tr]
    z1 = Fn_t @ W1 + b1
    a1 = np.maximum(0, z1)
    z2 = a1 @ W2 + b2
    z2 -= z2.max(1, keepdims=True)
    p = np.exp(z2); p /= p.sum(1, keepdims=True)
    loss = -np.log(p[np.arange(len(Fn_t)), y_t] + 1e-9).mean()
    dz2 = p.copy(); dz2[np.arange(len(Fn_t)), y_t] -= 1; dz2 /= len(Fn_t)
    dW2 = a1.T @ dz2; db2 = dz2.sum(0)
    da1 = dz2 @ W2.T; dz1 = da1 * (z1 > 0)
    dW1 = Fn_t.T @ dz1; db1 = dz1.sum(0)
    W2 -= lr*dW2; b2 -= lr*db2; W1 -= lr*dW1; b1 -= lr*db1

# 评估（测试集）
def acc_of(W1,b1,W2,b2, idxs):
    Xe = Fn[idxs]
    z = np.maximum(0, Xe @ W1 + b1)
    return ((z @ W2 + b2).argmax(1) == ya[idxs]).mean()

print(f"训练集精度: {acc_of(W1,b1,W2,b2,tr)*100:.1f}%")
print(f"测试集精度: {acc_of(W1,b1,W2,b2,te)*100:.1f}%")

# ---------- INT8 量化 ----------
sx = 1.0/128
sw1 = np.max(np.abs(W1))/127; W1q = np.round(W1/sw1).astype(np.int8); b1q = np.round(b1/(sw1*sx)).astype(np.int32)
a1all = np.maximum(0, Fn @ W1 + b1); sa1 = np.max(np.abs(a1all))/127
sw2 = np.max(np.abs(W2))/127; W2q = np.round(W2/sw2).astype(np.int8); b2q = np.round(b2/(sw2*sa1)).astype(np.int32)
M1 = int(np.round(2**15 * (sw1*sx) / sa1))

def infer8(feat):
    xq = np.clip(np.round(feat/sx), -127, 127).astype(np.int32)
    z1 = xq @ W1q.astype(np.int32) + b1q
    a1 = np.clip((np.maximum(0, z1) * M1) >> 15, -127, 127)
    return int((a1 @ W2q.astype(np.int32) + b2q).argmax())

ok = sum(1 for i in te if infer8(Fn[i]) == ya[i])
print(f"INT8 测试集精度: {ok/len(te)*100:.1f}%")
print(f"M1={M1}")

# ---------- 导出 ----------
def dumpI8(name, a):
    flat = a.flatten(); L = [f"const int8_t {name}[] = {{"]; row = "    "
    for v in flat:
        s = f"{v},"
        if len(row)+len(s) > 72: L.append(row.rstrip()); row = "    "
        row += s+" "
    if row.strip(): L.append(row.rstrip())
    L.append("};"); return "\n".join(L)
def dumpI32(name, a):
    flat = a.flatten(); L = [f"const int32_t {name}[] = {{"]; row = "    "
    for v in flat:
        s = f"{v},"
        if len(row)+len(s) > 72: L.append(row.rstrip()); row = "    "
        row += s+" "
    if row.strip(): L.append(row.rstrip())
    L.append("};"); return "\n".join(L)
def dumpF(name, a):
    flat = a.flatten(); L = [f"const float {name}[] = {{"]; row = "    "
    for v in flat:
        s = f"{v:.6f}f,"
        if len(row)+len(s) > 72: L.append(row.rstrip()); row = "    "
        row += s+" "
    if row.strip(): L.append(row.rstrip())
    L.append("};"); return "\n".join(L)

h = ["/* 端侧时序手势模型 v2 · INT8 量化（自动生成）*/",
     "#ifndef __MODEL_GESTURE_H", "#define __MODEL_GESTURE_H", "#include <stdint.h>", "",
     f"#define G_T {T}", f"#define G_C {C}", f"#define G_NF {NF}",
     f"#define G_HID {HID}", f"#define G_NCLS {NCLS}",
     "#define G_IN_SCALE 128", f"#define G_M1 {M1}", "#define G_M1_SHIFT 15", "",
     dumpF("G_FEAT_MU", Fmu), dumpF("G_FEAT_SD", Fsd),
     dumpI8("G_W1", W1q), dumpI32("G_B1", b1q),
     dumpI8("G_W2", W2q), dumpI32("G_B2", b2q), "",
     'const char *G_NAMES[] = {"wave","circle","nod","flip","still"};', "", "#endif"]
open(os.path.join(BASE, '..', 'firmware', 'Core', 'Inc', 'model_gesture.h'), "w", encoding="utf-8").write("\n".join(h))
print("已导出 model_gesture.h")

# 云端复核用：导出 float 权重(npz)
np.savez(os.path.join(BASE, 'model_gesture.npz'),
         W1=W1, b1=b1, W2=W2, b2=b2, mu=Fmu, sd=Fsd)
print("已导出 model_gesture.npz（云端复核用）")
