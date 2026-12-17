"""特征契约测试（features.window_features 必须与固件 C 实现一致）"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'gateway'))
from features import window_features, T, C, NF  # noqa: E402


class TestFeatureContract(unittest.TestCase):
    def test_shape_and_dims(self):
        f = window_features(np.zeros((T, C), dtype=np.float32))
        self.assertEqual(f.shape, (NF,))
        self.assertEqual(NF, 24)

    def test_constant_window_all_zero(self):
        w = np.full((T, C), 100.0, dtype=np.float32)
        f = window_features(w)
        self.assertTrue(np.allclose(f, 0.0))     # 无变化 → 全 0

    def test_per_axis_order(self):
        # 只让第 0 轴为 0/10 交替方波，其余轴为常量
        w = np.zeros((T, C), dtype=np.float32)
        w[:, 0] = np.tile([0.0, 10.0], T // 2)
        f = window_features(w)
        self.assertAlmostEqual(f[0], 25.0, places=3)   # 方差: 均匀 0/10 → 25
        self.assertAlmostEqual(f[1], 10.0, places=3)   # 峰峰值
        self.assertGreater(f[2], 0.0)                  # 平均绝对差分
        self.assertAlmostEqual(f[3], 1.0, places=3)     # 过零率: 每步都变号
        # 其余 5 轴全 0
        self.assertTrue(np.allclose(f[4:], 0.0))

    def test_orientation_invariance(self):
        """同一动作不同朝向（各轴幅值互换）应给出相同的特征集合（排序后）"""
        a = np.zeros((T, C), dtype=np.float32)
        a[:, 0] = np.tile([0.0, 20.0], T // 2)
        b = np.zeros((T, C), dtype=np.float32)
        b[:, 3] = np.tile([0.0, 20.0], T // 2)        # 同样的动作换到另一轴
        self.assertEqual(sorted(window_features(a).tolist()),
                         sorted(window_features(b).tolist()))


if __name__ == '__main__':
    unittest.main()
