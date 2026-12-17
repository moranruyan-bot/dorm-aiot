#!/usr/bin/env python3
"""统一配置加载。

优先级：环境变量 > 项目根目录 .env 文件 > 内置默认值。

生产环境请在项目根目录创建 .env（见 .env.example）覆盖默认值，
不要把真实凭据提交到版本库。当前内置默认值仅为兼容既有部署。
"""
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)


def _load_dotenv():
    for path in (os.path.join(_ROOT, '.env'), os.path.join(_HERE, '.env')):
        if not os.path.exists(path):
            continue
        with open(path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
        return


_load_dotenv()


def get(key, default=''):
    return os.environ.get(key, default)


# ---------- 数据库（云端服务） ----------
DB = dict(
    host=get('DB_HOST', 'localhost'),
    user=get('DB_USER', 'root'),
    password=get('DB_PASSWORD', ''),
    database=get('DB_NAME', 'dorm'),
)

# ---------- MQTT 通用凭据与主题 ----------
MQTT_USER = get('MQTT_USER', 'dormuser')
MQTT_PASSWORD = get('MQTT_PASSWORD', '')
MQTT_PORT = int(get('MQTT_PORT', '1883'))
TOPIC_SENSORS = get('MQTT_TOPIC_SENSORS', 'dorm/sensors')
TOPIC_CONFIRM = get('MQTT_TOPIC_CONFIRM', 'dorm/gesture_confirmed')

# ---------- 边缘采集 ----------
def resolve_serial_port():
    """解析串口：.env 显式指定则用之；否则自动探测 CH340/USB 串口。

    串口号在不同插拔/烧录后会重新枚举（COM6 → COM7 …），写死必然失效。
    """
    configured = get('SERIAL_PORT', 'auto').strip()
    if configured and configured.lower() != 'auto':
        return configured
    try:
        from serial.tools import list_ports
        for p in list_ports.comports():
            hw = f'{p.description or ""} {p.hwid or ""}'
            if any(k in hw for k in ('CH340', 'USB-SERIAL', 'USB Serial', 'CP210')):
                return p.device
    except Exception:
        pass
    return 'COM6'          # 兜底


SERIAL_PORT = resolve_serial_port()
SERIAL_BAUD = int(get('SERIAL_BAUD', '115200'))
