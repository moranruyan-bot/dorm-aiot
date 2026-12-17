#!/bin/bash
# 为云端服务安装 systemd 单元（开机自启 + 崩溃自动重启）
#
# 用法：
#   1) 先把本项目 gateway/ 下的 .py 与模型文件拷到 INSTALL_DIR（默认 /opt/dorm）
#   2) 按需修改 INSTALL_DIR 后执行：sudo bash install_services.sh
set -e

INSTALL_DIR="${INSTALL_DIR:-/opt/dorm}"
UNIT_SRC="$(cd "$(dirname "$0")/../deploy/systemd" && pwd)"

echo "== 安装目录: $INSTALL_DIR"
echo "== 单元来源: $UNIT_SRC"

for u in dorm-saver dorm-detector dorm-verifier dorm-api; do
  sed "s#/opt/dorm#$INSTALL_DIR#g" "$UNIT_SRC/$u.service" > "/etc/systemd/system/$u.service"
  echo "  created $u.service"
done

echo "--- 停掉旧的手工进程 ---"
pkill -f "saver.py" 2>/dev/null || true
pkill -f "detector.py" 2>/dev/null || true
pkill -f "verifier.py" 2>/dev/null || true
pkill -f "uvicorn app:app" 2>/dev/null || true
sleep 2

echo "--- 启用并启动 ---"
systemctl daemon-reload
systemctl enable dorm-saver dorm-detector dorm-verifier dorm-api 2>&1 | tail -4
systemctl restart dorm-saver dorm-detector dorm-verifier dorm-api
sleep 3
echo "--- 状态 ---"
systemctl is-active dorm-saver dorm-detector dorm-verifier dorm-api
