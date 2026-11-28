# 04 · 硬件支持 / 编译 / 烧录 / 升级 — 调研笔记

> 用途：编写中文产品说明书「硬件支持、编译、烧录、首次启动、升级、性能」章节的素材。
> 调研基线：仓库 `master` 分支，随仓库记录的工具链为 **ESP-IDF v5.5.4**（`dependencies.lock`、README）。
> 方法：只读代码与脚本、只读已提交的 `firmware_*` 产物与 `build*/flasher_args.json`；未修改任何已有文件，未编译、未烧录。
> 约定：凡无法从仓库确认的内容一律写「未明确」，不做推测。

---

## 0. 证据来源速查

| 主题 | 主要依据（仓库内路径:行） |
|---|---|
| 版本号 | `CMakeLists.txt:5`（`PROJECT_VER`）；`manifest_*.json` |
| 多目标构建 | `build_all_targets.sh`；`build_esp32s3.sh` |
| 目标差异配置 | `sdkconfig.defaults`；`sdkconfig.defaults.{esp32s3,esp32c3,esp32c5,esp32c6,eth_common,wt32_eth01,esp32_poe_iso}` |
| 分区表 | `partitions_example.csv` |
| Web Installer | `index.html`；`manifest_esp32_wifi.json`；`manifest_wt32_eth01.json`；`manifest_esp32_poe_iso.json` |
| PlatformIO | `platformio.ini` |
| 芯片差异 | `include/router_config.h:24-29`；`include/wifi_config.h:16-20`；`main/idf_component.yml`；`main/esp32_nat_router.c:71-73,1676` |
| 硬件初始化/LED/OLED/天线 | `main/esp32_nat_router.c`；`main/led_strip_status.c`；`components/oled_display/` |
| 系统命令（堆/版本/恢复出厂） | `components/cmd_system/cmd_system.c` |
| 路由器命令（LED/OLED/TX/国家码/OTA 信息） | `components/cmd_router/cmd_router.c` |
| OTA 上传与校验 | `components/http_server/http_server.c:1006-1145` |
| 性能与安装细节 | `README.md`（英文，权威）；`README.zh-CN.md`（中文补充，含 S3 烧录实例） |
| 烧录偏移实测 | `build/flasher_args.json`（ESP32）、`build_esp32s3/flasher_args.json`（S3） |

---

## 1. 硬件变体与产物

### 1.1 七种构建变体

同一套源码通过 `CONFIG_IDF_TARGET_*` 与 `CONFIG_ETH_UPLINK` 编译出 7 个变体（`build_all_targets.sh:9` 的 `BUILD_ORDER`）。

| 变体名（脚本） | IDF target | 上行类型 | build 目录 | 生成的 sdkconfig | SDKCONFIG_DEFAULTS（分号分隔） | 产物目录 |
|---|---|---|---|---|---|---|
| `esp32` | esp32 | WiFi STA | `build_esp32` | `sdkconfig.esp32` | `sdkconfig.defaults` | `firmware_esp32` |
| `esp32s3` | esp32s3 | WiFi STA | `build_esp32s3` | `sdkconfig.esp32s3` | `sdkconfig.defaults;sdkconfig.defaults.esp32s3` | `firmware_esp32s3` |
| `esp32c3` | esp32c3 | WiFi STA | `build_esp32c3` | `sdkconfig.esp32c3` | `sdkconfig.defaults;sdkconfig.defaults.esp32c3` | `firmware_esp32c3` |
| `esp32c5` | esp32c5 | WiFi STA | `build_esp32c5` | `sdkconfig.esp32c5` | `sdkconfig.defaults;sdkconfig.defaults.esp32c5` | `firmware_esp32c5` |
| `esp32c6` | esp32c6 | WiFi STA | `build_esp32c6` | `sdkconfig.esp32c6` | `sdkconfig.defaults;sdkconfig.defaults.esp32c6` | `firmware_esp32c6` |
| `wt32_eth01` | esp32 | Ethernet（LAN8720） | `build_eth` | `sdkconfig.eth` | `sdkconfig.defaults;sdkconfig.defaults.eth_common;sdkconfig.defaults.wt32_eth01` | `firmware_wt32_eth01` |
| `esp32_poe_iso` | esp32 | Ethernet（LAN8720） | `build_poe_iso` | `sdkconfig.poe_iso` | `sdkconfig.defaults;sdkconfig.defaults.eth_common;sdkconfig.defaults.esp32_poe_iso` | `firmware_esp32_poe_iso` |

说明：

- 除 `sdkconfig.defaults*` 外的 `sdkconfig*` 与 `build*/` 均被 gitignore（`CLAUDE.md`），仓库只提交 `sdkconfig.defaults*`；上表「生成的 sdkconfig」是构建时产出，默认不随仓库分发。
- 产物目录中的 `firmware_*` 是**已提交的发布二进制**（由 `build_all_targets.sh` 生成），正常代码提交不应改动（`CLAUDE.md`）。
- 每个 `firmware_*` 目录含 4~5 个文件：`esp32_nat_router.bin`、`bootloader.bin`、`partition-table.bin`、`ota_data_initial.bin`、`build_info.txt`；若存在合并镜像还会复制 `esp32_nat_router-merged.bin`（`build_all_targets.sh:174-250`，当前提交的目录里没有 merged bin）。
- `build_info.txt` 记录 Target、构建时间、short git hash、二进制数量、build 目录。
- 脚本输出目录名与变体名不完全一致：`esp32_poe_iso` 的产物目录是 `firmware_esp32_poe_iso`（`build_all_targets.sh:177` 用 `firmware_$target`）。
- 脚本最后汇总里打印的是 `build/$target/`（`build_all_targets.sh:306-311`），与实际目录 `build_<target>` 不一致，属脚本展示瑕疵，不影响构建。

### 1.2 Flash 容量与分区表

全部目标统一 **4 MB flash**（`sdkconfig.defaults:31-32`：`CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y` / `"4MB"`），使用自定义分区表 `partitions_example.csv`（`sdkconfig.defaults:35-37`）。

`partitions_example.csv` 内容（app 为双 OTA 布局，`ota_0` / `ota_1` 各 1536 KiB）：

| 分区名 | 类型/子类型 | 偏移 | 大小 | 说明 |
|---|---|---|---|---|
| （分区表） | — | `0x8000` | 实际 `partition-table.bin` = 3072 B（0xC00） | IDF 默认分区表偏移 `CONFIG_PARTITION_TABLE_OFFSET=0x8000`（`build_esp32s3/config/sdkconfig.h:470`）；CSV 从 `0x9000` 起，天然留出空间 |
| `nvs` | data / nvs | `0x9000` | 24 KiB | 全部配置与密钥（命名空间 `esp32_nat`） |
| `otadata` | data / ota | `0xF000` | 8 KiB | OTA 启动选择/回滚状态 |
| `phy_init` | data / phy | `0x11000` | 4 KiB | RF 校准数据 |
| `ota_0` | app / ota_0 | `0x20000` | **1536 KiB** | 应用 A（首个出厂镜像写这里） |
| `ota_1` | app / ota_1 | 自动（`0x1A0000`） | **1536 KiB** | 应用 B（OTA 交替目标） |
| `storage` | data / fat | 自动（`0x320000`） | 320 KiB | FAT 分区，用于控制台命令历史（`CONFIG_STORE_HISTORY=y`，`main/Kconfig.projbuild:3-10`） |

- 分区表占用范围推算：`0x20000` + 1536K → `0x1A0000`；`ota_1` → `0x320000`；`storage` 结束于 `0x370000`，即 4 MiB 中用掉约 3.44 MiB，尾部约 576 KiB 未分配。
- `0x12000`–`0x20000`（56 KiB）为 bootloader 后的空闲区（OTA 布局惯例）。
- app 镜像必须放入 1536 KiB 的 OTA 槽位；`idf.py` 在装不下时直接构建失败，两个构建脚本另加 95% 告警（见 §9.4）。

