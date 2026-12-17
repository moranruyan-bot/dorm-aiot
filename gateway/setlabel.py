#!/usr/bin/env python3
"""
切换采集标签（场景标注）。用法: python setlabel.py humi
建议标签: idle(静止/正常) walk(走动/正常) humi(哈气) heat(加热) shake(晃动) fall(跌倒)
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(BASE, 'data', 'label.txt')

LABELS = {
    'idle':  '静止无人（正常基线）',
    'walk':  '日常走动（正常）',
    'humi':  '哈气/高湿（异常）',
    'heat':  '加热/高温（异常）',
    'shake': '剧烈晃动（异常）',
    'fall':  '跌倒（异常）',
}

if __name__ == '__main__':
    label = sys.argv[1] if len(sys.argv) > 1 else 'idle'
    os.makedirs(os.path.dirname(F), exist_ok=True)
    with open(F, 'w', encoding='utf-8') as f:
        f.write(label)
    desc = LABELS.get(label, '自定义标签')
    print(f'[标签] 已切换为 "{label}"（{desc}），网关将在 2 秒内生效')
