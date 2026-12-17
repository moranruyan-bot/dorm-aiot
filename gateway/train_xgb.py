#!/usr/bin/env python3
"""
云端复核模型 · XGBoost 训练（原生 API，不依赖 sklearn）
输入同端侧：24 维朝向无关动态特征 -> model_xgb.ubj
"""
import os
import numpy as np
import xgboost as xgb

BASE = os.path.dirname(os.path.abspath(__file__))

GESTURES = ['wave', 'circle', 'nod', 'flip', 'still']
NC = len(GESTURES)
T, C = 50, 6

X = np.load(os.path.join(BASE, 'X_gesture.npy')).astype(np.float32)
y = np.load(os.path.join(BASE, 'y_gesture.npy')).astype(np.int64)
print(f"数据 X{X.shape} y{y.shape}")

def feats(win):
    f = []
    for c in range(C):
        s = win[:, c]
        mean = s.mean()
        f += [s.var(), s.max() - s.min(), np.abs(np.diff(s)).mean(),
              np.sum(np.sign(s - mean)[1:] != np.sign(s - mean)[:-1]) / (T - 1)]
    return np.array(f, dtype=np.float32)

F = np.array([feats(w) for w in X])
print(f"特征 {F.shape}")

idx = np.random.permutation(len(F))
n_tr = int(len(F) * 0.8)
tr, te = idx[:n_tr], idx[n_tr:]

dtrain = xgb.DMatrix(F[tr], label=y[tr])
dtest = xgb.DMatrix(F[te], label=y[te])
params = {'objective': 'multi:softmax', 'num_class': NC,
          'max_depth': 4, 'eta': 0.1, 'subsample': 0.9,
          'colsample_bytree': 0.9, 'verbosity': 0}
bst = xgb.train(params, dtrain, num_boost_round=200)

def acc(d, ytrue):
    return (bst.predict(d).astype(int) == ytrue).mean()
print(f"训练集精度: {acc(dtrain, y[tr])*100:.1f}%")
print(f"测试集精度: {acc(dtest, y[te])*100:.1f}%")

bst.save_model(os.path.join(BASE, 'model_xgb.ubj'))
print("已导出 model_xgb.ubj")