已提交发布镜像的实际体积（`stat` `firmware_*/esp32_nat_router.bin`，分母 1536 KiB = 1 572 864 B）：

| 变体 | app 大小（B） | 占 ota_0 | bootloader.bin | partition-table.bin |
|---|---|---|---|---|
| `firmware_esp32` | 1 370 992 | 87% | 22 736 | 3 072 |
| `firmware_esp32s3` | 1 383 296 | 87% | 17 664 | 3 072 |
| `firmware_esp32c3` | 1 453 008 | 92% | 17 552 | 3 072 |
| `firmware_esp32c5` | 1 474 320 | 93% | 17 952 | 3 072 |
| `firmware_esp32c6` | 1 478 640 | **94%** | 18 480 | 3 072 |
| `firmware_wt32_eth01` | 1 282 320 | 81% | 22 736 | 3 072 |
| `firmware_esp32_poe_iso` | 1 282 320 | 81% | 22 736 | 3 072 |

> 产品文案可写「固件须小于 1536 KiB；C3/C5/C6 已用到 92–94%，接近告警线」，但不要承诺长期余量。

### 1.3 公共基线 `sdkconfig.defaults`（所有目标共用）

| 配置项 | 值 | 目的（注释原文/推断） |
|---|---|---|
| `CONFIG_COMPILER_OPTIMIZATION_PERF` | y | 性能优先编译 |
| `CONFIG_ESP_WIFI_IRAM_OPT` / `CONFIG_ESP_WIFI_RX_IRAM_OPT` / `CONFIG_LWIP_IRAM_OPTIMIZATION` | y | 转发热路径驻留 IRAM，避免 flash cache miss |
| `CONFIG_BOOTLOADER_LOG_LEVEL` | 2（WARN） | 减少 bootloader 日志 |
| `CONFIG_COMPILER_OPTIMIZATION_ASSERTIONS_SILENT` | y | assert 不带文件/表达式字符串，省 flash |
| `CONFIG_ESP_ERR_TO_NAME_LOOKUP` | n | `esp_err_to_name()` 只返回数字，省错误表 |
| `CONFIG_ESP_MAIN_TASK_STACK_SIZE` | 7168 | main 任务栈加大 |
| `CONFIG_ESP_SYSTEM_EVENT_TASK_STACK_SIZE` | 4096 | sys_evt 栈加大（事件回调里 ESP_LOG 很吃栈） |
| `CONFIG_ESPTOOLPY_FLASHSIZE*` | 4MB | 固定 4MB |
| `CONFIG_PARTITION_TABLE_CUSTOM` + filename | y / `partitions_example.csv` | 自定义 OTA 分区表 |
| `CONFIG_FREERTOS_USE_TRACE_FACILITY` / `USE_STATS_FORMATTING_FUNCTIONS` | y | 供 `tasks` 命令输出 |
| `CONFIG_LWIP_L2_TO_L3_COPY` / `IP_FORWARD` / `IPV4_NAPT` | y | NAT 路由必需 |
| `CONFIG_LWIP_DHCPS_MAX_STATION_NUM` | 16 | 下游 DHCP 客户端上限（编译期上限） |
| `CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240` | y | 默认 240 MHz（C3/C6 在各自文件里改为 160） |
| `CONFIG_ESP_WIFI_DYNAMIC_RX/TX_BUFFER_NUM` | 48 / 48 | WiFi 收发缓冲 |
| `CONFIG_ESP_WIFI_AMPDU_TX_ENABLED` / `TX_BA_WIN` | y / 32 | 吞吐优化 |
| `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE` | y | OTA 回滚（见 §8.4） |
| `CONFIG_MBEDTLS_TLS_CLIENT_ONLY` | y | 只保留 TLS 客户端，省 flash |
| mbedTLS ECP 曲线裁剪 | P-256/384/521 + Curve25519，其余关闭 | 省 flash（C3/C5 关键） |

### 1.4 各目标差异文件

| 文件 | 关键覆盖项 | 备注 |
|---|---|---|
| `sdkconfig.defaults.esp32s3` | `CONFIG_ESP_CONSOLE_UART_DEFAULT=n`、`CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y` | S3 控制台走原生 USB Serial/JTAG |
| `sdkconfig.defaults.esp32c3` | CPU 160 MHz；控制台 USB Serial/JTAG；`CONFIG_MBEDTLS_CERTIFICATE_BUNDLE_DEFAULT_CMN=y` | 省 flash：CA bundle 只保留常见根证书（注释称 C3 镜像是各目标中最大的；企业 RADIUS 一般用私有 CA，完整 bundle 也验证不了） |
| `sdkconfig.defaults.esp32c5` | CPU **240 MHz**（160 MHz 时 USB-JTAG 在 v1.0 芯片上会死，issue #272）；控制台 USB Serial/JTAG；`CONFIG_LOG_DEFAULT_LEVEL_WARN=y` | 注释另记：部分 v1.0 板（DevKit 上见过，XIAO ESP32C5 未见）240 MHz 冷启动会在 `system_early_init` panic 一次，复位后恢复 |
| `sdkconfig.defaults.esp32c6` | CPU 160 MHz；控制台 USB Serial/JTAG；`CONFIG_IEEE802154_ENABLED=n`；`CONFIG_LOG_DEFAULT_LEVEL_WARN=y` | 关掉未使用的 802.15.4（Zigbee/Thread）省 flash |
| `sdkconfig.defaults.eth_common` | `CONFIG_ETH_UPLINK=y`；`ETH_MDC_GPIO=23`、`ETH_MDIO_GPIO=18`、`ETH_USE_ESP32_EMAC=y` | 所有 LAN8720 以太网变体共用 |
| `sdkconfig.defaults.wt32_eth01` | `ETH_PHY_ADDR=1`、`ETH_PHY_POWER_GPIO=16` | WT32-ETH01 通过 GPIO16 给 PHY 上电 |
| `sdkconfig.defaults.esp32_poe_iso` | `ETH_PHY_ADDR=0`、`ETH_PHY_POWER_GPIO=12`、`ETH_RMII_CLK_OUTPUT=y`、`ETH_RMII_CLK_OUT_GPIO=17` | Olimex ESP32-POE-ISO 由 ESP32 在 GPIO17 输出 50 MHz RMII 时钟 |

上行模式由 `main/Kconfig.projbuild:13-22` 的 `UPLINK_TYPE` 选择（默认 `WIFI_STA_UPLINK`；ETH 变体置 `ETH_UPLINK`）；`ETH_MDC/MDIO/PHY_ADDR/PHY_POWER/RMII_CLK` 也都在这里定义（`main/Kconfig.projbuild:24-52`）。代码里用 `#if CONFIG_ETH_UPLINK` 区分两套初始化路径。

---

## 2. 各芯片差异

