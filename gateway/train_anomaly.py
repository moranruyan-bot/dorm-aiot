#!/usr/bin/env python3
"""
云端异常检测模型 · XGBoost 训练（原生 API，不依赖 sklearn/pandas）
数据源: data/raw.csv （recorder.py 本地采集，带 label 列）
流程: 按标签分段 -> 1 秒窗口 -> 窗口特征 -> 二分类(正常/异常) -> model_anomaly.ubj
用法: python train_anomaly.py [raw.csv]
标签约定: 正常={idle,walk}  异常={humi,heat,shake,fall}
"""
import csv
import os
import sys
import warnings

import numpy as np
import xgboost as xgb

warnings.filterwarnings('ignore')

BASE = os.path.dirname(os.path.abspath(__file__))
CSV = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, 'data', 'raw.csv')
OUT = os.path.join(BASE, 'model_anomaly.ubj')

COLS = ['temp', 'humi', 'ax', 'ay', 'az', 'gx', 'gy', 'gz', 'gesture', 'fall']
NORMAL = {'idle', 'walk'}
ANOMALY = {'humi', 'heat', 'shake', 'fall'}
WIN = 48          # 约 1 秒（采样 ~48.7Hz）
FEAT_NAMES = ['temp_mean', 'temp_std', 'temp_ptp', 'humi_mean', 'humi_std', 'humi_ptp',
              'temp_dmax', 'humi_dmax',
              'acc_mean', 'acc_std', 'acc_max', 'acc_ptp', 'acc_zcr',
              'gyro_mean', 'gyro_std', 'gyro_max', 'gyro_ptp', 'fall_sum']


def load_segments(path):
    """按连续标签分段返回 [(label, np.ndarray(N,10)), ...]"""
    segs, cur_lab, cur = [], None, []
    with open(path, encoding='utf-8', newline='') as f:
        for r in csv.DictReader(f):
            lab = (r.get('label') or '').strip()
            try:
                v = [float(r[c]) if r.get(c, '') not in ('', None) else np.nan for c in COLS]
            except (ValueError, KeyError):
                continue
            if v[0] == 0 and v[1] == 0:
                v[0] = v[1] = np.nan                  # DHT11 读失败
            if lab != cur_lab:
                if cur:
                    segs.append((cur_lab, np.asarray(cur, dtype=np.float32)))
                cur_lab, cur = lab, []
            cur.append(v)
    if cur:
        segs.append((cur_lab, np.asarray(cur, dtype=np.float32)))
    return segs


def feats(w):
    """1 秒窗口 -> 18 维特征"""
    temp, humi = w[:, 0], w[:, 1]
    ax, ay, az = w[:, 2], w[:, 3], w[:, 4]
    gx, gy, gz = w[:, 5], w[:, 6], w[:, 7]
    a = np.sqrt(ax ** 2 + ay ** 2 + az ** 2)
    g = np.sqrt(gx ** 2 + gy ** 2 + gz ** 2)
    td, hd = np.abs(np.diff(temp)), np.abs(np.diff(humi))
    am, gm = np.nanmean(a), np.nanmean(g)
    zcr = np.sum(np.sign(a - am)[1:] != np.sign(a - am)[:-1]) / max(1, len(a) - 1)
    f = [np.nanmean(temp), np.nanstd(temp), np.nanmax(temp) - np.nanmin(temp),
         np.nanmean(humi), np.nanstd(humi), np.nanmax(humi) - np.nanmin(humi),
         np.nanmax(td) if len(td) else np.nan,
         np.nanmax(hd) if len(hd) else np.nan,
         am, np.nanstd(a), np.nanmax(a), np.nanmax(a) - np.nanmin(a), zcr,
         gm, np.nanstd(g), np.nanmax(g), np.nanmax(g) - np.nanmin(g),
         np.nansum(w[:, 9])]
    return np.asarray(f, dtype=np.float32)


