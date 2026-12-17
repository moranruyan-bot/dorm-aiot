-- 端-边-云 AI 分级推理系统 · 数据库初始化
-- 与 gateway/saver.py 的 INSERT 字段严格对应（10 个数据列）

CREATE DATABASE IF NOT EXISTS dorm CHARACTER SET utf8mb4;
USE dorm;

-- 传感器数据（云端降采样后存储，每秒约 1 条）
CREATE TABLE IF NOT EXISTS sensor_data (
    id      BIGINT AUTO_INCREMENT PRIMARY KEY,
    temp    SMALLINT,      -- 温度 ℃（DHT11 读取失败时为 0）
    humi    SMALLINT,      -- 湿度 %
    ax      SMALLINT,      -- 加速度 X（有符号原值，1g=16384）
    ay      SMALLINT,      -- 加速度 Y
    az      SMALLINT,      -- 加速度 Z
    gx      SMALLINT,      -- 角速度 X（有符号原值）
    gy      SMALLINT,      -- 角速度 Y
    gz      SMALLINT,      -- 角速度 Z
    gesture TINYINT,       -- 端侧手势识别结果 0~4，255=未知
    fall    TINYINT,       -- 跌倒标志 0/1
    ts      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_ts (ts)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 告警事件
CREATE TABLE IF NOT EXISTS alarm (
    id     BIGINT AUTO_INCREMENT PRIMARY KEY,
    type   VARCHAR(32),     -- 环境异常 / 跌倒
    detail VARCHAR(255),
    ts     DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_ts (ts)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
