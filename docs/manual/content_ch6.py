#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Chapter 6 — 固件升级与变体"""
from docx_kit import TEXT_W_CM


def build(m):
    m.h1("6", "固件升级与变体")
    m.p("固件以“同一套源码、多个编译目标”的方式发布。升级方式有三种：浏览器里的 "
        "Web Installer、命令行的 esptool，以及 Web 界面的 OTA 上传。"
        "本章先说明版本与产物，再逐个介绍三种方法与注意事项。")

    # ------------------------------------------------------------------
    m.h2("6.1", "版本与发布产物")
    m.p("当前版本为 **v2.5.0**（`PROJECT_VER` 与各变体 manifest 中的 `version` 一致）。"
        "发布产物按变体存放在 `firmware_*` 目录中，每个目录包含四个烧录文件与一份构建信息：")
    m.table(
        "表 6-1　发布目录中的文件",
        ["文件", "用途"],
        [
            ["`bootloader.bin`", "二级引导程序，偏移因芯片而异"],
            ["`partition-table.bin`", "分区表（双 OTA 布局）"],
            ["`ota_data_initial.bin`", "OTA 启动选择信息，首次烧录时写入"],
            ["`esp32_nat_router.bin`", "应用固件本体，必须小于 1536 KiB"],
            ["`build_info.txt`", "目标芯片、构建时间、Git 短哈希等构建信息"],
        ],
        widths=[5.0, 11.6], first_bold=True, size=9,
    )
    m.table(
        "表 6-2　七个发布变体",
        ["变体", "芯片", "上行", "应用占用 ota_0"],
        [
            ["esp32", "ESP32", "WiFi STA", "87%"],
            ["esp32s3", "ESP32-S3", "WiFi STA", "87%"],
            ["esp32c3", "ESP32-C3", "WiFi STA", "92%"],
            ["esp32c5", "ESP32-C5", "WiFi STA", "93%"],
            ["esp32c6", "ESP32-C6", "WiFi STA", "94%"],
            ["wt32_eth01", "ESP32", "以太网", "81%"],
            ["esp32_poe_iso", "ESP32", "以太网（PoE）", "81%"],
        ],
        widths=[4.4, 3.6, 4.4, 4.2], first_bold=True, size=9,
    )
    m.p("所有变体都按 **4 MB flash** 与同一张分区表构建：两个 OTA 应用分区各 1536 KiB，"
        "`nvs` 24 KiB，`otadata` 8 KiB，`phy_init` 4 KiB，另有一个 320 KiB 的 FAT 分区"
        "用于保存命令行历史。C3/C5/C6 的应用已用到 92–94%，**距离上限很近**："
        "自行修改代码后请确认 `idf.py size` 的结果仍小于 1536 KiB。")

    # ------------------------------------------------------------------
    m.h2("6.2", "方法一：Web Installer（推荐首次烧录）")
    m.p("Web Installer 在浏览器里通过 Web Serial 直接烧写，不需要安装工具链。"
        "打开项目主页提供的安装页面，选择固件变体，连接 USB 后点击安装即可。")
    m.bullets([
        "需要支持 **Web Serial API** 的浏览器，推荐 Chrome、Edge 或 Opera。",
        "烧写前请关闭其它占用串口的程序（串口监视器、Arduino IDE 等）。",
        "下拉框中提供三个清单：WiFi 上行（ESP32 / S3 / C3 / C5 / C6）、"
        "WT32-ETH01、Olimex ESP32-POE-ISO。",
        "全新安装时页面会提示先擦除整片 flash，之后按四个文件的偏移写入。",
    ])
    m.note("网页安装器的清单文件在仓库根目录（`manifest_*.json`），"
           "每次发布新版本时需要同时修改 `PROJECT_VER` 与清单里的 `version`。")

    # ------------------------------------------------------------------
    m.h2("6.3", "方法二：esptool（命令行与批量烧录）")
    m.p("esptool 可以脚本化、可批量、也能在无浏览器的环境使用。关键是**偏移量要写对**："
        "不同芯片的 bootloader 位置不同，其余三个文件固定。")
    m.table(
        "表 6-3　烧录偏移",
        ["芯片", "bootloader", "分区表", "otadata", "应用", "Flash 模式 / 频率"],
        [
            ["ESP32（含以太网变体）", "`0x1000`", "`0x8000`", "`0xf000`", "`0x20000`", "dio / 40 MHz"],
            ["ESP32-S3", "`0x0`", "`0x8000`", "`0xf000`", "`0x20000`", "dio / 80 MHz"],
            ["ESP32-C3", "`0x0`", "`0x8000`", "`0xf000`", "`0x20000`", "dio / 80 MHz"],
            ["ESP32-C5", "`0x2000`", "`0x8000`", "`0xf000`", "`0x20000`", "dio / 80 MHz"],
            ["ESP32-C6", "`0x0`", "`0x8000`", "`0xf000`", "`0x20000`", "dio / 80 MHz"],
        ],
        widths=[4.0, 2.5, 2.2, 2.2, 2.2, 3.5], first_bold=True, size=8.5,
    )
    m.code("""# ESP32（WiFi 上行）
esptool.py --chip esp32 \\
  --before default_reset --after hard_reset write_flash \\
  -z --flash_mode dio --flash_freq 40m --flash_size detect \\
  0x1000  firmware_esp32/bootloader.bin \\
  0x8000  firmware_esp32/partition-table.bin \\
  0xf000  firmware_esp32/ota_data_initial.bin \\
  0x20000 firmware_esp32/esp32_nat_router.bin

# ESP32-S3（bootloader 在 0x0，flash 频率 80m）
python -m esptool --chip esp32s3 -p /dev/cu.usbmodem1101 -b 460800 \\
  --before default_reset --after hard_reset write_flash \\
  --flash_mode dio --flash_size detect --flash_freq 80m \\
  0x0     firmware_esp32s3/bootloader.bin \\
  0x8000  firmware_esp32s3/partition-table.bin \\
  0xf000  firmware_esp32s3/ota_data_initial.bin \\
  0x20000 firmware_esp32s3/esp32_nat_router.bin""")
    m.p("烧录 S3/C3/C5/C6 时注意：这些芯片通常有两个 USB 口。原生 USB（USB Serial/JTAG）"
        "既能烧录也能看应用日志；UART 桥（CP2102/CH340）能烧录但看不到应用日志，"
        "这属于正常现象，不是烧录失败。")
    m.callout("warn", "不要混用芯片参数", [
        "C5 的 bootloader 偏移是 `0x2000`，ESP32 是 `0x1000`，其余芯片是 `0x0`。"
        "用错偏移会导致设备无法启动，需要重新按正确参数烧录（不会永久损坏）。",
    ])

    # ------------------------------------------------------------------
    m.h2("6.4", "方法三：Web 界面 OTA 升级")
    m.p("设备运行中时，可以在 Web 界面“配置 → 设备管理 → 固件更新”上传 `.bin` 文件，"
        "无需拆机或接串口。页面会显示当前运行分区、芯片、版本与构建日期，"
        "上传时显示进度，成功后自动重启进入新固件。")
    m.steps([
        "从发布目录下载对应的 `esp32_nat_router.bin`（注意芯片与上行类型一致）。",
        "打开 `http://192.168.4.1/config`，滚动到“设备管理”，选择文件并上传。",
        "等待进度到 100%，页面显示“固件已更新”，设备约 3 秒后自动重启。",
        "重启后回到首页，检查页脚或 `show ota` 中的版本与构建日期。",
    ])
    m.p("固件在上传过程中会做多重校验：文件大小不得超过 1536 KiB、镜像头 magic 必须正确、"
        "芯片型号必须与当前设备一致、写入完成后还要通过镜像整体校验。"
        "任何一步失败都不会切换启动分区，重启后仍进入旧固件。")
    m.callout("warn", "已知限制：部分 WiFi 变体的 OTA 上传可能失败", [
        "v2.5.0 中，WiFi 上行变体（esp32 / esp32s3 / esp32c3 / esp32c5 / esp32c6）"
        "注册的 HTTP 处理程序数量超过了 HTTP 服务配置的槽位数，"
        "最后注册的 OTA 上传端点可能未生效，表现为上传时报“上传失败 / Upload failed”。",
        "以太网上行变体（WT32-ETH01 / POE-ISO）不受影响。"
        "遇到此问题时请改用 6.2 的 Web Installer 或 6.3 的 esptool 升级；"
        "两种方式都能完整更新固件。",
    ])

    # ------------------------------------------------------------------
    m.h2("6.5", "从源码构建")
    m.p("项目按 **ESP-IDF 5.5.4** 验证通过。不要使用 ESP-IDF 6.x：cJSON 组件在 6.x 中"
        "已被移除，配置阶段会报 `Failed to resolve component 'json'`。")
    m.code("""# 1) 激活 ESP-IDF 5.5.4（路径按实际安装位置替换）
source ~/.espressif/tools/activate_idf_v5.5.4.sh
idf.py --version

# 2) 单目标构建（默认 ESP32）
idf.py build
idf.py flash monitor

# 3) 指定变体（与发布脚本相同的目录布局）
idf.py -B build_esp32s3 -D SDKCONFIG=sdkconfig.esp32s3 \\
       -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.defaults.esp32s3" \\
       build

# 4) 一次构建全部七个变体，产物复制到 firmware_*/
./build_all_targets.sh

# 5) S3 便捷脚本（自动激活 ESP-IDF、选中目标并汇总产物）
./build_esp32s3.sh --flash --monitor""")
    m.p("每个目标都有自己的 `build_<target>/` 与 `sdkconfig.<target>`，"
        "映射关系写在 `build_all_targets.sh` 中；`sdkconfig*`（除 `sdkconfig.defaults*`）"
        "与 `build*/` 都不纳入版本管理，修改默认配置应改 `sdkconfig.defaults*`。")
    m.p("首次构建时组件管理器会下载 `esp_wireguard`、`led_strip`、`mdns`，需要能访问 "
        "GitHub；网络受限时先设置代理。下载完成后保存在 `managed_components/`，"
        "后续构建无需联网。")
    m.p("PlatformIO 也可用（`platformio.ini` 提供 esp32dev、C3、S3、C5、C6 与 WT32-ETH01 "
        "六个环境），但多目标发布仍以 `idf.py` 与 `build_all_targets.sh` 为准；"
        "PlatformIO 实际使用的 ESP-IDF 版本由平台包决定。")
    m.note("构建脚本会在应用占用 ota_0 超过 95% 时告警。C3/C5/C6 目前已在 92–94%，"
           "新增功能前请先看剩余空间，必要时用 `idf.py size-components` 定位大头。")

    # ------------------------------------------------------------------
    m.h2("6.6", "升级验证与回滚")
    m.p("升级完成后建议做一次最小验证：")
    m.bullets([
        "`show ota` 确认运行分区、固件版本与构建日期符合预期。",
        "首页确认上行已连接、客户端能获取地址并能访问外网。",
        "如修改过 WiFi 或 AP 参数，确认配置仍然生效（OTA 不会改动配置）。",
    ])
    m.p("设备使用双 OTA 分区。新固件启动时若被标记为“待验证”，只要运行到应用主函数"
        "就会被确认为有效；如果新镜像在启动阶段崩溃，bootloader 会回退到旧分区。"
        "**确认之后的运行时故障不会再自动回滚**，因此升级后请主动验证基本功能。"
        "需要主动降级时，重新上传旧版本固件即可（与升级流程相同）。")

    # ------------------------------------------------------------------
    m.h2("6.7", "升级常见问题")
    m.table(
        "表 6-4　升级问题排查",
        ["现象", "原因", "处理"],
        [
            ["串口只看到 ROM/bootloader 日志，没有应用日志",
             "S3/C3/C5/C6 的控制台在 USB Serial/JTAG 上",
             "改用原生 USB 口连接；或修改 sdkconfig 后重新编译"],
            ["`esptool` 报端口打开失败 / the port is busy",
             "串口被其它程序占用",
             "关闭串口监视器（`Ctrl+]`）、重插 USB 后重试"],
            ["连不上芯片，无法烧录",
             "未进入下载模式",
             "按住 BOOT，点按 RST/EN，松开 BOOT 后重试"],
            ["上传 OTA 后提示固件无效",
             "文件不是本芯片的固件，或文件损坏",
             "核对变体与芯片；重新下载后上传"],
            ["Web OTA 上传失败",
             "见 6.4 的已知限制，或未登录/文件过大",
             "改用 Web Installer 或 esptool"],
            ["升级后配置全丢",
             "烧录时勾选了整片擦除",
             "配置可在升级前用加密备份导出，升级后导入"],
            ["`Failed to resolve component 'json'`",
             "使用了 ESP-IDF 6.x",
             "切换到 ESP-IDF 5.5.4 并清理构建目录"],
        ],
        widths=[5.6, 5.0, 6.0], first_bold=False, size=9,
    )