def main():
    if not os.path.exists(CSV):
        print(f'[训练] 找不到 {CSV}，先跑网关采集数据')
        return
    segs = load_segments(CSV)
    print(f'[训练] 读到 {len(segs)} 个标签段: ' +
          ', '.join(f'{l}({len(a)})' for l, a in segs))

    # 整段切窗口（同一窗口不混标签），并记录所属段，便于按段划分训练/测试
    X, y, sid, slabel = [], [], [], []
    for i, (lab, arr) in enumerate(segs):
        if lab in NORMAL:
            yi = 0
        elif lab in ANOMALY:
            yi = 1
        else:
            continue
        for k in range(0, len(arr) - WIN + 1, WIN):
            X.append(feats(arr[k:k + WIN]))
            y.append(yi)
            sid.append(i)
            slabel.append(lab)
    if not X:
        print('[训练] 没切出任何窗口（每段至少需要 %d 帧）' % WIN)
        return
    X = np.asarray(X, dtype=np.float32)
    y = np.asarray(y, dtype=np.int64)
    sid = np.asarray(sid)
    print(f'[训练] 窗口 {X.shape}  正常={int((y==0).sum())}  异常={int((y==1).sum())}')

    # 划分：每类多段->按整段分（无泄漏）；只有 1 段->段内按窗口分（保证测试集各类都有）
    rng = np.random.RandomState(42)
    seg_ids = np.unique(sid)
    seg_label = {}
    for s, l in zip(sid, slabel):
        seg_label[int(s)] = l
    te = np.zeros(len(y), bool)
    for lab in set(slabel):
        ids = [int(i) for i in seg_ids if seg_label[int(i)] == lab]
        if len(ids) > 1:
            n_test = max(1, int(round(len(ids) * 0.2)))
            te |= np.isin(sid, rng.choice(ids, n_test, replace=False))
        else:
            idx = np.where(sid == ids[0])[0]
            n_test = max(1, int(round(len(idx) * 0.2)))
            te[rng.choice(idx, n_test, replace=False)] = True
    tr = ~te
    if tr.sum() == 0 or te.sum() == 0:
        tr, te = np.ones(len(y), bool), np.ones(len(y), bool)
    print(f'[训练] 训练窗口 {int(tr.sum())} / 测试窗口 {int(te.sum())}')

    pos = int((y[tr] == 1).sum())
    neg = int((y[tr] == 0).sum())
    dtrain = xgb.DMatrix(X[tr], label=y[tr])
    dtest = xgb.DMatrix(X[te], label=y[te])
    params = {'objective': 'binary:logistic', 'max_depth': 4, 'eta': 0.1,
              'subsample': 0.9, 'colsample_bytree': 0.9, 'verbosity': 0,
              'scale_pos_weight': max(1.0, neg / max(1, pos))}
    bst = xgb.train(params, dtrain, num_boost_round=200)

    def report(d, ytrue, tag):
        p = (bst.predict(d) > 0.5).astype(int)
        tp = int(((p == 1) & (ytrue == 1)).sum())
        tn = int(((p == 0) & (ytrue == 0)).sum())
        fp = int(((p == 1) & (ytrue == 0)).sum())
        fn = int(((p == 0) & (ytrue == 1)).sum())
        acc = (p == ytrue).mean() * 100
        prec = tp / max(1, tp + fp) * 100
        rec = tp / max(1, tp + fn) * 100
        print(f'  {tag}: 精度 {acc:.1f}%  异常查全率 {rec:.1f}%  异常查准率 {prec:.1f}%')
        print(f'        混淆: TP={tp} TN={tn} FP={fp} FN={fn}')
    print('[评估]')
    report(dtrain, y[tr], '训练集')
    report(dtest, y[te], '测试集')

    score = bst.get_score(importance_type='gain')
    top = sorted(score.items(), key=lambda kv: -kv[1])[:6]
    print('[特征重要性 Top6] ' +
          ', '.join(f'{FEAT_NAMES[int(k[1:])] if k.startswith("f") else k}={v:.0f}' for k, v in top))

    bst.save_model(OUT)
    print(f'[导出] {OUT}')


if __name__ == '__main__':
    main()