| 项目 | ESP32 | ESP32-S3 | ESP32-C3 | ESP32-C5 | ESP32-C6 | 依据 |
|---|---|---|---|---|---|---|
| 上行 | WiFi STA | WiFi STA | WiFi STA | WiFi STA | WiFi STA | `build_all_targets.sh:38-46` |
| CPU 主频（sdkconfig） | 240 MHz | 240 MHz | **160 MHz** | **240 MHz** | **160 MHz** | `sdkconfig.defaults:51`、`sdkconfig.defaults.esp32{c3,c5,c6}` |
| AP 最大连接数 | 8 | 8 | **5** | **5** | 8 | `include/router_config.h:24-29`；注释：统一 SRAM 的 C3/C5 只剩约 135 KB 堆；每客户端约 5 KB RAM |
| 5 GHz | 无 | 无 | 无 | **有**（仅 STA 上行频段偏好） | 无 | `include/wifi_config.h:15-20`（`WIFI_HAS_5GHZ` 仅 C5） |
| mDNS | 支持 | 支持 | 支持 | **不支持**（不编译 mdns） | 支持 | `main/esp32_nat_router.c:71-73,1676-1697`；`main/idf_component.yml` 的 `idf_target != "esp32c5"` 规则 |
| 控制台 | UART0 @115200 | **USB Serial/JTAG** | **USB Serial/JTAG** | **USB Serial/JTAG** | **USB Serial/JTAG** | `sdkconfig.defaults.*`；`main/esp32_nat_router.c:241-290` |
| PSRAM | **未启用** | **未启用** | **未启用** | **未启用** | **未启用** | `sdkconfig.defaults` 无 `CONFIG_SPIRAM*`；`build_esp32s3/config/sdkconfig.h` 中 `# CONFIG_SPIRAM is not set` |
| Flash | 4 MB | 4 MB | 4 MB | 4 MB | 4 MB | `sdkconfig.defaults:31-32` |
| bootloader 偏移 | `0x1000` | `0x0` | `0x0` | **`0x2000`** | `0x0` | `manifest_esp32_wifi.json`；ESP-IDF 默认 `CONFIG_BOOTLOADER_OFFSET_IN_FLASH`（ESP32/S2=0x1000，C5/P4/H4=0x2000，其余=0x0） |
| LED 灯带驱动 | RMT（`espressif/led_strip`） | RMT | RMT | **GPIO bit-bang** | RMT | `main/led_strip_status.c:26,129`；`main/CMakeLists.txt:5-9`（C5 不链接 led_strip） |
| OLED | — | 支持（128x64） | 支持（72x40） | — | — | `components/oled_display/include/oled_display.h:11-20` |
| 天线切换已知板 | 通用提示 | 通用提示 | 通用提示 | Waveshare ESP32-C5-Zero（GPIO26） | XIAO ESP32-C6（GPIO14 + EN GPIO3） | `include/router_config.h:61-67` |
| 恢复出厂按键 | GPIO0 | GPIO0 | GPIO9 | **GPIO28** | GPIO9 | `main/esp32_nat_router.c:321-330` |
| 日志默认级别 | INFO | INFO | INFO | **WARN** | **WARN** | `sdkconfig.defaults.esp32c5/esp32c6`；ESP32/S3/C3 无覆盖 |

补充要点：

- **5 GHz 只影响 STA 上行**：C5 可用 `set_sta_band auto|2.4|5`（NVS `sta_band`，`main/esp32_nat_router.c:1514-1525`、`wifi_connect_band_aware()` 534-631），实现方式是先扫 SSID、优先选 5 GHz（信道 >14）BSSID，不可用时回落另一频段。**AP 侧频段未显式配置**（`ap_config` 只设信道/隐藏/max_connection/beacon），C5 的 AP 是否可跑 5 GHz →「未明确」。
- **mDNS 在 C5 关闭是因为 flash 预算**（代码注释：「keep the image inside the app partition」），不是硬件限制。
- **控制台**：S3/C3/C5/C6 默认把控制台放在片内 USB Serial/JTAG；只接 UART 桥时只能看到 ROM/bootloader 日志，看不到应用日志（`README.zh-CN.md` 已列为"正常现象，不是烧录失败"）。ESP32 用 UART0 115200。C5 另有 240 MHz 与 USB-JTAG 的绑定关系（见 §1.4）。
- **PSRAM**：所有目标均未开启（`sdkconfig.defaults*` 里没有 `CONFIG_SPIRAM*`；S3 生成的配置中 `CONFIG_SOC_SPIRAM_SUPPORTED=y` 但 `# CONFIG_SPIRAM is not set`）。README 的性能调优建议全部围绕内部 RAM（堆）。
- **恢复出厂按键**在 ETH 变体中不启用（WT32-ETH01 的 GPIO0 被 ETH 时钟占用，`main/esp32_nat_router.c:334-339` 的 `#if !CONFIG_ETH_UPLINK`）。

---

## 3. 烧录参数

### 3.1 各芯片偏移（与 `firmware_*` 产物对应）

`manifest_*.json` 的十进制偏移与 `flasher_args.json` 互相印证；十六进制换算如下。

| 芯片 | bootloader | 分区表 | `otadata` | app | flash 模式 | flash 频率 | 依据 |
|---|---|---|---|---|---|---|---|
| ESP32（含 wt32_eth01 / poe_iso） | `0x1000` | `0x8000` | `0xF000` | `0x20000` | dio | 40m | `build/flasher_args.json`（实测）；`manifest_*.json` |
| ESP32-S3 | `0x0` | `0x8000` | `0xF000` | `0x20000` | dio | 80m | `build_esp32s3/flasher_args.json`（实测）；`manifest_esp32_wifi.json` |
| ESP32-C3 | `0x0` | `0x8000` | `0xF000` | `0x20000` | dio | 80m | `manifest_esp32_wifi.json`；频率取 ESP-IDF 目标默认值（项目未覆盖） |
| ESP32-C5 | **`0x2000`** | `0x8000` | `0xF000` | `0x20000` | dio | 80m | `manifest_esp32_wifi.json`；偏移与 ESP-IDF `CONFIG_BOOTLOADER_OFFSET_IN_FLASH` 默认一致 |
| ESP32-C6 | `0x0` | `0x8000` | `0xF000` | `0x20000` | dio | 80m | `manifest_esp32_wifi.json`；频率取 IDF 默认 |

- flash 模式/频率项目**没有**在 `sdkconfig.defaults*` 里覆盖，用的是 ESP-IDF 默认：`ESPTOOLPY_FLASHMODE` 默认 `DIO`；频率默认按芯片为 ESP32 40m、S3/C3/C5/C6 80m（IDF 5.5.4 `components/spi_flash/<target>/Kconfig.flash_freq`）。
- C5 的 bootloader 偏移是 `0x2000`（前两个扇区预留给 flash 加密用的 key manager），ESP32 才是 `0x1000`；`README.zh-CN.md` 明确提醒「不要混用其他芯片的参数」。
- `--flash_size detect`（README 示例）与 `4MB`（flasher_args）等价可用；分区表按 4 MB 布局，若芯片实际更大，未分配区域不会被使用。

### 3.2 esptool 命令

ESP32（README 原文示例，`README.md:98-108`）：

```bash
esptool.py --chip esp32 \
  --before default_reset --after hard_reset write_flash \
  -z --flash_mode dio --flash_freq 40m --flash_size detect \
  0x1000  firmware_esp32/bootloader.bin \
  0x8000  firmware_esp32/partition-table.bin \
  0xf000  firmware_esp32/ota_data_initial.bin \
  0x20000 firmware_esp32/esp32_nat_router.bin
```

ESP32-S3（`README.zh-CN.md`，含 460800 波特率）：

```bash
python -m esptool --chip esp32s3 -p /dev/cu.usbmodem1101 -b 460800 \
  --before default_reset --after hard_reset write_flash \
  --flash_mode dio --flash_size detect --flash_freq 80m \
  0x0     build_esp32s3/bootloader/bootloader.bin \
  0x8000  build_esp32s3/partition_table/partition-table.bin \
  0xf000  build_esp32s3/ota_data_initial.bin \
  0x20000 build_esp32s3/esp32_nat_router.bin
```

其余芯片把 `--chip` 与 bootloader 偏移换掉即可（C5 用 `--chip esp32c5` 且 bootloader 改 `0x2000`）。也可直接用构建目录里的参数文件：`write_flash "@flash_args"`（`README.zh-CN.md`）。

### 3.3 idf.py 命令

