#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Chapter 4 — 命令行与远程控制台"""
from docx_kit import TEXT_W_CM


def build(m):
    m.h1("4", "命令行与远程控制台")
    m.p("除 Web 界面外，固件还提供一套完整的命令行：串口控制台、SSH 远程控制台，"
        "以及供 AI 助手调用的 MCP 桥。三者使用同一张命令表，因此学会一套即可通用。"
        "命令行覆盖几乎所有配置项，也是 Web 界面被误关闭后的恢复通道。")

    # ------------------------------------------------------------------
    m.h2("4.1", "三种访问方式")
    m.table(
        "表 4-1　命令行的三种入口",
        ["入口", "连接方式", "默认状态", "适用场景"],
        [
            ["串口控制台", "UART0 115200 8N1（ESP32 / 以太网变体）或 "
                          "USB Serial/JTAG（S3/C3/C5/C6）", "始终可用，无鉴权",
             "首次配置、救砖、查看启动日志"],
            ["SSH 远程控制台", "SSH 密码登录，默认端口 22", "关闭，需手动开启",
             "日常远程维护、脚本化执行"],
            ["MCP 桥（BETA）", "电脑上的 `esp_nat_bridge.py` 通过 SSH 执行命令",
             "需自行部署", "让 AI 助手读取状态、调整配置"],
        ],
        widths=[3.2, 6.0, 3.2, 4.2], first_bold=True, size=9,
    )

    # ------------------------------------------------------------------
    m.h2("4.2", "串口控制台")
    m.p("串口是设备的“带外管理”：不依赖网络，也不需要密码。上电后即可看到提示符 "
        "`esp32>`，支持方向键历史、TAB 补全与多行编辑，历史保留 100 条"
        "（启用存储时持久化到 FAT 分区）。")
    m.code("""ESP32 NAT ROUTER
Type 'help' to get the list of commands.
Use UP/DOWN arrows to navigate through command history.
Press TAB to autocomplete commands.
esp32> show status""")
    m.bullets([
        "**没有退出命令**：离开串口监视请使用 `idf.py monitor` 的 `Ctrl+]`，"
        "或直接关闭终端程序；`Ctrl+C` 只会中断当前行编辑。",
        "**命令行有长度上限**：最多 32 个参数、256 个字符；超长会被截断。",
        "**串口输出包含明文密码**：`show config` 在串口下显示 WiFi 与 AP 密码，"
        "通过 SSH 执行时才替换为 `***`。",
        "**物理接触即最高权限**：串口没有登录环节，能接触设备的人可以修改任何配置，"
        "也可以通过 `factory_reset` 清空设备。",
    ])

    # ------------------------------------------------------------------
    m.h2("4.3", "SSH 远程控制台")
    m.p("远程控制台把同一条命令集通过 SSH 暴露到网络。它默认关闭，需要先在 Web 界面"
        "“远程控制台”卡片或控制台执行 `remote_console enable` 开启。")
    m.table(
        "表 4-2　SSH 远程控制台参数",
        ["项目", "默认值", "说明"],
        [
            ["端口", "22", "1–65535，修改后需重启或禁用再启用"],
            ["绑定接口", "仅 AP", "可勾选 AP / STA（以太网为 ETH）/ VPN；按连接本地地址过滤"],
            ["认证", "路由器密码", "用户名为任意值；**未设置路由器密码时拒绝一切登录**"],
            ["失败限制", "每连接 3 次", "握手与认证总时限 60 秒；与 Web 登录共享失败退避"],
            ["空闲超时", "300 秒", "0 表示不限制；`remote_console timeout` 可改"],
            ["并发会话", "1 个", "新连接会被拒绝；可 `remote_console kick` 踢掉当前会话"],
            ["主机密钥", "ECDSA P-256", "首次启动生成并保存；指纹可在状态中核对"],
        ],
        widths=[3.0, 3.0, 10.6], first_bold=True, size=9,
    )
    m.p("SSH 支持两种用法：交互式 shell（登录后进入 `esp32>` 提示符）与 **exec 模式**"
        "——一条命令一次连接，命令输出即 SSH 的输出，退出码 0 表示成功、1 表示失败、"
        "127 表示未知命令。后者非常适合写脚本：")
    m.code("""# 交互式
ssh admin@192.168.4.1

# 单条命令（exec 模式），适合脚本与监控
ssh admin@192.168.4.1 "show status"
ssh admin@192.168.4.1 "show acl"
ssh admin@192.168.4.1 "portmap add TCP 8080 192.168.4.100 80"
ssh admin@192.168.4.1 "restart\"""")
    m.callout("warn", "输出截断与日志可见性", [
        "SSH 每次会话只捕获 **10 240 字节**的标准输出，`show status`、`tasks` 等"
        "大输出会被截断，串口不受此限制。",
        "只有 printf 类输出会被回传；ESP_LOG 日志不保证出现在 SSH 输出中，"
        "需要在串口查看。",
    ])

    # ------------------------------------------------------------------
    m.h2("4.4", "命令总览")
    m.p("固件注册了 **50 条项目命令**，另有 ESP-IDF 内置的 `help`。"
        "实际可用数量随目标芯片与上行方式变化：以太网上行变体没有 "
        "`set_sta`/`set_sta_mac`/`scan`/`set_sta_band`，只有以太网变体有 "
        "`set_ap_channel`，OLED 命令只在 C3/S3 上注册。"
        "启用 mDNS 的构建还会额外注册一组 `mdns_*` 诊断命令（C5 无 mDNS）。")
    m.p("命令名区分大小写，参数大多不区分。下表按用途分组，语法中的 `< >` 表示必填、"
        "`[ ]` 表示可选。")

    m.h3("系统、状态与日志")
    m.table(
        "表 4-3　系统与状态命令",
        ["命令", "语法", "说明"],
        [
            ["help", "`help [<command>]`", "列出全部命令或某条命令的参数说明"],
            ["version", "`version`", "芯片型号、核数、flash 容量与 ESP-IDF 版本（不含固件版本）"],
            ["restart", "`restart`", "立即重启，不写 NVS"],
            ["factory_reset", "`factory_reset`", "清空全部配置并重启（等同长按 BOOT 5 秒）"],
            ["heap", "`heap`", "当前空闲堆与历史最小空闲堆"],
            ["tasks", "`tasks`", "任务列表与栈余量"],
            ["log_level", "`log_level [<级别>] [-t <tag>]`",
             "级别 none/error/warn/info/debug/verbose 或 0–5；不带 `-t` 时写 NVS"],
            ["set_tz", "`set_tz <POSIX TZ>` / `set_tz clear`", "设置时区，影响日志时间戳"],
            ["syslog", "`syslog status|enable <server> [port]|disable`", "UDP syslog 转发，默认端口 514"],
            ["ping", "`ping <host> [-c n] [-i ms] [-W ms] [-s bytes]`", "连通性测试，默认 5 个包"],
            ["bytes", "`bytes [reset]`", "查看或清零累计收发字节"],
            ["client_stats", "`client_stats [enable|disable]`", "每客户端流量统计，默认关闭"],
            ["deep_sleep", "`deep_sleep [-t ms] [--io n] [--io_level 0|1]`", "整机深睡，调试用，路由器会下线"],
            ["light_sleep", "`light_sleep [-t ms] [--io n ...]`", "轻睡，UART 输入可唤醒"],
        ],
        widths=[2.8, 6.4, 7.4], size=8.5, row_h_cm=0.3,
    )

    m.h3("show 查询")
    m.table(
        "表 4-4　show 子命令",
        ["子命令", "输出内容"],
        [
            ["`show status`", "运行时间、上行状态与地址、客户端数、收发字节、CPU 温度、"
                             "空闲堆、客户端明细表"],
            ["`show config`", "全部主要配置：STA/AP、静态 IP、主机名、Web、发射功率、国家码"],
            ["`show mappings`", "DHCP 地址池、保留地址、端口转发列表"],
            ["`show acl`", "四个方向的规则表与允许/拒绝/未命中统计"],
            ["`show vpn`", "隧道状态、地址、端点、MSS 钳制、Path MTU、kill switch"],
            ["`show routes`", "接口、地址、网关与默认路由快照"],
            ["`show ota`", "运行分区、固件版本、构建日期、下一个 OTA 分区与镜像状态"],
        ],
        widths=[3.6, 13.0], size=9,
    )

    m.h3("上行、AP 与射频")
    m.table(
        "表 4-5　上行与 AP 命令",
        ["命令", "语法", "说明"],
        [
            ["set_sta", "`set_sta <ssid> <passwd> [-u 用户] [-a 身份] [-e 0-3] [-p 0-3] [-c 0|1] [-t 0|1]`",
             "配置上行 WiFi 与企业级认证；重启生效"],
            ["set_sta_static", "`set_sta_static <ip> <mask> <gw>` / `set_sta_static dhcp`",
             "上行静态地址或回到 DHCP"],
            ["set_sta_mac", "`set_sta_mac <o1> … <o6>`", "上行 MAC（6 个十进制字节）"],
            ["set_sta_band", "`set_sta_band <auto|2.4|5>`", "仅 C5：上行频段偏好"],
            ["scan", "`scan`", "扫描附近 WiFi，输出 SSID、信道、信号与加密方式"],
            ["set_hostname", "`set_hostname <name>`", "≤32 字符，仅字母数字连字符；影响 mDNS"],
            ["set_watchdog", "`set_watchdog <seconds>`", "上行掉线超时自动重启，0 关闭"],
            ["set_ap", "`set_ap <ssid> <passwd>`", "设置热点；密码少于 8 位即为开放网络"],
            ["set_ap_ip", "`set_ap_ip <ip>`", "AP 地址；换 /24 会清空保留与端口映射"],
            ["set_ap_mac", "`set_ap_mac <o1> … <o6>`", "AP 的 MAC 地址"],
            ["set_ap_dns", "`set_ap_dns <dns>` / `set_ap_dns \"\"`", "下发给客户端的 DNS；空串表示跟随上游"],
            ["set_ap_hidden", "`set_ap_hidden <on|off>`", "隐藏 SSID"],
            ["set_ap_known_only", "`set_ap_known_only <on|off>`", "仅允许有固定地址的客户端接入"],
            ["set_ap_auth", "`set_ap_auth <wpa2|wpa3|wpa2wpa3>`", "AP 安全模式"],
            ["set_ap_channel", "`set_ap_channel <0|1-13>`", "仅以太网上行；0 为自动"],
            ["ap", "`ap [enable|disable]`", "立即启停 AP 接口"],
            ["set_ap_nat", "`set_ap_nat <on|off>`", "关闭后为纯路由模式"],
            ["set_tx_power", "`set_tx_power <dBm>`", "0 为最大；2–20 dBm 立即生效"],
            ["set_wifi_country", "`set_wifi_country <CC>`", "两位国家码，默认 01（world-safe）"],
            ["set_antenna", "`set_antenna [<gpio>] <0|1> [<enable_gpio>]` / `off`", "板载 / 外置天线切换"],
            ["set_rf_switch_XIAO", "`set_rf_switch_XIAO <0|1>`", "仅 C6：XIAO 板 RF 开关"],
        ],
        widths=[3.2, 7.4, 6.0], size=8.5, row_h_cm=0.3,
    )

    m.h3("服务与转发")
    m.table(
        "表 4-6　服务、转发与显示命令",
        ["命令", "语法", "说明"],
        [
            ["dhcp_reserve", "`dhcp_reserve add <mac> <ip> [-n 名称]` / `del <mac>` / `block <mac>`",
             "DHCP 固定地址与黑名单，立即生效"],
            ["portmap", "`portmap add <TCP|UDP> <外部端口> <内网IP|设备名> <内部端口> [STA|VPN]` / `del …`",
             "端口转发，最多 32 条"],
            ["acl", "`acl <方向> <协议> <源> [源端口] <目的> [目的端口] <动作>` / `del` / `clear`",
             "防火墙规则，每个方向 16 条"],
            ["set_vpn", "`set_vpn [私钥] [公钥] [endpoint] [隧道IP] [-k psk] [-m 掩码] [-d dns] [-p 端口] [-a 保活] [-M mtu] [-e 0|1] [-K 0|1] [-R 0|1]`",
             "WireGuard 参数，重启生效"],
            ["pcap", "`pcap mode <off|acl|promisc>` / `status` / `snaplen <64-1600>`", "抓包模式与快照长度"],
            ["web_ui", "`web_ui [enable|disable|port <端口>|bind <ap,sta,vpn|all>]`", "Web 界面开关、端口与绑定接口"],
            ["set_router_password", "`set_router_password <密码>` / `\"\"`", "Web 与 SSH 共用的管理密码"],
            ["remote_console", "`remote_console status|enable|disable|port <p>|bind <ap,sta,vpn>|timeout <s>|kick`",
             "SSH 远程控制台管理"],
            ["mqtt", "`mqtt status|enable|disable|broker <uri>|user <用户名> <密码>|interval <5-3600>|rediscover`",
             "MQTT Home Assistant 集成（编译期启用）"],
            ["set_ttl", "`set_ttl <0-255>`", "固定 TTL，0 关闭；常用于绕过热点检测"],
            ["set_led_gpio", "`set_led_gpio <gpio|none>`", "普通状态 LED，重启生效"],
            ["set_led_lowactive", "`set_led_lowactive <true|false>`", "LED 低电平有效，立即生效"],
            ["set_led_strip", "`set_led_strip <gpio|none>`", "WS2812/SK6812 灯带数据脚，重启生效"],
            ["set_oled", "`set_oled [enable|disable]`", "仅 C3/S3：OLED 开关，重启生效"],
            ["set_oled_gpio", "`set_oled_gpio <sda> <scl>`", "仅 C3/S3：OLED 的 I2C 引脚"],
        ],
        widths=[3.6, 7.6, 5.4], size=8.5, row_h_cm=0.3,
    )

    # ------------------------------------------------------------------
    m.h2("4.5", "常用配置示例")
    m.p("下面的片段覆盖最常见的几类操作，可直接复制到串口或 SSH 中执行。"
        "注意区分“立即生效”与“重启生效”：标有“重启生效”的命令在 `restart` 之后才会起作用。")
    m.code("""# 1) 配置上行 WiFi 与热点（重启生效）
set_sta OfficeWiFi my-secret-pass
set_ap ESP32_NAT_Router ap-secret-pass
restart

# 2) 查看设备整体状态与固件信息
show status
show ota

# 3) 给一台设备固定 IP，并把它加入已知客户端白名单
dhcp_reserve add AA:BB:CC:DD:EE:FF 192.168.4.50 -n printer
set_ap_known_only on

# 4) 把外网 8080 端口映射到内网 192.168.4.50:80
portmap add TCP 8080 192.168.4.50 80

# 5) 只放行公司网段访问设备自身，其余拒绝
acl to_esp TCP 10.0.0.0/8 any any allow
acl to_esp IP any any any deny

# 6) 打开抓包，在电脑上接收
pcap mode promisc
# 电脑侧：wireshark -k -i -  或  nc 192.168.4.1 19000""")
    m.p("参数习惯上有两个坑值得记牢：空字符串必须写成**两个双引号**（例如 `set_ap_dns \"\"` "
        "表示跟随上游）；SSID 与密码中的加号要写成 `%2B`，因为 `%XX` 会被解码成对应字节。")

    # ------------------------------------------------------------------
    m.h2("4.6", "输出稳定性与脚本化")
    m.p("命令行输出大多面向人阅读，格式可能随版本变化。若要用脚本解析，"
        "请只依赖 `show acl` 的结构：它以行首 `ACL: ` 分段（`to_esp` / `from_esp` / "
        "`to_ap` / `from_ap`），每段带一行 `Stats: allowed=N, denied=N, no_match=N`，"
        "这正是 MCP 桥依赖的格式；改动这段文本必须同步更新桥接脚本。")
    m.p("其余命令（`version`、`tasks`、`help`、`show routes` 等）的输出由 ESP-IDF 或 "
        "lwIP 生成，不建议在脚本中做严格匹配。")
    m.p("MCP 桥 `esp_nat_bridge.py` 是一条命令一次 SSH exec 的模型：它把结构化参数拼成"
        "命令行、执行并取回标准输出，因此要求设备已开启 SSH 远程控制台并设置管理密码。"
        "它适合让 AI 助手读取状态（`show status`、`show acl`）或做简单调整，"
        "不适合高频轮询——每次调用都会新建一次 SSH 连接。")

    # ------------------------------------------------------------------
    m.h2("4.7", "生效时机速查")
    m.table(
        "表 4-7　命令生效时机",
        ["类别", "命令", "生效方式"],
        [
            ["需要重启", "`set_sta`、`set_sta_static`、`set_sta_mac`、`set_sta_band`、"
                        "`set_ap`、`set_ap_ip`、`set_ap_mac`、`set_ap_dns`、`set_ap_hidden`、"
                        "`set_ap_auth`、`set_ap_channel`、`set_ap_nat`、`set_hostname`、"
                        "`set_led_gpio`、`set_led_strip`、`set_oled`、`set_oled_gpio`、"
                        "`set_vpn`、`web_ui enable/disable/port`、`remote_console port/bind`",
             "执行 `restart` 或断电重上电"],
            ["立即生效", "`ap enable|disable`、`set_ap_known_only`、`set_ttl`、`set_watchdog`、"
                        "`set_tx_power 2-20`、`set_wifi_country`、`set_antenna`、`portmap`、"
                        "`dhcp_reserve`、`acl`、`pcap`、`set_router_password`、`web_ui bind`、"
                        "`remote_console enable/disable/timeout/kick`、`syslog`、`set_tz`、"
                        "`log_level`、`client_stats`、`mqtt`",
             "命令成功后马上按新值运行"],
        ],
        widths=[2.6, 11.2, 2.8], first_bold=True, size=8.5,
    )
    m.note("提示：`factory_reset` 会清空包括 Web 密码在内的全部配置，之后 SSH 远程控制台"
           "会拒绝登录（没有密码可用），需要先通过串口或 Web 重新设置密码。")
