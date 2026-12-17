"""串口帧解析测试（gateway.parse_frame）"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'gateway'))
import gateway  # noqa: E402


class TestParseFrame(unittest.TestCase):
    def test_csv10_full(self):
        # temp,humi,ax,ay,az,gx,gy,gz,gesture,fall
        d = gateway.parse_frame("25,56,17744,32510,62282,32760,32680,32760,4,1")
        self.assertEqual(d['temp'], 25)
        self.assertEqual(d['humi'], 56)
        self.assertEqual(d['ax'], 17744 - 32768)   # -15024
        self.assertEqual(d['az'], 62282 - 32768)   # 29514
        self.assertEqual(d['gesture'], 4)
        self.assertEqual(d['fall'], 1)

    def test_gesture_255_means_unknown(self):
        d = gateway.parse_frame("25,56,32768,32768,32768,32768,32768,32768,255,0")
        self.assertNotIn('gesture', d)
        self.assertNotIn('fall', d)

    def test_csv9_no_fall(self):
        d = gateway.parse_frame("25,56,32768,32768,32768,32768,32768,32768,3")
        self.assertIn('gesture', d)
        self.assertNotIn('fall', d)

    def test_csv7(self):
        d = gateway.parse_frame("32768,32768,32768,32768,32768,32768,2")
        self.assertNotIn('temp', d)
        self.assertEqual(d['gesture'], 2)

    def test_csv6(self):
        d = gateway.parse_frame("32768,32768,32768,32768,32768,32768")
        self.assertEqual(d['ax'], 0)
        self.assertNotIn('gesture', d)

    def test_json(self):
        d = gateway.parse_frame('{"temp": 26, "ax": -100, "gesture": 1}')
        self.assertEqual(d['temp'], 26)
        self.assertEqual(d['ax'], -100)

    def test_invalid(self):
        self.assertIsNone(gateway.parse_frame("hello world"))
        self.assertIsNone(gateway.parse_frame("1,2,3"))          # 字段数不匹配
        self.assertIsNone(gateway.parse_frame("a,b,c,d,e,f,g"))  # 非数字
        self.assertIsNone(gateway.parse_frame("{bad json"))

    def test_blank(self):
        self.assertIsNone(gateway.parse_frame(""))
        self.assertIsNone(gateway.parse_frame("   "))


if __name__ == '__main__':
    unittest.main()