```bash
# 单目标（默认 ESP32，使用 ./sdkconfig）
idf.py build
idf.py flash monitor

# 指定变体（与发布脚本同布局）
idf.py -B build_esp32s3 -D SDKCONFIG=sdkconfig.esp32s3 \
       -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.defaults.esp32s3" build

# S3 便捷脚本：自动激活 ESP-IDF 5.5.4
./build_esp32s3.sh                 # 构建（BUILD_DIR=build_esp32s3, SDKCONFIG=sdkconfig.esp32s3）
./build_esp32s3.sh --clean         # fullclean 后构建
./build_esp32s3.sh --flash         # 构建后烧录（自动选口）
./build_esp32s3.sh -p /dev/cu.usbmodem1101 --monitor
./build_esp32s3.sh --dry-run       # 只打印 idf.py 命令

# 全变体依次构建并把产物复制到 firmware_*/（要求已 source ESP-IDF export.sh）
./build_all_targets.sh
```

- `build_esp32s3.sh` 可用环境变量覆盖：`IDF_TARGET_VERSION`（默认 5.5.4）、`IDF_ACTIVATE`（激活脚本路径，默认 `~/.espressif/tools/activate_idf_v5.5.4.sh`）、`BUILD_DIR`、`SDKCONFIG`；会检测 build 目录缓存的目标芯片是否冲突（不一致时要求 `--clean`）；构建后打印 app 占 ota_0 百分比，≥95% 时告警（`build_esp32s3.sh:25-30,171-176,200-213`）。
- `app-flash` 只写应用（不动 bootloader/分区表）；`erase-flash` 可整片擦除（`README.zh-CN.md` 常见问题）。
- 仅接 UART 口看不到应用日志时，可把 `sdkconfig.defaults.esp32s3` 改回 UART 控制台（`CONFIG_ESP_CONSOLE_UART_DEFAULT=y` / `USB_SERIAL_JTAG=n`）后重新 `set-target` 构建（`README.zh-CN.md`）。
- ESP-IDF 版本要求：**5.5.4**，不要用 ESP-IDF 6.x（`json`/cJSON 组件在 6.x 被移除，配置阶段会报 `Failed to resolve component 'json'`，`README.md:138`）。
- 组件依赖（`main/idf_component.yml` + `dependencies.lock`）：`esp_wireguard`（git，`github.com/martin-ger/esp_wireguard_idf_5.5.x`）、`espressif/led_strip 3.1.1`、`espressif/mdns 1.14.1`（C5 不拉取）。首次构建需联网拉组件；S3 脚本对组件拉取失败给了代理提示（`build_esp32s3.sh:188-198`）。

### 3.4 Web Installer（浏览器烧录）

页面：`index.html`，使用 **esp-web-tools@10**（`https://unpkg.com/esp-web-tools@10/dist/web/install-button.js?module`），通过 `<esp-web-install-button manifest="...">` 注入；要求浏览器支持 **Web Serial API**，页面推荐 **Chrome / Edge / Opera**，并提示「先关闭其它串口监视器」。README 给出的入口是 `https://martin-ger.github.io/esp32_nat_router/`。

页面提供 3 个清单（`<select id="variant">` 下拉切换）：

| 下拉项 | 清单文件 | 覆盖芯片 |
|---|---|---|
| ESP32 / ESP32-Cx / ESP32-S3（WiFi 上行） | `manifest_esp32_wifi.json` | ESP32、ESP32-S3、ESP32-C3、ESP32-C6、ESP32-C5 |
| WT32-ETH01（以太网上行） | `manifest_wt32_eth01.json` | ESP32 |
| Olimex ESP32-POE-ISO（以太网上行，PoE） | `manifest_esp32_poe_iso.json` | ESP32 |

清单结构（以 `manifest_esp32_wifi.json` 为例）：

```json
{
  "name": "ESP32 NAT Router",
  "version": "2.5.0",
  "new_install_prompt_erase": true,
  "builds": [
    { "chipFamily": "ESP32",
      "parts": [
        { "path": "firmware_esp32/bootloader.bin",          "offset": 4096 },
        { "path": "firmware_esp32/partition-table.bin",     "offset": 32768 },
        { "path": "firmware_esp32/ota_data_initial.bin",    "offset": 61440 },
        { "path": "firmware_esp32/esp32_nat_router.bin",    "offset": 131072 }
      ] }
  ]
}
```

- 字段含义：`chipFamily` 用于按探测到的芯片过滤；`parts[].offset` 为**十进制**写入偏移；`new_install_prompt_erase: true` 表示全新安装时提示先擦除。
- `manifest_wt32_eth01.json` / `manifest_esp32_poe_iso.json` 结构相同，只有一组 `ESP32` 条目，路径分别指向 `firmware_wt32_eth01/*`、`firmware_esp32_poe_iso/*`。
- 发布流程要求同时升级 `CMakeLists.txt` 的 `PROJECT_VER` 与各 `manifest_*.json` 的 `version`（`CLAUDE.md`「Releases」），当前均为 **2.5.0**。

### 3.5 PlatformIO（IDE / 单目标）

`platformio.ini` 明确注明「多目标构建请用 idf.py + `build_all_targets.sh`（IDF 5.5.4）；本文件用于 IDE 集成和单目标 PlatformIO 构建」。

| 项 | 值 |
|---|---|
| platform | `espressif32@^6.8.0` |
| framework | `espidf` |
| `src_dir` | `main` |
| 分区表 | `board_build.partitions = partitions_example.csv` |
| 监视器 | `monitor_filters = direct`、`monitor_speed = 115200` |

已配置的 env（每个通过 `board_build.cmake_extra_args` 传 `SDKCONFIG_DEFAULTS`）：

| env | board | 备注 |
|---|---|---|
| `esp32dev` | esp32dev | `sdkconfig.defaults` |
| `esp32-c3-devkitm-1` | esp32-c3-devkitm-1 | + `sdkconfig.defaults.esp32c3` |
| `esp32-s3-devkitc-1` | esp32-s3-devkitc-1 | + `sdkconfig.defaults.esp32s3`（含被注释的 `esp32-s3-debug` 模板） |
| `esp32-c5-devkitc-1` | esp32-c5-devkitc-1 | + `sdkconfig.defaults.esp32c5` |
| `esp32-c6-devkitc-1` | esp32-c6-devkitc-1 | + `sdkconfig.defaults.esp32c6` |
| `wt32-eth01` | wt32-eth01 | defaults + eth_common + wt32_eth01，并 `-DSDKCONFIG=sdkconfig.eth` |

注意：`platformio.ini` **没有** Olimex ESP32-POE-ISO 的 env；PlatformIO 实际拉取的 ESP-IDF 版本由 platform 包决定，与项目脚本锁定的 5.5.4 是否一致「未明确」。

---

## 4. 首次启动

### 4.1 出厂默认值

