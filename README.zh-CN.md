# ESP32 NAT 路由器

[English](README.md) | **简体中文**

本固件把 ESP32 变成一个 WiFi NAT 路由器：在 AP 接口的网络与 STA（WiFi）或 ETH（以太网）上行网络之间做路由和地址转换。它也可以用 WireGuard 作为上行，当作 VPN 路由器使用；自带一套中英双语、响应式的 Web 界面。

## 视频

项目介绍视频在 YouTube：

[![ESP32 NAT Router 视频](https://img.youtube.com/vi/LYB6vbwZsc0/hqdefault.jpg)](https://youtu.be/LYB6vbwZsc0)

[在 YouTube 上观看](https://youtu.be/LYB6vbwZsc0)

## 其他 WiFi 路由 / 中继项目

以下项目都基于这份代码衍生，只是把 ESP 当作极简网络设备的侧重点不同：

- **二层 WiFi 中继**：`esp32_wifi_repeater` 分支里的 **WiFi Repeater**，在 STA 与 AP 之间做二层桥接（不做 NAT、不做 DHCP，同一个广播域内直接转发帧，即同一个 IP 网段），仍在开发中，但性能已经不错，可以把一块几块钱的板子变成 WiFi 扩展器。
- **WiFi 接入点**：如果你有一块 **WT32-ETH01**，想要一个纯 ESP32 的 **以太网 AP**（更准确地说，是**以太网到 WiFi 的二层桥**），请看 [esp32_eth_wifi_bridge](https://github.com/martin-ger/esp32_eth_wifi_bridge)。
- **以太网路由器**：如果你需要方向相反的 NAT 路由器，即 **WiFi STA 作上行**（接互联网）、**以太网作下行**（LAN），请看 [esp32_ethernet_router](https://github.com/martin-ger/esp32_ethernet_router)，那里也在试验常见的 WIZnet W5500 SPI 以太网芯片。
- **PPPoE 路由器**：如果你想把 ESP32 当作开源的光猫/ISP 路由器，请看 [esp32_PPPoE_router](https://github.com/martin-ger/esp32_PPPoE_router)，它在以太网上行之外增加了 PPPoE，可以直接接在光猫上。
- **VPN 网关**：如果你需要的不只是 WireGuard 上行，请看 [esp32_vpn_gateway](https://github.com/martin-ger/esp32_vpn_gateway)。它增加了最多 8 个客户端的 **WireGuard 服务端**（密钥、配置和二维码都在设备上生成），手机和电脑可以拨**入**并访问 AP 网络；还提供 **LAN 网关**，让 VPN 里的机器访问上行网络中的主机。它运行在双核 ESP32 和 ESP32-S3（含 WT32-ETH01、ESP32-POE-ISO）上，适合低流量 IoT 网络的远程接入。
- **ESP8266 NAT 路由/中继**：所有这些项目的“祖师爷”，一个跑在 NONOS-SDK 上的 [ESP8266](https://github.com/martin-ger/esp_wifi_repeater) 功能怪兽。

## 使用场景

- 给现有 WiFi 网络做简单的信号扩展
- 增加一个不同 SSID/密码、仅对访客或 IoT 设备开放的 WiFi 网络
- 用 WireGuard 做 VPN 路由器
- 把企业级（WPA2-Enterprise）网络转换成普通（WPA-PSK）网络，供简单设备使用
- 带以太网上行的经典 WiFi 路由器
- 用 MCP 服务端让 AI 助手管理你的网络
- Home Assistant IoT 网络里的在线检测与网络监控
- WiFi 设备的调试与抓包

## 主要功能

- **NAT 路由**：完整的 WiFi NAT 路由器，IP 转发（15+ Mbps 吞吐）
- **WireGuard VPN**：可选的上行 VPN 隧道，自动 MSS 钳制与路径 MTU
- **DHCP 保留**：给指定 MAC 固定 IP
- **端口转发**：把外部端口映射到内部设备
- **防火墙**：用 ACL 限制或监控流量
- **抓包（PCAP）**：实时抓包推送到 Wireshark 等工具
- **WPA2-Enterprise**：连接企业网络（PEAP、TTLS、TLS），再转成 WPA2-PSK
- **5 GHz WiFi**：ESP32-C5 支持双频，可配置频段偏好（自动 / 仅 2.4 GHz / 仅 5 GHz）
- **以太网上行**：WT32-ETH01（LAN8720 PHY）或 Olimex ESP32-POE-ISO
- **中英双语 Web 界面**：浅色“仪表”主题、响应式布局，顶栏可切换 English ⇄ 简体中文，带密码保护，并与 SSH 控制台共享登录退避
- **串口控制台**：完整 CLI，适合高级配置
- **SSH 控制台**：通过 SSH 访问的 CLI（加密连接、可绑定接口，默认端口 22）
- **LED 状态指示**：普通 GPIO LED 或 WS2812/SK6812 灯带，用颜色显示状态
- **OLED 显示屏**：支持 72x40 I2C SSD1306（部分 ESP32-C3 mini 板自带）
- **MQTT Home Assistant**：发布遥测和每个客户端的统计，支持 HA 自动发现
- **MCP 桥（AI 就绪）**：BETA，通过 Model Context Protocol 让 AI 助手（Claude 等）控制路由器
- **mDNS**：通过 `esp32-nat-router.local` 访问，不用记 IP
- **OTA 升级**：直接在 Web 界面刷写新固件；构建日期统一显示为 ISO `YYYY-MM-DD`，任何语言下都一样

受 RAM 限制，同时连接的 WiFi 客户端最多 8 个（ESP32-C3 为 5 个，每客户端约 5KB）。Web 界面、抓包、WireGuard VPN、SSH 控制台、WPA Enterprise 和 MQTT Home Assistant 每个都要占几 KB 额外 RAM，全部同时开启很可能耗尽 ESP32 资源。未使用/关闭的功能已优化到几乎不占 RAM；不确定时看一下剩余堆大小。

## 首次启动

首次上电后，ESP32 NAT 路由器会开一个开放热点，SSID 为 `ESP32_NAT_Router`。可以通过 Web 界面或串口控制台配置。

1. 连接 **ESP32_NAT_Router** 热点
2. 浏览器打开 **http://esp32-nat-router.local**（或 http://192.168.4.1）
3. 在“快速开始”页面配置上行 WiFi 和 AP 参数
4. 点击 **保存并重启**

## Web 界面

界面是浅色“仪表”风格：卡片、小号等宽标签、单一强调色；宽度低于 560px 时自动变成单列。顶栏有语言切换（English ⇄ 简体中文），选择会记在浏览器里，对所有页面生效。

| 仪表盘（简体中文） | Dashboard（English） |
|---|---|
| ![仪表盘](UI_Index_zh.png) | ![Dashboard](UI_Index.png) |

| 配置 | Wi-Fi 扫描 |
|---|---|
| ![配置](UI_Config_zh.png) | ![Wi-Fi 扫描](UI_Scan_zh.png) |

几个细节：

- **所有页面都翻译**：标签、按钮、提示、占位符、状态文字、错误弹窗、OTA/重启界面都跟随所选语言。
- **可访问性**：表单控件都有可访问名称；错误弹窗是标准的 `role="dialog"`，有焦点管理和 Esc 关闭；可横向滚动的表格可以用键盘聚焦；焦点框清晰可见。
- **对手机友好**：宽表格能放进卡片（不会再裁掉操作按钮），长 SSID 和密钥会换行而不是溢出；小屏输入框使用 16px 字号，iOS 聚焦时不会放大页面。
- **易读**：次要文字满足 WCAG AA 对比度；连接 / 握手中 / 断开等状态不单靠颜色区分。

## 刷写预编译固件

### Web Installer（最简单）

直接在浏览器里刷写，不需要工具或命令行：

**[打开 Web Installer](https://martin-ger.github.io/esp32_nat_router/)**

需要支持 Web Serial API 的浏览器。选择固件变体（WiFi 或以太网），点击“Connect & Install”。

### esptool（命令行）

安装 [esptool](https://github.com/espressif/esptool)，用 `firmware_*` 目录里的预编译固件刷写。以 ESP32 为例：

```bash
esptool.py --chip esp32 \
--before default_reset --after hard_reset write_flash \
-z --flash_mode dio --flash_freq 40m --flash_size detect \
0x1000 firmware_esp32/bootloader.bin \
0x8000 firmware_esp32/partition-table.bin \
0xf000 firmware_esp32/ota_data_initial.bin \
0x20000 firmware_esp32/esp32_nat_router.bin
```

预编译固件覆盖：**ESP32**、**ESP32-C3**、**ESP32-C5**、**ESP32-C6**、**ESP32-S3**、**WT32-ETH01** 和 **Olimex ESP32-POE-ISO**（后两个是以太网上行变体）。

各芯片的具体命令见 [Installation](https://github.com/martin-ger/esp32_nat_router/wiki/Installation) wiki 页面。

## 文档

完整文档在 [Wiki](https://github.com/martin-ger/esp32_nat_router/wiki)：

| 页面 | 内容 |
|------|------|
| [Web Interface](https://github.com/martin-ger/esp32_nat_router/wiki/Web-Interface) | Web 界面各页面、语言切换、安全、备份/恢复 |
| [WiFi and Network](https://github.com/martin-ger/esp32_nat_router/wiki/WiFi-and-Network) | DHCP 保留、端口转发、WPA2-Enterprise、TTL、DNS |
| [Firewall](https://github.com/martin-ger/esp32_nat_router/wiki/Firewall) | ACL 包过滤规则与配置 |
| [Packet Capture](https://github.com/martin-ger/esp32_nat_router/wiki/Packet-Capture) | 抓包推送到 Wireshark |
| [WireGuard VPN](https://github.com/martin-ger/esp32_nat_router/wiki/WireGuard-VPN) | VPN 隧道配置与服务端设置 |
| [Remote Console](https://github.com/martin-ger/esp32_nat_router/wiki/Remote-Console) | 通过 SSH 访问的网络控制台 |
| [Security](https://github.com/martin-ger/esp32_nat_router/wiki/Security) | 加固指南：接口绑定、VPN、ACL、凭据处理 |
| [MQTT Home Assistant](https://github.com/martin-ger/esp32_nat_router/wiki/MQTT-Home-Assistant) | MQTT 遥测与 HA 自动发现 |
| [MCP Bridge](https://github.com/martin-ger/esp32_nat_router/wiki/MCP-Bridge) | 通过 Model Context Protocol 接入 AI 助手 |
| [CLI Reference](https://github.com/martin-ger/esp32_nat_router/wiki/CLI-Reference) | 串口/远程控制台命令全集 |
| [NVS Storage](https://github.com/martin-ger/esp32_nat_router/wiki/NVS-Storage) | 所有持久化配置键说明 |
| [Hardware](https://github.com/martin-ger/esp32_nat_router/wiki/Hardware) | LED 状态、OLED、天线切换、恢复出厂 |
| [WT32-ETH01](https://github.com/martin-ger/esp32_nat_router/wiki/WT32-ETH01) | 以太网上行变体（LAN8720 PHY） |
| [Installation](https://github.com/martin-ger/esp32_nat_router/wiki/Installation) | 刷写预编译固件 |
| [Building](https://github.com/martin-ger/esp32_nat_router/wiki/Building) | 用 ESP-IDF 或 PlatformIO 从源码构建 |

## 从源码构建

项目按 **ESP-IDF 5.5.4** 验证通过。不要使用 ESP-IDF 6.x：cJSON 组件（`json`）在 6.x 中已被移除，配置阶段会报 `Failed to resolve component 'json' required by component 'main'`。

```bash
# 经典的单目标构建（默认 ESP32，见 ./sdkconfig.defaults）
idf.py menuconfig    # 启用 LWIP IP forwarding、NAT 和 L2-to-L3 copy
idf.py build
idf.py flash monitor
```

仓库根目录的脚本用相同的目录结构构建其它变体：

```bash
./build_esp32s3.sh                  # ESP32-S3，使用 build_esp32s3/ + sdkconfig.esp32s3
./build_esp32s3.sh --flash          # 构建后烧录（自动选择串口）
./build_esp32s3.sh --monitor -p /dev/cu.usbmodem1101
./build_all_targets.sh              # 一次构建全部 7 个变体，产物复制到 firmware_*/
```

每个目标有自己的 `build_<target>/` 和 `sdkconfig.<target>`，对应关系写在 `build_all_targets.sh` 里。`./build_esp32s3.sh` 会自己激活 ESP-IDF 5.5.4（如果安装路径不同，用 `IDF_ACTIVATE=/path/to/activate_idf_v5.5.4.sh` 指定）。

PlatformIO、WT32-ETH01 等构建方式见 [Building](https://github.com/martin-ger/esp32_nat_router/wiki/Building)；ESP32-S3 的完整中文步骤见下一节。

## ESP32-S3 编译与烧录

本章给出 ESP32-S3 从源码编译、烧录到串口监视的完整命令。项目按 **ESP-IDF 5.5.4** 验证通过；不要使用 ESP-IDF 6.x，cJSON 组件（`json`）在 6.x 中已被移除，配置阶段会报 `Failed to resolve component 'json' required by component 'main'`。

### 1. 环境准备

```bash
# 每开一个新终端都要激活一次（路径按实际安装位置替换）
source ~/.espressif/tools/activate_idf_v5.5.4.sh
idf.py --version    # 应输出 ESP-IDF v5.5.4
```

首次编译时组件管理器会下载 `esp_wireguard`、`led_strip`、`mdns`，需要能访问 GitHub。网络受限时可先设置代理：

```bash
export https_proxy=http://127.0.0.1:7890 http_proxy=http://127.0.0.1:7890
```

组件下载完成后保存在 `managed_components/`（已被 git 忽略），之后重新编译不再需要联网。

### 2. 编译

```bash
cd esp32_nat_router

idf.py -B build_esp32s3 \
       -D SDKCONFIG=sdkconfig.esp32s3 \
       -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.defaults.esp32s3" \
       set-target esp32s3

idf.py -B build_esp32s3 \
       -D SDKCONFIG=sdkconfig.esp32s3 \
       build
```

说明：

- `-B build_esp32s3` 和 `-D SDKCONFIG=sdkconfig.esp32s3` 要在**每次** `idf.py` 调用时都带上，否则会退回默认的 `build/` 和 `sdkconfig`。
- `sdkconfig.defaults.esp32s3` 是 S3 专用覆盖项，默认把日志控制台放在原生 USB Serial/JTAG 上。
- 编译产物在 `build_esp32s3/`：`esp32_nat_router.bin`、`bootloader/bootloader.bin`、`partition_table/partition-table.bin`、`ota_data_initial.bin`。
- 编译结束会打印应用占用 ota_0 的比例；默认分区表下 ota_0 为 1536 KiB。
- 需要一次编译全部芯片目标时，用 `./build_all_targets.sh`。

也可以直接用仓库根目录的 S3 脚本（自动激活 ESP-IDF 5.5.4、检查目标芯片并汇总产物；除 `--help` 外，构建/烧录/清理/`--dry-run` 都会先自动激活，不需要提前 `source`）：

```bash
./build_esp32s3.sh                    # 构建（首次会自动配置 target）
./build_esp32s3.sh --clean            # 先 fullclean 再构建
./build_esp32s3.sh --flash            # 构建后烧录（自动选择串口）
./build_esp32s3.sh -p /dev/cu.usbmodem1101 --monitor
./build_esp32s3.sh --dry-run          # 只打印 idf.py 命令
```

脚本使用 `build_esp32s3/` 和 `sdkconfig.esp32s3`，与上面的手动命令一致；激活默认走 `~/.espressif/tools/activate_idf_v5.5.4.sh`，路径不同时可用 `IDF_ACTIVATE=/path/to/activate_idf_v5.5.4.sh` 指定。

### 3. 烧录

先确认端口。多数 S3 开发板有两个 USB 口：

| 接口 | 设备名（macOS） | 用途 |
|---|---|---|
| UART（CP2102 / CH340） | `/dev/cu.usbserial-*`、`/dev/cu.wchusbserial-*` | 可烧录；看不到应用日志（控制台在 USB-JTAG） |
| USB（原生 USB-Serial-JTAG） | `/dev/cu.usbmodem*` | 可烧录，也能看到完整应用日志 |

```bash
ls /dev/cu.usb*
```

用 `idf.py` 烧录并打开监视（推荐接原生 USB 口）：

```bash
idf.py -B build_esp32s3 -D SDKCONFIG=sdkconfig.esp32s3 \
       -p /dev/cu.usbmodem1101 -b 460800 flash monitor
```

只更新应用（日常改代码后最快，不动 bootloader 和分区表）：

```bash
idf.py -B build_esp32s3 -D SDKCONFIG=sdkconfig.esp32s3 \
       -p /dev/cu.usbmodem1101 app-flash monitor
```

用 esptool 烧录（等价，便于脚本化）：

```bash
python -m esptool --chip esp32s3 -p /dev/cu.usbmodem1101 -b 460800 \
  --before default_reset --after hard_reset write_flash \
  --flash_mode dio --flash_size detect --flash_freq 80m \
  0x0     build_esp32s3/bootloader/bootloader.bin \
  0x8000  build_esp32s3/partition_table/partition-table.bin \
  0xf000  build_esp32s3/ota_data_initial.bin \
  0x20000 build_esp32s3/esp32_nat_router.bin
```

也可以直接使用构建目录里的参数文件：

```bash
cd build_esp32s3
python -m esptool --chip esp32s3 -p /dev/cu.usbmodem1101 -b 460800 \
  --before default_reset --after hard_reset write_flash "@flash_args"
```

> ESP32-S3 的 bootloader 偏移是 `0x0`（ESP32 才是 `0x1000`），应用位于 `0x20000`，不要混用其他芯片的参数。

### 4. 串口日志与常见问题

- 默认 S3 配置把控制台放在 USB Serial/JTAG（`CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y`）。只接 UART 口时，串口上只能看到 ROM 和二级 bootloader 的日志，看不到应用日志，这属于正常现象，不是烧录失败。
- 若板子只有 UART 口、又需要应用日志，可把 `sdkconfig.defaults.esp32s3` 改为 UART 控制台，然后重新 `set-target`、`build`、烧录：

  ```
  CONFIG_ESP_CONSOLE_UART_DEFAULT=y
  CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=n
  ```

- 报 `Could not open ... the port is busy`：先退出占用串口的 `monitor`（`Ctrl+]`），或重新插拔 USB 后重试。
- 连接不上时按住 **BOOT**，点一下 **RST/EN**，松开 BOOT 进入下载模式再烧。
- 需要彻底清空 Flash：`idf.py -B build_esp32s3 -p /dev/cu.usbmodem1101 erase-flash`。
- 烧录完成后，连接开放热点 `ESP32_NAT_Router`，浏览器打开 `http://192.168.4.1` 或 `http://esp32-nat-router.local` 进行配置。

## 性能

路由器性能取决于多个因素，包括 WiFi 信号强度和频段拥塞程度。条件正常时大概能到 5–15 Mbps，单个视频流没问题，但它并不是几十块钱专业家用路由器的替代品。

内部速度取决于所用 ESP32 芯片的算力（单核/双核、主频）和可用作缓冲的 RAM。所有“热路径”（即直接转发数据包的路径）都做了优化；任何附加功能，尤其是 VPN、ACL、每客户端统计和抓包，都会带来延迟。要追求最高速度，请在配置里动态关闭所有用不到的功能。默认配置里这些功能都是关的，唯一常驻的主要功能是 Web 界面；在 RAM 较小的 C3、C5 上（DRAM 与 IRAM 合并），关掉 Web 界面还能再提升一些性能，因为多了缓冲空间。需要时可以通过远程控制台随时重新打开（会重启）。

## 许可证

WireGuard 子模块使用以下许可证（法律文本保留英文原文）：

```
Copyright (c) 2021 Kenta Ida (fuga@fugafuga.org)

The original license is below:
Copyright (c) 2021 Daniel Hope (www.floorsense.nz)
All rights reserved.

Redistribution and use in source and binary forms, with or without modification,
are permitted provided that the following conditions are met:
* Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.
* Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.
* Neither the name of "Floorsense Ltd", "Agile Workspace Ltd" nor the names of
  its contributors may be used to endorse or promote products derived from this
  software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE LIABLE FOR
ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

Author: Daniel Hope <daniel.hope@smartalock.com>
```
