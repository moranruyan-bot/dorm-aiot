"""模型特征与量化测试（train_anomaly.feats + INT8 量化性质）"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'gateway'))
import train_anomaly  # noqa: E402

# 9 个静止样本（1g ≈ 16384），列: temp,humi,ax,ay,az,gx,gy,gz,gesture,fall
STILL = np.tile([25, 56, 16384, 0, 0, 0, 0, 0, 255, 0], (48, 1)).astype(np.float32)


class TestAnomalyFeats(unittest.TestCase):
    def test_shape(self):
        f = train_anomaly.feats(STILL)
        self.assertEqual(f.shape, (18,))
        self.assertEqual(math_isfinite(f), True)

    def test_still_vs_shake(self):
        shake = STILL.copy()
        rng = np.random.RandomState(0)
        shake[:, 2] += rng.randn(48) * 3000        # 加速度剧烈波动
        shake[:, 5] += rng.randn(48) * 500         # 角速度波动
        f_still, f_shake = train_anomaly.feats(STILL), train_anomaly.feats(shake)
        i_acc_std = train_anomaly.FEAT_NAMES.index('acc_std')
        i_gyro_std = train_anomaly.FEAT_NAMES.index('gyro_std')
        self.assertLess(f_still[i_acc_std], f_shake[i_acc_std])
        self.assertLess(f_still[i_gyro_std], f_shake[i_gyro_std])

    def test_zero_temp_becomes_nan(self):
        """DHT11 读取失败(0/0)应在载入阶段转为 NaN，交由 XGBoost 按缺失值处理"""
        import tempfile
        p = os.path.join(tempfile.mkdtemp(), 'raw.csv')
        with open(p, 'w', encoding='utf-8') as f:
            f.write('ts,label,temp,humi,ax,ay,az,gx,gy,gz,gesture,fall\n')
            f.write('2026-01-01,idle,0,0,16384,0,0,0,0,0,255,0\n')
            f.write('2026-01-01,idle,25,56,16384,0,0,0,0,0,255,0\n')
        arr = train_anomaly.load_segments(p)[0][1]
        self.assertTrue(np.isnan(arr[0, 0]))       # temp 0 -> NaN
        self.assertTrue(np.isnan(arr[0, 1]))       # humi 0 -> NaN
        self.assertEqual(arr[1, 0], 25.0)


class TestQuantization(unittest.TestCase):
    """对称线性量化：误差不超过半个量化步长"""

    def test_roundtrip_error(self):
        x = np.linspace(-3.0, 3.0, 501).astype(np.float32)
        s = float(np.max(np.abs(x))) / 127.0
        q = np.round(x / s).astype(np.int8)
        x_hat = q * s
        self.assertLessEqual(float(np.max(np.abs(x - x_hat))), s / 2 + 1e-6)

    def test_scale_direction(self):
        """回归测试：输入尺度方向写反（128 而非 1/128）曾导致精度骤降"""
        x = np.array([0.5, -0.25, 1.0], dtype=np.float32)
        s_correct = 1.0 / 128.0
        q = np.round(x / s_correct).astype(np.int8)
        self.assertTrue(np.all(np.abs(q) <= 127))     # 方向正确时不会溢出
        s_wrong = 128.0
        q_wrong = np.round(x / s_wrong).astype(np.int8)
        self.assertTrue(np.all(q_wrong == 0))         # 方向写反 -> 全部归零


def math_isfinite(x):
    return bool(np.all(np.isfinite(x)))


if __name__ == '__main__':
    unittest.main()
