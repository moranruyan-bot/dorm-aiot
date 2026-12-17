# 云端服务镜像（落库 / 检测 / 复核 / API 共用）
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY gateway/ /app/

ENV PYTHONUNBUFFERED=1