| 项目 | 默认值 | 依据 |
|---|---|---|
| AP SSID | `ESP32_NAT_Router`（下划线） | `main/esp32_nat_router.c:1339-1342` |
| AP 密码 | 空 → **开放热点**（`WIFI_AUTH_OPEN`，即使默认认证模式是 WPA2/WPA3，密码 <8 字符时强制开放） | `main/esp32_nat_router.c:962-966,1068-1072` |
| AP IP | `192.168.4.1/24` | `include/wifi_config.h:49`（`DEFAULT_AP_IP`）；`main/esp32_nat_router.c:1347-1350` |
| DHCP 地址池 | 由 AP IP 推算：`192.168.4.2` 起，最多 100 个租约（`.2`–`.101`） | `components/dhcpserver/dhcpserver.c:1406-1418`；`main/dhcp_manager.c:69-97`；`DHCPS_MAX_LEASE=0x64` |
| DHCP 下发 DNS | 已配置上行：`1.1.1.1`（可被 `ap_dns` / VPN DNS 覆盖）；未配置 STA 时指向 AP 自身（配合强制门户） | `main/esp32_nat_router.c:1136-1144` |
| 上行静态 IP 时的默认 DNS | `8.8.8.8`（`DEFAULT_DNS`） | `main/esp32_nat_router.c:149,920-927` |
| 主机名 | `esp32-nat-router` | `include/router_config.h:18`；`main/esp32_nat_router.c:1355-1359` |
| mDNS 名 | `<hostname>.local`，即 `esp32-nat-router.local`（C5 无 mDNS） | `main/esp32_nat_router.c:1676-1697` |
| Web 端口 | 80（NVS `web_port`，`web_disabled=0` 时启动） | `main/esp32_nat_router.c:1663-1673` |
| Web 密码 | **默认无密码**（页面提示「Anyone on this network can access router settings. Set a password below.」） | `components/http_server/http_server.c:1550-1560,795`；`include/web_password.h` |
| AP 认证模式 | 0 = WPA2/WPA3（`set_ap_auth` 可改 WPA2-only / WPA3-only） | `main/esp32_nat_router.c:852-859` |
| NAT | 开启（`ap_nat=1`，NVS 可改为路由模式） | `main/esp32_nat_router.c:1453-1460` |
| AP 隐藏 / 仅已知客户端 | 均关闭 | `main/esp32_nat_router.c:1462-1478` |
| 国家码 | `01`（world-safe） | `main/esp32_nat_router.c:102,1502-1512` |
| TX 功率 | 未设置 = 芯片默认最大值 | `main/esp32_nat_router.c:1622-1634` |
| LED / LED 灯带 / 天线 / OLED | 均未配置 = 关闭 | 见 §5、§6、§7 |
| SSH 远程控制台 | 关闭，开启后默认端口 22 | `components/remote_console/remote_console.c:70-71` |
| 命令历史（FAT） | 开启（`CONFIG_STORE_HISTORY=y`，挂载 `storage` 分区到 `/data`） | `main/Kconfig.projbuild:3-10`；`main/esp32_nat_router.c:206-224` |

### 4.2 `app_main()` 初始化顺序（供说明书「首次上电」章节）

`main/esp32_nat_router.c:1274-1805` 顺序：

1. `nvs_flash_init()`（失败/新版本时整片 NVS 擦除重建）；加载日志级别；恢复时区（NVS `tz`）。
2. **OTA 自检**：若运行分区状态为 `PENDING_VERIFY`，立即 `esp_ota_mark_app_valid_cancel_rollback()` 确认新固件（§8.4）。
3. 挂载 FAT（命令历史）；从 NVS 读取全部配置（STA/AP/静态 IP/端口映射/DHCP 保留/ACL/LED/天线/统计/TTL/看门狗/VPN/WPA 企业级参数…）。
4. 应用天线切换 GPIO。
5. 创建 STA 重连退避定时器（仅 WiFi 上行）。
6. 初始化 WiFi AP+STA 或 Ethernet + WiFi AP；STA 连接、AP 启动、NAPT 在事件回调里启用。
7. 初始化 LED 灯带；应用 TX 功率、WiFi 国家码。
8. 启动 LED 状态线程（兼 BOOT 键轮询做恢复出厂）。
9. 启用 NAPT 并恢复端口映射。
10. 启动 Web 服务器 → mDNS → PCAP（TCP 19000）→ SSH（默认关）→ syslog（默认关）→ OLED → 串口控制台命令注册。
11. 打印终端欢迎语（`ESP32 NAT ROUTER` / `Type 'help' …`；ETH 变体打印 `ESP32 Ethernet-to-WiFi NAT Router`），进入 linenoise 命令循环。

### 4.3 首次配置路径（README「First Boot」）

1. 连开放热点 `ESP32_NAT_Router`；
2. 浏览器打开 `http://esp32-nat-router.local` 或 `http://192.168.4.1`；
3. 在 Getting Started 页配置上行 WiFi 与 AP 参数；
4. 点 **Save & Reboot**。

也可用串口控制台 `set_sta` / `set_ap` / `set_ap_ip` 等命令配置（`main/esp32_nat_router.c:1739-1743` 会提示未配置时用 `set_sta`、`set_ap`）。

---

## 5. LED 状态

### 5.1 两种指示方式（互斥，均默认关闭）

| 方式 | NVS 键 | 默认 | 命令 | 说明 |
|---|---|---|---|---|
| 普通 GPIO LED | `led_gpio`（-1=关） | 关闭 | `set_led_gpio <0-48\|none>`（需重启） | 另有 `led_low`（低电平有效，默认 0=高有效），`set_led_lowactive true\|false` 立即生效 |
| 可寻址灯带 WS2812/SK6812 | `ls_gpio`（-1=关） | 关闭 | `set_led_strip <0-48\|none>`（需重启） | 单颗灯，颜色表状态；C5 用 GPIO bit-bang 驱动 |

依据：`main/esp32_nat_router.c:1365-1385`、`components/cmd_router/cmd_router.c:2245-2450`、`include/led_strip_status.h`。

### 5.2 普通 GPIO LED 语义

| 状态 | LED 表现 | 依据 |
|---|---|---|
| 上行未连接 | 灭（`ap_connect=0`） | `main/esp32_nat_router.c:357-360` |
| 上行已连接 | 常亮（`ap_connect=1`；低有效则取反） | 同上 |
| 有流量 | 每次热路径收发翻转一次电平，形成"闪烁"；仅在已连接时；状态线程每秒把电平恢复为连接状态 | `main/netif_hooks.c:210-218,263-271`；`main/esp32_nat_router.c:176,359` |
| 长按 BOOT 键期间 | 每 50 ms 快速翻转，视觉反馈 | `main/esp32_nat_router.c:374-377` |

### 5.3 WS2812 灯带语义（`led_strip_status.c` 精确提取）

每 50 ms 更新一次（`POLL_INTERVAL_MS`），优先级：恢复出厂 > 流量闪 > 未连接 > 已连接。

| 状态 | 颜色 | RGB 值（非 C5 与 C5 完全相同） | 时序/细节 |
|---|---|---|---|
| 上行未连接 | 红色呼吸 | `phase<20` 时 `R = 5 + phase*2`（5→43）；`phase>=20` 时 `R = 5 + (40-phase)*2`（45→7）；即 R 在 5–45 间呼吸，G=B=0 | `phase = tick % 40`，每个 tick 50 ms → 约 2 s 一个呼吸周期 |
| 上行已连接 | 绿色，亮度随客户端数增加 | `G = 8 + 6*N`，上限 `60`（N=`connect_count`，额外量封顶 52），R=B=0 | N=0 → 8；N≥9 → 60；约 50 ms 刷新 |
| 有业务流量（仅已连接时） | 青白色单次闪光 | `(40, 60, 60)`，显示 1 个 tick（约 50 ms）后回到绿色 | `traffic_flag` 由热路径置位，更新时消费一次 |
| 长按 BOOT 键（恢复出厂流程中） | 红/蓝快速交替 | `(60,0,0)` 与 `(0,0,60)` 交替 | `tick & 1` 每次更新（50 ms）切换一次 |
| 未连接且无流量 | 仅红色呼吸（流量旗标被清掉但不显示闪光） | — | 代码先清 `traffic_flag`，`ap_connect=0` 时落到红色分支 |

依据：`main/led_strip_status.c:92-124`（C5）、`190-225`（RMT）；头文件注释 `include/led_strip_status.h:3-11` 是简化描述（"Yellow pulse — connecting" 与实际代码的红色呼吸不完全一致，写说明书时以代码为准）。

### 5.4 C5 的 bit-bang 驱动差异

