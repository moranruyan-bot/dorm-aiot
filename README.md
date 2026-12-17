<div align="center">

# 🏠 端-边-云 AI 分级推理系统

**宿舍智能环境与安全监测 · 端云级联协同推理**

*An End–Edge–Cloud Hierarchical AI Inference System on an Ultra-Resource-Constrained MCU*

![Platform](https://img.shields.io/badge/MCU-STM32F103C8T6-blue)
![RAM](https://img.shields.io/badge/RAM-20KB-red)
![Flash](https://img.shields.io/badge/Flash-64KB-red)
![TinyML](https://img.shields.io/badge/TinyML-INT8%20Quantized-orange)
![MQTT](https://img.shields.io/badge/MQTT-Mosquitto-green)
![Cloud](https://img.shields.io/badge/Cloud-XGBoost%20%2B%20FastAPI-purple)
![License](https://img.shields.io/badge/License-MIT-yellow)
[![GitHub](https://img.shields.io/badge/GitHub-dorm--aiot-181717?logo=github)](https://github.com/moranruyan-bot/dorm-aiot)

</div>

> 📦 **GitHub 仓库**：<https://github.com/moranruyan-bot/dorm-aiot>

---

## 📖 简介

本系统在 **STM32F103C8T6（Cortex-M3，72 MHz，仅 20 KB RAM / 64 KB Flash）** 上实现端侧 INT8 量化神经网络实时推理，并构建 **端 → 边 → 云** 三级协同架构：

- **端**：高频采集温湿度与六轴运动数据，提取时序特征，运行手写 INT8 定点推理引擎完成手势识别与跌倒检测；
- **边**：笔记本作为网关，完成协议转换、数据落地与本地数据集录制；
- **云**：2 核 2 G 服务器承担数据持久化、**XGBoost 模型复核**、异常告警与 Web 可视化。

**核心特色是「端云级联协同推理」**：对同一识别任务，端侧快速初筛保证实时性与离线兜底，云端精确复核保证精度，**复核结果反向回传端侧并双行显示**，形成完整闭环。

> 本项目定位为**技术验证**：证明"AI 能跑进 20 KB RAM 的 MCU，并与云端级联协同"。整条管线与硬件解耦，可平滑迁移至 ESP32 等具备无线能力的平台。

---

## ✨ 特性

| 层级 | 特性 | 说明 |
|---|---|---|
| 端 | 🧠 **手写 INT8 定点推理引擎** | 不使用 TFLite Micro 等框架，从量化原理实现前向传播 |
| 端 | 📐 **朝向无关时序特征** | 24 维（方差/峰峰值/平均绝对差分/过零率 × 6 轴），不依赖传感器朝向 |
| 端 | ⚡ **48.7 Hz 采样** | 软件 I2C + MPU6050 14 字节突发读取 |
| 端 | 🩹 **I2C 总线自愈** | 总线死锁后自动发送 9 个 SCL 脉冲并重初始化，无需人工复位 |
| 端 | 🚨 **跌倒检测** | 加速度幅值 > 1.7 g 触发，带冷却抑制告警风暴 |
| 边 | 🔌 **MQTT 双向网关** | 上行数据 + 下行云端复核结果，兼容 CSV/JSON 多格式 |
| 边 | 💾 **本地数据集录制** | 完整速率落地 + 场景标签，模型迭代的数据来源 |
| 云 | 🤖 **XGBoost 云端复核** | 与端侧神经网络形成范式互补（树模型 vs 神经网络） |
| 云 | 🔁 **端云级联闭环** | 端初筛 → 云复核 → 结果回传 → 端侧显示 |
| 云 | 🔐 **安全加固** | MQTT 用户名密码鉴权、数据库端口不对外暴露 |
| 工程 | 🛠️ **systemd 托管** | 4 个云端服务开机自启 + 异常自动重启 |
| 工程 | 🧹 **分层降采样** | 原始高频数据落本地，云端仅存低频摘要，适配低配服务器 |

---

## 🏗️ 系统架构

```mermaid
flowchart TB
    subgraph EDGE["🖥️ 端 · STM32F103C8T6 (72MHz / 20KB RAM / 64KB Flash)"]
        S1["MPU6050 六轴<br/>(软件I2C PB10/PB11)"]
        S2["DHT11 温湿度<br/>(单总线 PA1)"]
        FE["时序特征提取<br/>24 维"]
        MLP["INT8 量化 MLP<br/>24→32→5"]
        FALL["跌倒检测<br/>>1.7g"]
        OLED["OLED<br/>Edge / Cloud 双行"]
        S1 --> FE --> MLP --> OLED
        S1 --> FALL
    end

    subgraph MID["💻 边 · 笔记本网关"]
        GW["gateway.py<br/>串口 ↔ MQTT"]
        REC["recorder.py<br/>本地数据集(带标签)"]
        GW --- REC
    end

    subgraph CLOUD["☁️ 云 · 2核2G Ubuntu"]
        MQ["Mosquitto<br/>(鉴权)"]
        SAV["saver<br/>MQTT→MySQL"]
        DET["detector<br/>异常检测"]
        VER["verifier<br/>XGBoost 复核"]
        API["FastAPI<br/>Web 面板"]
        DB[("MySQL")]
        MQ --> SAV --> DB
        MQ --> DET --> DB
        MQ --> VER
        DB --> API
    end

    EDGE -- "串口 USART1 @115200" --> GW
    GW -- "MQTT dorm/sensors" --> MQ
    VER -- "MQTT dorm/gesture_confirmed" --> GW
    GW -. "串口下发 C:<idx>" .-> EDGE

    style EDGE fill:#e3f2fd
    style MID fill:#fff3e0
    style CLOUD fill:#e8f5e9
```

**工作流程**（以手势识别为例）：

```
采集(48.7Hz) → 滑窗(50帧) → 特征(24维) → 端侧INT8推理 → OLED显示
    → 串口上报 → 网关 → MQTT上云 → XGBoost复核 → 连续3次确认
    → MQTT回传 → 网关下发 → 端侧OLED第四行显示  ✅闭环
```

---

## 🔧 硬件

### 物料清单（BOM）

| 部件 | 型号 | 数量 | 说明 |
|---|---|---|---|
| 主控 | STM32F103C8T6 | 1 | Cortex-M3 @72MHz，20KB RAM / 64KB Flash |
| 调试器 | ST-LINK V2 | 1 | SWD 下载调试 |
| USB转TTL | CH340 | 1 | 串口通信 |
| 六轴传感器 | MPU6050 | 1 | I2C，量程 ±2g |
| 温湿度传感器 | DHT11 | 1 | 单总线数字输出 |
| 显示 | OLED 0.96" (SSD1306) | 1 | 128×64，I2C |
| 电源 | 面包板电源 MB102 | 1 | 5V/3.3V |

> 套件中另有电机驱动 TB6612FNG、直流电机、SG90 舵机、W25Q64、蜂鸣器等，用于后续「执行器闭环」扩展。

### 引脚分配

| 功能 | 引脚 | 模式 | 备注 |
|---|---|---|---|
| OLED | PB8 (SCL) / PB9 (SDA) | 开漏输出 | 软件 I2C |
| MPU6050 | PB10 (SCL) / PB11 (SDA) | 开漏输出 | 软件 I2C |
| DHT11 | PA1 | 开漏输出 | 单总线 |
| USART1 | PA9 (TX) / PA10 (RX) | 复用推挽 | 115200 8N1 |
| 板载 LED | PC13 | 推挽输出 | 状态指示 |
| 调试 | SWDIO / SWCLK | Serial Wire | **不可设为 JTAG** |

> ⚠️ **重要**：I2C 引脚必须配置为**开漏输出**（否则总线争用）；SYS Debug 必须为 **Serial Wire**（否则烧录一次后 SWD 锁死）。

---

## 📂 目录结构

```text
dorm-aiot/
├── README.md
├── LICENSE                       # MIT
├── Makefile                      # 一键命令 (build/flash/run/cloud-up/test)
├── requirements.txt              # Python 依赖
├── .env.example                  # 配置模板
├── Dockerfile / docker-compose.yml  # 云端一键部署
├── docs/
│   ├── PROTOCOL.md               # 通信协议规范
│   ├── HARDWARE.md               # 硬件接线说明
│   └── 作品报告.md / .html / .docx  # 竞赛作品报告
├── deploy/
│   ├── mosquitto/mosquitto.conf  # MQTT 鉴权配置
│   ├── mysql/init.sql            # 建表脚本（与 saver 写入字段一致）
│   └── systemd/*.service         # 4 个云端服务的 systemd 单元
├── tests/                        # 单元测试 (解析 / 录制 / 特征 / 量化)
├── firmware/                     # 端：STM32 固件 (CubeMX + CMake)
│   ├── Core/
│   │   ├── Src/  main.c  MyI2C.c  MPU6050.c  DHT11.c  OLED.c  Serial.c  Delay.c
│   │   └── Inc/  *.h  model_gesture.h (INT8权重)  model.h
│   └── CMakePresets.json
└── gateway/                      # 边 + 云 脚本
    ├── config.py                 # 统一配置（env > .env > 默认）
    ├── gateway.py                # 边缘网关 (串口 ↔ MQTT)
    ├── recorder.py               # 本地数据集录制 (带标签)
    ├── setlabel.py               # 场景标签切换
    ├── recover_log.py            # 日志数据抢救
    ├── collect.py                # 手势数据采集
    ├── train_gesture.py          # 端侧 MLP 训练 + INT8 量化导出
    ├── train_xgb.py              # 云端 XGBoost 手势复核训练
    ├── train_anomaly.py          # 异常检测模型训练
    ├── saver.py  detector.py  verifier.py  app.py   # 云端 4 服务
    └── install_services.sh       # 云端 systemd 部署
```

---

## 📡 通信协议

### 串口帧（端 → 边，10 字段 CSV）

```
temp,humi,ax,ay,az,gx,gy,gz,gesture,fall\r\n
```

| 字段 | 范围 | 说明 |
|---|---|---|
| `temp` | 0~50 | 温度 ℃ |
| `humi` | 0~100 | 湿度 % |
| `ax/ay/az` | 0~65535 | 加速度（原值 + 32768 偏置，1g=16384） |
| `gx/gy/gz` | 0~65535 | 角速度（原值 + 32768 偏置） |
| `gesture` | 0~4 / 255 | 端侧识别：挥手/画圈/点头/翻转/静止；255=未知 |
| `fall` | 0/1 | 跌倒标志 |

### MQTT 主题

| 主题 | 方向 | 载荷 | 说明 |
|---|---|---|---|
| `dorm/sensors` | 端 → 云 | JSON | 上行传感器数据 |
| `dorm/gesture_confirmed` | 云 → 端 | JSON | 云端复核结果 |

详见 [`docs/PROTOCOL.md`](docs/PROTOCOL.md)。

---

## 🚀 快速开始

### 1. 端侧固件

```bash
cd dorm_sys
cmake --preset Debug
cmake --build build/Debug
openocd -f interface/stlink.cfg -f target/stm32f1x.cfg \
        -c "program build/Debug/dorm_sys.elf verify reset exit"
```

### 2. 边缘网关

```bash
pip install -r requirements.txt
python gateway/setlabel.py idle     # 设置采集标签
python gateway/gateway.py           # 串口 → MQTT（自动探测 CH340 串口）
```

### 3. 云端服务

```bash
cp .env.example .env                # 填入数据库/MQTT 凭据
# 依赖：Docker 运行 Mosquitto + MySQL
bash gateway/install_services.sh    # 部署 systemd 服务
```

访问 `http://<服务器IP>:8000` 查看 Web 面板。

### 4. 一键命令 & 测试

```bash
make build        # 编译固件
make flash        # 烧录
make gateway      # 启动网关
make cloud-up     # Docker 启动云端全栈
make test         # 运行单元测试（解析 / 录制 / 特征 / 量化）
```

> 单元测试覆盖串口帧解析、数据集录制、窗口特征提取与 INT8 量化性质，由 CI 自动执行。
>
> **Windows 用户**可直接双击 `控制台.bat`：一站式完成 编译烧录 / 启动网关 / 切换采集标签 / 云端检查 / 训练量化。

---

## 📊 实测数据

| 指标 | 数值 | 条件 |
|---|---|---|
| 端侧采样率 | **48.7 Hz** | 突发读取 + 12ms 延时（优化前约 25 Hz） |
| 端侧 RAM / Flash | 20 KB / 64 KB | STM32F103C8T6 |
| 手势模型 | 24→32→5 INT8 MLP（≈1K 参数） | 手写定点引擎 |
| 端侧手势精度 | **≈91%** | 125 样本（5 类 × 25） |
| 云端 XGBoost 精度 | **96%** | 测试集，原生 XGBoost |
| 量化精度（修正后） | 49% → **100%** | 修正量化尺度方向（`sx=1/128`） |
| 跌倒阈值 | **1.7 g** | 幅值判定 + 1s 冷却 |
| 云端负载优化 | load **13 → 1.35** | 分层降采样 + 服务节流 + 索引优化 |
| 云端累计数据 | 16.5 万+ 条 | 约 1 条/秒 |

> 完整的**量化误差分析 + 精度/尺寸/延迟权衡**见 [`docs/BENCHMARK.md`](docs/BENCHMARK.md)（由 `gateway/analyze_quant.py` 一键生成）。
> 完整测试过程见 [`docs/作品报告.md`](docs/作品报告.md) 第四章。

### 已知工程经验

- **量化尺度方向**极易出错：`sx` 应为 `1/128`，写反会使精度骤降至 49%；
- **特征顺序契约**：端侧特征维序必须与训练端逐一对齐，否则恒判同一类；
- **`COUNT(*)` 对大表 = 全表扫描**：监控指标应使用 `MAX(id)` 或缓存；
- **模型推理必须按需节流**：不能与数据帧率耦合。

---

## 🗺️ 路线图

- [x] 端侧软件 I2C / 突发读 / 总线自愈
- [x] 24 维朝向无关时序特征 + INT8 量化 MLP
- [x] 端云级联闭环（端初筛 + 云复核 + 回传）
- [x] 云端 MQTT 鉴权 / MySQL / systemd 托管 / Web 面板
- [ ] **数据集扩充**（手势每类 25→50，异常场景采集）
- [ ] **1D-CNN / GRU 时序模型**（替代 MLP）
- [ ] **QAT 量化感知训练** + per-channel 量化
- [ ] **精度/延迟/内存/Flash 权衡曲线**
- [ ] **XGBoost 异常检测**（替代统计阈值）
- [ ] **执行器闭环**（风扇/舵机预测性控制）
- [ ] **移动端推送**（新增告警服务端口）
- [ ] MQTT TLS / API 鉴权 / 端侧看门狗

---

## ⚠️ 说明

- 本项目为**技术验证原型**，端侧通过有线串口连接笔记本，非独立无线产品；
- 若迁移至产品形态，需替换为 ESP32 等无线平台并采用电池供电（端侧管线与硬件解耦，迁移成本可控）。

---

## 📜 License

本项目采用 [MIT License](LICENSE)。
