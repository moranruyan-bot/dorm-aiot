"""本地数据集录制测试（recorder.Recorder）"""
import csv
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'gateway'))
from recorder import Recorder  # noqa: E402


class TestRecorder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.csv = os.path.join(self.tmp, 'raw.csv')
        self.lbl = os.path.join(self.tmp, 'label.txt')

    def test_header_and_row(self):
        with open(self.lbl, 'w', encoding='utf-8') as f:
            f.write('idle')
        r = Recorder(out_csv=self.csv, label_file=self.lbl)
        n = r.write({'temp': 25, 'humi': 56, 'ax': -15424, 'gy': -56, 'gesture': 4})
        self.assertEqual(n, 1)
        with open(self.csv, encoding='utf-8') as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0][0], 'ts')
        self.assertEqual(rows[0][1], 'label')
        self.assertEqual(len(rows[0]), 12)                 # ts,label + 10 字段
        self.assertEqual(rows[1][1], 'idle')               # 标签列
        self.assertEqual(rows[1][2], '25')                 # temp
        self.assertEqual(rows[1][3], '56')                 # humi

    def test_label_switch(self):
        with open(self.lbl, 'w', encoding='utf-8') as f:
            f.write('idle')
        r = Recorder(out_csv=self.csv, label_file=self.lbl)
        r.write({'temp': 25})
        with open(self.lbl, 'w', encoding='utf-8') as f:
            f.write('humi')
        r._label_ts = 0                                    # 强制重读标签
        r.write({'temp': 26})
        with open(self.csv, encoding='utf-8') as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[1][1], 'idle')
        self.assertEqual(rows[2][1], 'humi')

    def test_count(self):
        with open(self.lbl, 'w', encoding='utf-8') as f:
            f.write('idle')
        r = Recorder(out_csv=self.csv, label_file=self.lbl)
        for _ in range(3):
            r.write({'temp': 25})
        self.assertEqual(r.count, 3)


if __name__ == '__main__':
    unittest.main()