- **不依赖 RMT**：直接用 `GPIO_OUT_W1TS/W1TC` 寄存器 + CPU 周期计数软件定时，省掉 RMT 驱动约 10 KB flash（`main/led_strip_status.c:1-6,23-55`）；CMake 里 C5 也不链接 `led_strip` 组件（`main/CMakeLists.txt:5-9`）。
- 时序按 `CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ` 换算：T0H=400 ns、T1H=850 ns、周期 1250 ns、reset >50 µs（实际 55 µs）；发送 24 bit 期间关中断（`portDISABLE_INTERRUPTS()`），GRB 顺序。
- 其他芯片走 `espressif/led_strip` 组件的 RMT 后端：`max_leds=1`、`LED_MODEL_WS2812`、GRB、10 MHz 分辨率、无 DMA（`main/led_strip_status.c:151-183`）。
- 支持型号：WS2812 / SK6812（外部型，README 写"LED strip (WS2812/SK6812)"；代码按 WS2812 单灯驱动）。

### 5.5 亮度配置

**未明确**：没有任何 NVS 键或命令可调 LED 亮度。亮度是硬编码的：红色呼吸 5–45、绿色 `8+6*N`（≤60）、流量闪 `(40,60,60)`、恢复出厂 `(60,0,0)/(0,0,60)`。若产品说明书需要"亮度可调"功能，需新增代码。

---

## 6. OLED 显示屏

### 6.1 支持范围

| 项目 | ESP32-C3 | ESP32-S3 | 其它芯片 |
|---|---|---|---|
| 驱动/型号 | SSD1306 I2C，**72×40**（0.42"，列偏移 28） | SSD1306 I2C，**128×64**（Heltec WiFi LoRa 32 V3） | 编译为空实现（不支持） |
| I2C 地址 / 速率 | `0x3C` / 400 kHz | `0x3C` / 400 kHz | — |
| 默认 SDA / SCL | **GPIO5 / GPIO6** | **GPIO17 / GPIO18** | — |
| 板级附加引脚 | — | VEXT 电源 `GPIO36`（低=开）、OLED 复位 `GPIO21` | — |
| 默认启用 | **关闭**（需 `set_oled enable` 并重启） | **关闭** | — |
| NVS 键 | `oled_en`（0/1）、`oled_sda`、`oled_scl` | 同左 | — |
| 命令 | `set_oled <enable\|disable>`、`set_oled_gpio <sda> <scl>`（均需重启） | 同左 | 命令不注册 |

依据：`components/oled_display/include/oled_display.h:11-20`、`components/oled_display/oled_display.c:1-5,42-66,169-211,337-357`、`components/cmd_router/cmd_router.c:3788-3860`。

> 注意：`main/esp32_nat_router.c:1710` 的注释写「ESP32-S3 defaults to enabled on GPIO17/18」，但实现（`oled_display_get_config`，`oled_display.c:499-519`）在 NVS 无 `oled_en` 时返回 disabled。**以代码为准：默认关闭**。这是注释与实现的又一处不一致。

### 6.2 显示内容

**C3（72×40，单页，每 2 s 刷新）**：5 行 5×7 小字（列偏移 28）

| 行 | 内容 |
|---|---|
| 0 | AP SSID（空则 `NO AP`） |
| 1 | 已连接：`UP <RSSI>dBm`；VPN 已连接：`VPN <RSSI>dBm`；未连接：`DOWN` |
| 2 | 上行 IP（右对齐截断）；无 IP：`No IP` |
| 3 | `Clients: <N>` |
| 4 | `x.x/y.y MB`（STA 上行发送/接收字节，MiB） |

**S3（128×64，双页，每 5 s 切换）**：大号 2× 标签 + 5×7 正文

| 页 | 内容 |
|---|---|
| 1/2 | `AP` + AP SSID（空则 `NO AP`）；`UP` + 上行 SSID（空则 `NO UPLINK`）；底部 `Page 1/2` |
| 2/2 | `AP IP` + AP IP；`STA IP` + 上行 IP（断开显示 `DOWN`）；底部 `<RSSI>dB C:<N> 2/2` 或 `UP C:<N> 2/2` / `C:<N> 2/2` |

- 任务优先级 2、栈 3072；每 30 次刷新调用一次 `resync_connect_count()`；I2C 写失败会打印日志并停止刷新（`oled_display.c:359-442`）。
- 仅支持 5×7 ASCII 字库（`font5x7.h`），非 ASCII 字符显示 `?`（SSID 中文会退化为 `?`）。

---

## 7. 天线 / TX 功率 / 国家码 / 恢复出厂

### 7.1 天线切换（RF switch）

| 项目 | 说明 |
|---|---|
| 机制 | 一个"选择"GPIO 电平 + 可选"使能"GPIO（拉低使能，脉冲 10 ms 后设置选择脚）；0=板载天线，1=外置天线 |
| 默认 | 关闭（`ant_gpio=-1`，引脚不动） |
| NVS 键 | `ant_gpio`、`ant_en`、`ant_sel` |
| 命令 | `set_antenna [<gpio>] <0\|1> [<enable_gpio>]`、`set_antenna off`；`set_antenna <0\|1>` 复用已配置引脚；立即生效、掉电保持 |
| 已知板 | Waveshare ESP32-C5-Zero：控制 GPIO26，无使能脚（0=板载，1=外置 IPEX-1）；XIAO ESP32-C6：控制 GPIO14 + 使能 GPIO3（0=板载陶瓷，1=外置） |
| C6 兼容键 | 旧键 `rf_switch`（0/1）仍被识别，并映射到 GPIO14/GPIO3；`set_rf_switch_XIAO <0\|1>` 保留为包装命令 |
| 其它芯片提示 | `ANTENNA_BOARD_HINT`：「查看板卡原理图确认驱动 RF 开关的 GPIO」 |

依据：`main/esp32_nat_router.c:1187-1272,1387-1413`；`include/router_config.h:47-85`；`components/cmd_router/cmd_router.c:2740-2900`。

### 7.2 TX 功率

- 命令 `set_tx_power <dBm>`：**2–20 dBm**，`0` = 最大/默认；内部按 `dBm*4` 写入 qdBm（`esp_wifi_set_max_tx_power`），立即生效并保存到 NVS `tx_power`，重启后在 `esp_wifi_start()` 之后重新应用。
- 命令帮助注明实际量化档位：2, 5, 7, 8, 11, 13, 14, 15, 16, 18, 20 dBm；读取值按 `0.25 dBm` 精度打印。
- 默认：NVS 无 `tx_power` 时不调用设置（保持芯片/驱动默认最大功率）。
- 依据：`components/cmd_router/cmd_router.c:2580-2640`；`main/esp32_nat_router.c:1622-1634`。

### 7.3 国家码与信道限制

- NVS `wifi_cc`，默认 **`01`（world-safe）**；命令 `set_wifi_country <CC>`（2 字符 ISO 3166，自动转大写，立即生效并保存）。
- 启动时在 WiFi 初始化之后调用 `esp_wifi_set_country_code(cc, true)`——第二个参数 `true` 即启用 802.11d 提示，信道/功率受所选国家码约束；失败只告警不中断（`main/esp32_nat_router.c:1636-1644`）。
- **AP 信道**：WiFi 上行变体 AP 信道固定为 0（自动，跟随 STA 或由驱动选择）；ETH 上行变体可用 `set_ap_channel <1-13>`（NVS `ap_channel`，0=自动，代码只接受 1–13，`main/esp32_nat_router.c:108-110,1491-1500`、`cmd_router.c:3029`）。
- **STA 频段偏好（仅 C5）**：`set_sta_band auto|2.4|5`（NVS `sta_band`）：先定向扫描该 SSID，优先选目标频段中 RSSI 最好的 BSSID，另一频段作为回退；回退时打印告警（`main/esp32_nat_router.c:534-641`、`cmd_router.c:3131`）。
- 5 GHz 产品说明注意：**这是上行 STA 的选择能力**，不是"路由器自己发 5 GHz 热点"的承诺。

### 7.4 恢复出厂

