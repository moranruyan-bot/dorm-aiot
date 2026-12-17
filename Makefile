# 端-边-云 AI 分级推理系统 · 常用命令
# 提示：Windows 下建议用 Git Bash / WSL 运行 make
.DEFAULT_GOAL := help

BUILD_DIR := firmware/build/Debug
ELF       := $(BUILD_DIR)/dorm_sys.elf
OPENOCD   := openocd -f interface/stlink.cfg -f target/stm32f1x.cfg
PY        ?= python

.PHONY: help build flash clean size deps test \
        gateway label train-gesture train-xgb train-anomaly \
        mqtt-passwd cloud-up cloud-down cloud-logs cloud-ps

help:  ## 显示本帮助
	@echo "端-边-云 AI 分级推理系统"
	@echo ""
	@echo "  端(固件):  build  flash  size  clean"
	@echo "  边(网关):  deps  gateway  label"
	@echo "  云(服务):  cloud-up  cloud-down  cloud-logs  cloud-ps  mqtt-passwd"
	@echo "  模型:      train-gesture  train-xgb  train-anomaly"
	@echo "  质量:      test"
	@echo ""
	@echo "示例:  make build && make flash"

# ---------- 端：STM32 固件 ----------
build:  ## 编译固件
	cd firmware && cmake --preset Debug && cmake --build build/Debug

flash: build  ## 编译并烧录
	$(OPENOCD) -c "program $(ELF) verify reset exit"

size:  ## 查看固件占用 (RAM/Flash)
	arm-none-eabi-size $(ELF)

clean:  ## 清理构建产物
	rm -rf firmware/build

# ---------- 边：网关与依赖 ----------
deps:  ## 安装 Python 依赖
	$(PY) -m pip install -r requirements.txt

gateway:  ## 启动边缘网关（串口 -> MQTT）
	cd gateway && $(PY) -u gateway.py

label:  ## 切换采集标签：make label L=idle
	cd gateway && $(PY) setlabel.py $(L)

# ---------- 云：Docker 一键部署 ----------
mqtt-passwd:  ## 生成 MQTT 密码文件（需先 export MQTT_USER/MQTT_PASSWORD）
	docker run --rm -v "$(CURDIR)/deploy/mosquitto:/m" eclipse-mosquitto:2.0.18 \
		sh -c "mosquitto_passwd -c -b /m/passwd '$(MQTT_USER)' '$(MQTT_PASSWORD)'"

cloud-up:  ## 启动云端全栈
	docker compose up -d --build

cloud-down:  ## 停止云端全栈
	docker compose down

cloud-logs:  ## 跟踪云端日志
	docker compose logs -f

cloud-ps:  ## 查看云端状态
	docker compose ps

# ---------- 模型训练 ----------
train-gesture:  ## 训练端侧手势 MLP 并导出 INT8
	cd gateway && $(PY) train_gesture.py

train-xgb:  ## 训练云端 XGBoost 手势复核模型
	cd gateway && $(PY) train_xgb.py

train-anomaly:  ## 训练异常检测模型
	cd gateway && $(PY) train_anomaly.py

analyze:  ## 量化误差分析 + 精度/尺寸/延迟权衡 → docs/BENCHMARK.md
	cd gateway && $(PY) analyze_quant.py

# ---------- 质量 ----------
test:  ## 运行单元测试
	$(PY) -m unittest discover -s tests -v