| 方式 | 触发 | 行为 |
|---|---|---|
| 按键（仅 WiFi 上行变体） | 上电运行时长按 **BOOT** 键 **5 s**（`FACTORY_RESET_HOLD_MS=5000`，每 50 ms 轮询） | 按住期间 LED/LED 灯带快速闪；到时写日志 `BOOT button held %d ms - factory reset!`，`nvs_erase_all()` 清空 `esp32_nat` 命名空间 → `esp_wifi_restore()` → `esp_restart()` |
| 命令 `factory_reset` | 串口控制台或 SSH 远程控制台 | 同上（`nvs_erase_all` + `esp_wifi_restore` + `esp_restart`），日志 `Factory reset: NVS namespace 'esp32_nat' erased, restarting...` |
| Web UI | **无**恢复出厂入口 | Danger zone 只有「Web UI 接口绑定」和「禁用 Web UI」，没有擦除配置按钮 |

- BOOT 键 GPIO：ESP32/S3=GPIO0、C3/C6=GPIO9、C5=**GPIO28**；ETH 变体不启用该按键（GPIO0 被 ETH 时钟占用）。
- **擦除范围**：NVS 命名空间 `esp32_nat` 的**全部键**（含 `ssid`/`passwd`、`ap_ssid`/`ap_passwd`/`ap_ip`、`hostname`、`web_password`、`vpn_privkey`/`vpn_pubkey`/`vpn_psk`、端口映射、DHCP 保留、ACL 规则、LED/OLED/天线配置、日志级别等），然后 `esp_wifi_restore()` 恢复 WiFi 驱动自身持久化配置。**不触碰** `phy_init` 分区的 RF 校准数据（代码只操作 NVS 命名空间）。
- Web 配置导入（`/api/config-import`）也会先 `nvs_erase_all()` 再写入导入的键（`components/http_server/http_server.c:721`）——那是"恢复配置"，不是出厂重置。
- 依据：`main/esp32_nat_router.c:321-330,332-415`；`components/cmd_system/cmd_system.c:151-183`。

---

## 8. 版本、构建日期与 OTA 回滚

### 8.1 版本号来源

- `CMakeLists.txt:5`：`set(PROJECT_VER "2.5.0")` → 编译进 `esp_app_desc_t.version`，也是启动日志和 Web/控制台显示的版本。
- `manifest_*.json` 的 `"version"` 同为 `2.5.0`（Web Installer 显示用）；发布时两处必须一起改（`CLAUDE.md`）。
- `version` 控制台命令打印的是 **IDF 版本 + 芯片信息**（型号/核数/特性/flash 大小/修订号），**不含固件版本号**（`components/cmd_system/cmd_system.c:101-119`）。

### 8.2 构建日期 = ISO 格式

- 编译期写入 `esp_app_desc.date/time`（`__DATE__`/`__TIME__`）。`CMakeLists.txt:9-16` 特意用一个 `force_app_desc_rebuild` 目标在每次构建前删除 `esp_app_desc.c.obj`，保证时间戳是当前构建时间。
- `include/build_info.h:13-46` 的 `format_build_date()` 把 `__DATE__` 的 `"Nov 25 2026"` 转成 **`YYYY-MM-DD`**，解析失败则原样输出。
- 展示位置：
  - Web 页脚：`v<ver> / Build <YYYY-MM-DD> <HH:MM:SS> / ESP-IDF <idf_ver> / Source code`（页脚模板 `components/http_server/pages/page_index.h:55-62`，填充在 `http_server.c:1597-1607`）；
  - 配置页「设备管理」表：`Running / Chip / Version / Built`（`http_server.c:2346-2380`），其中 `Built` 为 `<YYYY-MM-DD> <HH:MM:SS>`；
  - 控制台 `show ota`：`Firmware version:`、`Built: <YYYY-MM-DD> <HH:MM:SS>`、`IDF version:`、`Running partition:`、`Next OTA partition:`、`Image state:`（`cmd_router.c:1876-1914`）；
  - MQTT Home Assistant 自动发现里的 `sw` 字段 = 版本号（`components/mqtt_ha/mqtt_ha.c:99-107`）。

### 8.3 启动日志里的版本行

- **仓库代码本身在启动时不打印固件版本**：`main/esp32_nat_router.c` 里的启动横幅只有 `ESP32 NAT ROUTER / Type 'help' ...`（1729-1744），没有版本/构建日期。任务描述中「main 中版本与构建日期打印」与代码不符——版本打印在 `cmd_router`（`show ota`）、`http_server`（Web 页脚/配置页）与 MQTT 里。
- 启动日志中的 `App version` 行来自 **ESP-IDF 的 `app_init`**（`esp_app_format/esp_app_desc.c` 的 `init_show_app_info`，编译期受 `LOG_LOCAL_LEVEL >= INFO` 控制），格式如：

  ```
  I (xx) app_init: Application information:
  I (xx) app_init: Project name:     esp32_nat_router
  I (xx) app_init: App version:      2.5.0
  I (xx) app_init: Compile time:     Nov 25 2026 12:34:56
  I (xx) app_init: ESP-IDF:          v5.5.4
  ```

  注意这行 `Compile time` 是 `__DATE__` 原文（英文月份），**不是** ISO 格式；ISO 转换只发生在 Web/控制台。且 **C5/C6 默认日志级别为 WARN**（`sdkconfig.defaults.esp32c5/esp32c6`），会抑制这些 INFO 级启动行；ESP32/S3/C3 默认 INFO 可见。

### 8.4 OTA 升级与回滚规则

- 分区布局为双 OTA（`ota_0` / `ota_1` 各 1536 KiB），`otadata` 记录启动选择。
- `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y`（`sdkconfig.defaults:60`）。
- 启动确认逻辑：`app_main()` 一开始检查运行分区状态，若为 `ESP_OTA_IMG_PENDING_VERIFY` 就立即 `esp_ota_mark_app_valid_cancel_rollback()` 确认（`main/esp32_nat_router.c:1290-1298`）。**实际含义**：新固件只要跑到 `app_main` 这一行就被标记为有效；"回滚"只覆盖「新镜像根本起不来/在这之前崩溃」的情况，之后的运行时故障不会再自动回滚。产品文案不要写成"新固件运行异常会自动回滚"。
- 升级方式：Web UI 上传（`/api/ota-upload`，`http_server.c:1006-1145`）。
  - 校验：请求体非空、大小不得超过目标分区（1536 KiB）→ `esp_ota_begin` → 首块校验 `esp_image_header_t.magic`（否则 `Invalid firmware file (bad magic)`）→ 校验 `chip_id` 与本机一致（否则 `Wrong chip type (firmware: 0x%04X, this device: 0x%04X)`）→ 逐块写 → `esp_ota_end` 校验镜像 → `esp_ota_set_boot_partition` → **3 秒后重启**。
  - 失败文案包括：`File too small to be firmware`、`Invalid firmware file (bad magic)`、`Wrong chip type (...)`、`Firmware too large for partition`、`OTA begin failed`、`OTA write failed`、`Firmware validation failed: …`、`Failed to set boot partition`。
- `show ota` 可查看运行分区、下一 OTA 分区、镜像状态（new / pending verify / valid / invalid / aborted）与 last invalid 分区。
- 升级不修改 bootloader/分区表（Web Installer 才会全量写 4 个区）；日常"只更新应用"可用 `idf.py app-flash`。
- 构建侧约束：app 必须 < 1536 KiB，否则 `idf.py` 直接失败；接近 95% 时脚本告警（§9.4）。

---

## 9. 性能与资源

### 9.1 吞吐

| 指标 | 数值 | 来源 |
|---|---|---|
| 官方特性描述 | **15+ Mbps** 吞吐（NAT 转发） | `README.md:37` |
| 实际预期区间 | **5–15 Mbps**（"reasonable conditions"；可跑单个视频流；非专业家用路由器替代品） | `README.md:162` |
| 每客户端 RAM | 约 **5 KB** | `include/router_config.h:23`；`README.md:56` |

### 9.2 影响性能的因素（README「Performance」）

- 芯片算力（单核/双核、主频）与可用于缓冲的 RAM；WiFi 信号强度与频段拥塞。
- 附加功能都会加延迟：**VPN、ACL、每客户端统计、抓包**；默认关闭的功能够用时完全关掉是最高性能配置。
- 默认配置只常驻 **Web 界面**；在 RAM 小的 **C3/C5**（DRAM 与 IRAM 合并）上，关掉 Web 界面可多出缓冲空间、进一步提升吞吐；需要时可通过远程控制台重新打开（需重启）。
- 固件侧已做的优化：转发热路径函数 `IRAM_ATTR`、`netif_hooks.c` 单独 `-O2`、WiFi/lwIP IRAM 优化、48/48 动态 WiFi 缓冲、AMPDU TX、CPU 性能优化编译（`main/CMakeLists.txt`、`sdkconfig.defaults:1-7,53-57`）。

### 9.3 堆/内存观察方法（写说明书"怎么看剩余内存"）

| 手段 | 命令/位置 | 输出 |
|---|---|---|
| 当前 + 历史最小堆 | 串口/SSH 控制台 `heap` | `Current heap size: <bytes> (minimal: <bytes>)`（`esp_get_free_heap_size()` + `heap_caps_get_minimum_free_size(MALLOC_CAP_DEFAULT)`，`cmd_system.c:187-192`） |
| 系统状态汇总 | 控制台 `show status` | 运行时间、STA/AP 状态、客户端数、TX/RX 字节、CPU 温度（芯片支持时）、`Free heap: <bytes>`，以及每客户端明细（`cmd_router.c:1600-1660`） |
| 任务栈余量 | 控制台 `tasks` | `Task Name/Status/Prio/HWM/Task#`，HWM 为历史最小剩余栈（需 `CONFIG_FREERTOS_USE_TRACE_FACILITY` + `USE_STATS_FORMATTING_FUNCTIONS`，基线已开） |
| 编译期占用 | `idf.py size` / `idf.py size-components` | 各组件 flash/IRAM/DRAM 占用（README 与构建脚本提示用） |
| 运行期日志 | `log_level <level>`（可持久化到 NVS `log_level`） | 临时提高日志级别定位问题。未保存时编译期默认级别为 INFO（C5/C6 因 `CONFIG_LOG_DEFAULT_LEVEL_WARN` 为 WARN）；`log_level` 不带参数时显示的 "WARN (2)" 只是未保存时的兜底提示 |
| 远程/MQTT | SSH 控制台（`rc_enabled`）、MQTT HA 遥测 | 同控制台命令；MQTT 周期发布状态（`CONFIG_MQTT_HOMEASSISTANT`，默认编译进固件，仅配置后启用） |

README 的建议：「Have a look at remaining heap size if in doubt」（不确定时看剩余堆）。

### 9.4 Flash 占用与告警阈值

- 判定基准：`ota_0` = **1536 KiB = 1 572 864 B**；`idf.py` 装不下即构建失败。
- 两个构建脚本都在 **≥95%** 时告警：
  - `build_all_targets.sh:70-74,152-171`：`OTA_SLOT_BYTES=1536*1024`、`OTA_MAX_PERCENT=95`，每个目标构建后打印 `ota_0 usage: <size> / <bytes> (<pct>%, <free> free)`，≥95% 打印 warning 并建议 `idf.py size-components`。
  - `build_esp32s3.sh:30,200-213`：同样 1536 KiB/95%，并提示剩余百分比。
- 当前发布镜像占比如 §1.2：C6 94%、C5 93%、C3 92%、ESP32/S3 87%、两个以太网变体 81%。C3/C5 曾被压缩到 99% 以上（`build_all_targets.sh:150-151` 注释），因此 C3 用精简 CA bundle、C5 关 mDNS、C6 关 IEEE 802.15.4。
- 省 flash 的既有手段：mbedTLS 客户端-only + 曲线裁剪（`sdkconfig.defaults`）、C3 精简 CA bundle、C5 关 mDNS、C6 关 IEEE 802.15.4、C5/C6 日志级别 WARN、C5 灯带用 bit-bang（省约 10 KB）。

---

## 10. 未明确 / 需产品侧确认

| # | 事项 | 现状 |
|---|---|---|
| 1 | C5 的 **AP 侧**是否支持 5 GHz 热点 | 代码只实现 STA 频段偏好，AP 频段未配置 →「未明确」 |
| 2 | LED 亮度配置 | 无 NVS 键/命令，亮度硬编码 →「未明确」（不可调） |
| 3 | 各板实际 flash 容量 | 构建固定按 4 MB；8 MB 板未被利用 →「未明确」是否有计划 |
| 4 | PlatformIO 实际使用的 ESP-IDF 版本 | `espressif32@^6.8.0` 未锁 IDF 小版本，与脚本的 5.5.4 是否一致「未明确」 |
| 5 | C5 v1.0 板 240 MHz 冷启动偶发 panic 的板卡范围 | 注释只写「DevKit 上见过，XIAO 未见」→ 具体型号「未明确」 |
| 6 | 各芯片核数 | 代码未固定；运行 `version` 命令打印 `cores` |
| 7 | 恢复出厂是否应同时擦 `phy_init` | 代码不擦；是否需要「彻底擦除 flash」作为文档建议 →「未明确」 |
| 8 | 是否对外提供「仅 app 分区」升级包 | 技术可行（`app-flash`/`0x20000` 单写），但 Web Installer 清单始终全量 4 区 →「未明确」产品策略 |
| 9 | 是否存在"OTA 运行 N 分钟无异常才确认"的健康检查 | 没有：`app_main` 立即确认，回滚只覆盖启动阶段（§8.4） |
| 10 | ESP32-C2 / ESP32-H2 支持 | 代码里出现过 `CONFIG_IDF_TARGET_ESP32C2` 分支（BOOT 键 GPIO9、`version` 命令列 C2），但**没有**对应构建变体、sdkconfig、manifest、firmware 目录 →「不支持/未明确」 |

---

## 11. 给说明书编写者的直接可引用要点（摘要）

1. 支持 7 种固件：ESP32、ESP32-S3、ESP32-C3、ESP32-C5、ESP32-C6（WiFi 上行）+ WT32-ETH01、Olimex ESP32-POE-ISO（LAN8720 以太网上行）。
2. 所有固件固定 4 MB flash、双 OTA（`ota_0`/`ota_1` 各 1536 KiB），app 必须小于 1536 KiB。
3. 烧录四件套偏移：bootloader（ESP32 `0x1000`、C5 `0x2000`、其余 `0x0`）、分区表 `0x8000`、`otadata` `0xF000`、app `0x20000`。
4. 出厂默认：开放热点 `ESP32_NAT_Router`、`http://192.168.4.1`、`http://esp32-nat-router.local`、Web 无密码。
5. C3/C5 最多 5 个客户端，其余 8 个；5 GHz 仅 C5 且仅用于上行 STA；C5 无 mDNS。
6. S3/C3/C5/C6 控制台走 USB Serial/JTAG（只接 UART 看不到应用日志）；ESP32 走 UART0 115200。
7. LED/OLED/天线/灯带默认全部关闭，需要配置 NVS 后才启用；OLED 仅在 C3（72×40）与 S3（128×64）可用。
8. 恢复出厂 = 长按 BOOT 5 s 或 `factory_reset` 命令，清空 NVS `esp32_nat` 命名空间并重启。
9. 版本 `2.5.0`，构建日期在 Web/控制台显示为 `YYYY-MM-DD`；启动日志的 `App version` 行由 ESP-IDF 打印（C5/C6 默认 WARN 级别会隐藏）。
10. 性能预期 5–15 Mbps；关掉 VPN/ACL/统计/抓包（C3/C5 还包括 Web 界面）可提升吞吐。
