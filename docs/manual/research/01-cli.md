# 01 · 控制台 CLI 命令全集（调研笔记）

> 用途：为中文产品说明书提供「CLI 参考」章节的素材。
> 事实来源：`master` @ `a4ad86e`，只读静态阅读代码，未编译、未上机验证。
> 主要代码位置：
> - `components/cmd_router/cmd_router.c`（3 500+ 行，绝大多数命令）
> - `components/cmd_system/cmd_system.c`（系统类命令）
> - `main/esp32_nat_router.c`（串口控制台初始化、REPL、提示符）
> - `components/remote_console/remote_console.c` + `ssh_transport.c`（SSH 远程控制台）
> - `components/{acl,pcap_capture,syslog,oled_display,http_server,mqtt_ha}/`、`main/{portmap,dhcp_manager,netif_hooks}.c`
> - `include/{router_config,wifi_config,vpn_config,dhcp_reservations}.h`
> - `esp_nat_bridge.py`（MCP 桥，核对输出格式稳定性用）
>
> 标记约定：**（EWB）**＝仅 Ethernet 上行变体存在；**（WiFi）**＝仅 WiFi 上行变体存在；**（C5）**/**（C6）**/**（C3/S3）**＝仅该目标存在；「代码中未明确」＝代码里没有确定答案，说明书不要写死。

---

## 1. 控制台入口

### 1.1 串口控制台

| 项目 | 事实 | 依据 |
|---|---|---|
| 物理口 | UART0（默认变体）或 USB-Serial-JTAG（C3/C5/C6/S3 的 `sdkconfig.defaults.<target>` 设 `CONFIG_ESP_CONSOLE_UART_DEFAULT=n` + `CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y`） | `sdkconfig.defaults.esp32c3/c5/c6/s3`、`sdkconfig` |
| 波特率 | **115200 8N1**（`CONFIG_ESP_CONSOLE_UART_BAUDRATE=115200`，UART 变体）；USB-Serial-JTAG 变体无波特率概念 | `sdkconfig`/`sdkconfig.esp32s3`、`initialize_console()` |
| 登录 | **无登录、无密码**，上电即得 REPL（串口物理接触即完全控制权） | `app_main` 中 `initialize_console()` 后直接进 `while(true)` |
| 提示符 | `esp32> `（启用颜色时为青色转义序列；终端不支持转义序列时退化为纯 `esp32> `） | `main/esp32_nat_router.c:1727,1758` |
| 启动横幅 | `ESP32 NAT ROUTER` / `Type 'help' ...` / 方向键历史 / TAB 补全；未配置 SSID 时额外提示 `Unconfigured WiFi`；ETH 变体提示 `ESP32 Ethernet-to-WiFi NAT Router` | 同上 1729–1744 |
| 行编辑 | linenoise：多行编辑、TAB 补全、历史 **100** 条（`linenoiseHistorySetMaxLen(100)`）；`CONFIG_STORE_HISTORY` 时持久化到 `/data/history.txt` | `main/esp32_nat_router.c:306-318` |
| 单行上限 | 命令参数最多 **32** 个 token，整行最多 **256** 字符 | `esp_console_config_t{max_cmdline_args=32, max_cmdline_length=256}` |
| 退出方式 | **没有 `exit`/`quit` 命令**。要离开串口监视需 `idf.py monitor` 的 `Ctrl+]` 或直接关闭终端；`Ctrl+C` 在串口只是行编辑中断（linenoise），不退出 | 代码中无对应命令注册 |
| 大小写 | 命令名区分大小写（esp_console 按名精确匹配）；多数「参数值」用 `strcasecmp`/`strcmp` 混用，见各命令行 | `esp_console_run` |

### 1.2 远程控制台（SSH，唯一网络 CLI 入口）

| 项目 | 事实 | 依据 |
|---|---|---|
| 协议/端口 | **只有 SSH**（网络上不存在明文 telnet/TCP CLI）。默认端口 **22**，可 `remote_console port` 改（1–65535，需重启） | `remote_console.h`、`remote_console.c` |
| 默认状态 | **默认关闭**（NVS `rc_enabled` 缺省 false）。需 `remote_console enable`（立即启动）或 Web UI 打开 | `rc_config` 初值 |
| 绑定接口 | 默认 **仅 AP**（`RC_BIND_AP`）。`remote_console bind <ap,sta,vpn>`：以太网上行变体也统一用关键字 `sta`（该 bit 在 UI/`show` 输出中显示为 `ETH`，实际绑定的是上行 ETH 接口）。监听 `0.0.0.0:<port>`，accept 后按**本地地址**过滤：只接受目的地址等于 AP IP / 上行 IP / 已连接 VPN 隧道 IP 的连接，否则直接 close | `remote_console.c` accept 循环 |
| 会话数 | **同时 1 个**：`session_mutex` 非阻塞获取失败即 accept 后立即关闭；`listen(...,1)` | 同上 |
| 认证 | SSH 密码认证，**用户名为任意值**（代码只解析不使用）；密码即「路由器密码」（与 Web UI 同一个 `web_password`，SHA-256+salt）。**未设密码时拒绝一切登录**，返回 banner `Remote console login is disabled until a router password is set` | `authenticate()`、`is_web_password_set()` |
| 主机密钥 | ECDSA P-256，首次启动生成，持久化 NVS `rc_hostkey`；`remote_console status` 打印 `ecdsa-sha2-nistp256 SHA256:...` 指纹 | `ssh_transport.c`、`remote_console status` |
| 认证上限 | 每连接 **3 次**密码尝试；**20** 个认证请求（含 none/publickey 探测）；握手+认证总时限 **60 s**；超限发 `SSH_MSG_DISCONNECT` | `RC_MAX_AUTH_ATTEMPTS=3`、`RC_MAX_AUTH_REQUESTS=20`、`RC_LOGIN_GRACE_MS=60000` |
| 登录退避 | 与 Web UI **共享**同一退避器：1 次失败 1 s，之后每 3 次失败翻倍，上限 **30 s**；15 分钟无失败后重置。退避期内**不校验密码**（直接等）。第 3 次失败断开后至少再等 max(退避, **5 s**) 才允新连接 | `cmd_router.c:1263-1304`、`RC_AUTH_DELAY_MS=5000` |
| 空闲超时 | 默认 **300 s**（`REMOTE_CONSOLE_DEFAULT_TIMEOUT`），`remote_console timeout <sec>` 可改，**0=不限**；超时发 disconnect `idle timeout` | `remote_console.h/.c` |
| 两种用法 | ① 交互 shell：banner + `esp32> `，`exit`/`quit`/空行 Ctrl+D 退出（打印 `Goodbye.`），Ctrl+C 丢弃当前行；② **exec 模式**：一条命令一次连接，输出即该命令 stdout，退出码 0/成功、1/参数或执行失败、127/未知命令 | `serve_channels`/`run_command` |
| 输出捕获 | 只捕获 **printf/puts/putchar/fputs/fwrite**（链接 `--wrap`）到 **10 240 字节**临时缓冲，超过部分**截断**；`ESP_LOG*` 日志不保证出现在 SSH 输出（代码只包装了 stdio，未包装 vprintf/esp_log_write）。串口始终同时打印 | `remote_console.c:101-250,757` |
| 命令执行 | 直接在远程任务里 `esp_console_run()`，与串口共用同一张命令表；因此 `show config` 在 SSH 会话中把密码显示为 `***`（`remote_console_is_capturing()`），**串口下是明文** | `cmd_router.c:1697` |
| kick | `remote_console kick` 立即断开当前会话（disconnect 原因 `session terminated by administrator`） | `remote_console_kick()` |

### 1.3 其它网络入口（不属于 CLI，但说明书常混提）

| 入口 | 默认 | 说明 |
|---|---|---|
| Web UI | 启用，端口 80，绑定 AP+STA/ETH+VPN 全部接口 | `web_ui` 命令管理；`/api/ota` 是唯一固件上传入口 |
| PCAP 流 | TCP 19000，`0.0.0.0` 监听，单客户端 | Wireshark `-k -i -` 直连；无鉴权（受接口可达性约束） |
| syslog | 默认关，UDP 514 | `syslog` 命令管理 |

---

## 2. 命令总览

**命令名总数：50**（项目自定义 49 + ESP-IDF 内置 `help` 1）。同一源码树按变体条件注册，因此**不同固件的命令数不同**：

| 变体 | 命令数 | 差异 |
|---|---|---|
| esp32（WiFi 上行） | 45 | 无 OLED |
| esp32s3 / esp32c3 | 47 | +`set_oled`、`set_oled_gpio` |
| esp32c5 | 46 | +`set_sta_band`；无 OLED |
| esp32c6 | 46 | +`set_rf_switch_XIAO`；无 OLED |
| wt32_eth01 / esp32_poe_iso（以太网上行） | 43 | 无 `set_sta`/`set_sta_mac`/`scan`；+`set_ap_channel` |

按功能分组计数（并集，共 **50** = 49 项目命令 + `help`）：

| 组 | 数量 | 命令 |
|---|---|---|
| 1 系统与状态 | 15 | `help` `version` `restart` `factory_reset` `heap` `tasks` `log_level` `set_tz` `syslog` `ping` `deep_sleep` `light_sleep` `show` `bytes` `client_stats` |
| 2 上行 WiFi / 网络 | 7 | `set_sta` `set_sta_static` `set_sta_mac` `set_sta_band` `scan` `set_hostname` `set_watchdog` |
| 3 AP / 射频 | 14 | `set_ap` `set_ap_ip` `set_ap_mac` `set_ap_dns` `set_ap_hidden` `set_ap_known_only` `set_ap_auth` `set_ap_channel` `ap` `set_ap_nat` `set_tx_power` `set_wifi_country` `set_antenna` `set_rf_switch_XIAO` |
| 4 DHCP / 保留 | 1 | `dhcp_reserve` |
| 5 端口映射 | 1 | `portmap` |
| 6 防火墙 ACL | 1 | `acl` |
| 7 VPN | 1 | `set_vpn` |
| 8 抓包 | 1 | `pcap` |
| 9 Web / 密码 | 2 | `web_ui` `set_router_password` |
| 10 SSH 远程控制台 | 1 | `remote_console` |
| 11 MQTT / Home Assistant | **0** | 无 CLI 命令（仅 Web UI） |
| 12 LED / OLED | 5 | `set_led_gpio` `set_led_lowactive` `set_led_strip` `set_oled` `set_oled_gpio` |
| 13 TTL / DNS / MSS / MTU | 1 | `set_ttl`（DNS 用 `set_ap_dns`，已计入组 3；MSS/MTU 无 CLI） |
| 14 OTA / 固件 / 恢复 | **0** 专属 | 复用 `show ota`、`version`、`factory_reset`；无 CLI 升级命令 |

**出厂默认值（NVS 为空时 `app_main` 的 `param_set_default`，写说明书「默认配置」可用）**：

| 项目 | 出厂默认 | NVS 键 |
|---|---|---|
| 上行 STA SSID / 密码 | 空（未配置，串口提示 `Unconfigured WiFi`） | `ssid` / `passwd` |
| AP SSID / 密码 | **`ESP32_NAT_Router` / 空（开放网络）** | `ap_ssid` / `ap_passwd` |
| AP IP / AP DNS | `192.168.4.1` / 空（跟随上游） | `ap_ip` / `ap_dns` |
| Hostname | `esp32-nat-router` | `hostname` |
| AP 可见 / 认证 / known-only / NAT / 启用 | 可见 / `wpa2wpa3` / off / **on** / 启用 | `ap_hidden`/`ap_authmode`/`ap_known_only`/`ap_nat`/`ap_disabled` |
| AP 信道（EWB） | auto(0) | `ap_channel` |
| TX 功率 / 国家码 / STA band(C5) | 0（最大）/ `01` / auto | `tx_power`/`wifi_cc`/`sta_band` |
| 静态 IP | 未配置（走 DHCP） | `static_ip` |
| 看门狗 / TTL / client_stats | 0（关）/ 0（关）/ 关 | `wd_s`/`sta_ttl`/`cstats_en` |
| LED / LED 极性 / LED 灯带 | -1（禁用）/ 0（高有效）/ -1（禁用） | `led_gpio`/`led_low`/`ls_gpio` |
| OLED | C3/S3 按板级（S3 默认开，GPIO17/18）；其它目标无 | `oled_en` 等 |
| 天线开关 | 未配置（-1，不动引脚） | `ant_gpio`/`ant_en`/`ant_sel` |
| Web UI | **启用**、端口 **80**、bind 全部接口 | `web_disabled`(0)/`web_port`/`web_bind` |
| Web/SSH 密码 | 未设置（Web 免密登录；**SSH 拒绝登录**） | `web_password` |
| SSH 远程控制台 | **关闭**、端口 22、bind AP、超时 300 s | `rc_enabled`(0)/`rc_port`/`rc_bind`/`rc_timeout` |
| syslog / 日志级别 / 时区 | 关 / WARN(2) / UTC | `syslog_*`/`log_level`/`tz` |
| VPN | 关、端口 51820、MTU 1420、keepalive 0、killswitch **on**、route-all **on** | `vpn_*` |
| PCAP | off、snaplen 64 B（C3/C5）/96 B（其它） | 不持久化 |
| ACL / DHCP 保留 / 端口映射 / 字节计数 | 全部为空 / 0 | — |

---

## 3. 命令分组明细

### 3.1 系统与状态（15 个，含内置 `help`）

| 命令 | 完整语法 | 默认/范围 | 作用、输出与副作用 |
|---|---|---|---|
| `help` | `help [<command>] [-v <level>]` | — | 列出全部命令及帮助；给命令名时显示该命令参数表；`-v` 控制详细程度。输出含 `hint` 行 + argtable 术语表（**格式由 IDF 决定，固件不保证稳定**） |
| `version` | `version` | — | 打印 `IDF Version:`、`Chip info:`（model/cores/feature/Embedded-Flash 或 External-Flash:N MB/revision）。**注意：不含固件版本号**，固件版本在 `show ota` 输出里 |
| `restart` | `restart` | — | 立即 `esp_restart()`；不写 NVS。SSH 执行时连接被断开 |
| `factory_reset` | `factory_reset` | — | 擦除整个 NVS 命名空间 `esp32_nat`（含 WiFi/AP/密码/规则全部配置）→ `esp_wifi_restore()` → 重启。**长按 BOOT 键 5 s 等效**（`FACTORY_RESET_HOLD_MS=5000`） |
| `heap` | `heap` | — | `Current heap size: N (minimal: M)`（当前空闲 / 历史最小空闲） |
| `tasks` | `tasks` | 仅当 `CONFIG_FREERTOS_USE_STATS_FORMATTING_FUNCTIONS` 编译 | `vTaskList` 表格：`Task Name  Status  Prio  HWM  Task#`（该配置开启时还有 `Affinity` 列）；格式来自 FreeRTOS，不稳定 |
| `log_level` | `log_level [<level>] [-t <tag>]` | 默认 `WARN(2)`；级别 `none/error/warn/info/debug/verbose` 或 `0-5` | 不带 `-t`：设置**全局**级别并写 NVS `log_level`（重启保留）；带 `-t`：只设该 tag，**不保存**。不带参数时打印当前值+用法 |
| `set_tz` | `set_tz <POSIX TZ 字符串>` / `set_tz clear` | 默认 UTC；NVS `tz` | 立即 `setenv("TZ")+tzset()` 并保存；随后打印 `Timezone set to:` 与 `Current time: YYYY-MM-DD HH:MM:SS ZONE`；`clear` 恢复 UTC。例：`set_tz CET-1CEST,M3.5.0,M10.5.0/3` |
| `syslog` | `syslog status` / `syslog enable <server> [<port>]` / `syslog disable` | 默认关；端口默认 514；server ≤63 字符（`SYSLOG_MAX_SERVER_LEN=64`） | 立即生效并持久化（NVS `syslog_en`/`syslog_srv`/`syslog_port` 类键）；UDP 转发 ESP_LOG。`status` 打印 Enabled/Server/Port |
| `bytes` | `bytes` / `bytes reset` | reset 只清 RAM 计数 | `STA Interface Byte Counts:` + `  Sent:     N bytes` / `  Received: N bytes`（上行累计，原值非 human 单位）；`bytes reset` 打印 `Byte counts reset to zero`；**不写 NVS**，重启归零。非法参数打印 `Usage: bytes [reset]` |
| `client_stats` | `client_stats <enable\|disable>` | 默认关闭；NVS `cstats_en`，重启保留 | 开启后 `show status` 的 Client Details 增加 `TX / RX` 列（每客户端累计，最多 `CLIENT_STATS_MAX = AP_MAX_CONNECTIONS` 条）；立即生效；关闭后清空统计并把 `show status` 表头恢复为 3 列 |
| `ping` | `ping <host> [-c <n>] [-i <ms>] [-W <ms>] [-s <bytes>]` | count=5，interval=1000 ms，timeout=1000 ms，payload=64 B | `getaddrinfo` 解析（可用域名，需 DNS）；每包 `N bytes from IP icmp_seq=… ttl=… time=… ms`（超时 `… timeout`），结束打印 `--- ping statistics ---`、`X packets transmitted, Y received, Z% packet loss, time T ms`。总等待上限 `count*(interval+timeout)+2000 ms`，期间控制台阻塞 |
| `deep_sleep` | `deep_sleep [-t <ms>] [--io <n>] [--io_level <0\|1>]` | 无唤醒参数＝永久深睡 | **整机深睡、路由器下线**（说明书应标注为调试命令）。GPIO 唤醒仅 ESP32/S2 目标真正生效；`-t` 单位 ms |
| `light_sleep` | `light_sleep [-t <ms>] [--io <n> …] [--io_level <0\|1> …]` | `--io`/`--io_level` 最多 **8 对** | 轻睡；UART 有输入（阈值 3 字节）即唤醒；唤醒后日志打印原因（GPIO/UART/timer） |

#### 3.1.1 `show` 的子命令（参数必填，7 个）

| 子命令 | 主要输出（逐行） |
|---|---|
| `show status` | `Router Status:`；`Uptime: Dd HH:MM:SS (since <日期时间\|unknown>)`；`Uplink STA: connected (ch N, N dBm)` / ETH 变体 `Uplink ETH: connected`；`Uplink IP: x.x.x.x`；`AP interface: enabled\|disabled`；`Connected clients: N`；`Bytes sent/received: X KB / Y MB`（human 单位 B/KB/MB/GB）；`CPU temperature: N.N °C`（芯片支持时）；`Free heap: N bytes`；有客户端时追加 `Client Details:` 表 `MAC Address / IP Address / Device Name`（开 `client_stats` 时加 `TX / RX` 列，**最多 8 行**） |
| `show config` | `Router Configuration:`；STA 段（SSID、Password、Enterprise Username/Identity、EAP Method、TTLS Phase 2、CA Cert Bundle、Time Check；C5 有 `Band preference`）；Static IP/Subnet/Gateway（未配置显示 `<not configured>`）；`Hostname:`；AP 段（SSID、Password、IP Address、DNS Server `(upstream)`、Security `WPA2/WPA3\|WPA2\|WPA3`；EWB 有 `Channel: auto\|N`）；`Web Interface: enabled\|disabled (port N, bind: …)`；`TX Power: N.N dBm`；`Country Code: XX`。**密码在 SSH 会话显示 `***`，串口为明文** |
| `show mappings` | `DHCP Pool:` → 池范围；`DHCP Reservations (known clients only: on\|off):` → `MAC -> IP (name)`；`Port Mappings:` → 每行 `[STA\|ETH\|VPN] TCP <uplink_ip>:<ext> \| <IP或设备名>:<int>` |
| `show acl` | 依次打印 4 段：`ACL: to_esp` / `ACL: from_esp` / `ACL: to_ap` / `ACL: from_ap`，每段 `Stats: allowed=N, denied=N, no_match=N`，非空时表头 `Idx Proto Source Destination SPort DPort Action Hits`，动作为 `allow\|deny\|allow+M\|deny+M`；空列表打印 `No rules configured (all packets allowed)`。**这是被 MCP 桥正则解析的唯一输出**（见第 6 节） |
| `show vpn` | `Enabled:`、`Status: peer up\|handshake pending\|disconnected\|disabled`、`Tunnel IP`、`Netmask`、`Endpoint: host:port`、`Keepalive: N sec`、`MTU:`、`Private Key: <set>`、`Public Key:`、`Preshared Key: <set>`、`MSS Clamp: N`、`Path MTU: N`、`Kill Switch: on\|off`、`Route All: yes (all traffic)\|no (split tunnel)` |
| `show routes` | 在 tcpip 线程快照 netif 后打印：表头 `Iface  Address  Gateway  State`，行如 `ap1  192.168.4.1/24  -  up  * default`；无接口时 `No interfaces` |
| `show ota` | `Running partition: ota_0 (0x…, 1536K)`、`Firmware version: X.Y.Z`、`Built: <date> <time>`、`IDF version:`、`Next OTA partition:`、`Last invalid partition:`（若有）、`Image state: new\|pending verify\|valid\|invalid\|aborted` |

### 3.2 上行 WiFi / 网络（WiFi 变体，7 个）

| 命令 | 完整语法 | 默认/范围 | 作用、输出与副作用 |
|---|---|---|---|
| `set_sta` | `set_sta <ssid> <passwd> [-u <ent_username>] [-a <ent_identity>] [-e <0-3>] [-p <0-3>] [-c <0\|1>] [-t <0\|1>]` | 2 个位置参数**必填**（开放网络也要占位）；`-e` EAP 方法 0=Auto/1=PEAP/2=TTLS/3=TLS；`-p` phase2 0=MSCHAPv2/1=MSCHAP/2=PAP/3=CHAP | 写 NVS `ssid`/`passwd`/`ent_username`/`ent_identity`；`-e/-p/-c/-t` **仅在给出时**保存（对应 `eap_method`/`ttls_phase2`/`cert_bundle`/`no_time_chk`）。**重启后生效**。SSID/密码经 `preprocess_string()` 解码：`%XX`→字节、`+`→空格 |
| `set_sta_static` | `set_sta_static <ip> <subnet> <gw>` 或 `set_sta_static dhcp` | 三参数必填；`dhcp` 为特殊单参数 | 保存 `static_ip`/`subnet_mask`/`gateway_addr`；`dhcp` 删除三键回 DHCP。**重启生效**。不做 IP 合法性校验（代码中未明确非法串的启动行为） |
| `set_sta_mac` | `set_sta_mac <o1> <o2> <o3> <o4> <o5> <o6>` | 6 个**十进制** 0–255（不接受冒号/十六进制） | 以 6 字节 blob 存 NVS `mac`；**重启生效**。代码未校验范围，>255 会被截断成 uint8（MCP 桥会把 `AA:BB:…` 转成十进制再发） |
| `set_sta_band`（C5） | `set_sta_band <auto\|2.4\|5>`（也接受 `0/1/2`） | 默认 auto(0) | 仅 5 GHz 能力目标（`WIFI_HAS_5GHZ=1`，当前只有 C5）注册；写 NVS `sta_band`；**重启生效** |
| `scan` | `scan` | — | 主动扫描（含隐藏 SSID）。若 STA 未连接会先 `esp_wifi_disconnect()` 并暂停重连，扫描后恢复。输出 `Scanning for WiFi networks...` → `Found N networks:` → 表头 `SSID Ch [Band] RSSI Security`（C5 多 `Band` 列），安全类型文本 Open/WEP/WPA/WPA2/WPA-WPA2/WPA3/WPA2/WPA3/WPA2-Ent；失败 `Scan failed: …` |
| `set_hostname` | `set_hostname <name>`（`""` 清除） | ≤**32** 字符，仅 `[A-Za-z0-9-]` | 校验失败打印 `Hostname too long (max 32 characters).` / `Invalid character 'x'.…`；成功写 NVS `hostname`，更新内存并打印 `Restart to apply.`；空串表示用默认（`DEFAULT_HOSTNAME "esp32-nat-router"`，代码中另有一处文案称 default `espressif`） |
| `set_watchdog` | `set_watchdog <seconds>` | 0–65535，**0=关（默认）** | NVS `wd_s`；上行掉线累计达到 N 秒自动 `esp_restart()`（WiFi 变体仅在已配置 SSID 时启用判断）；立即生效（更新内存变量） |

### 3.3 AP / 射频（14 个）

| 命令 | 完整语法 | 默认/范围 | 作用、输出与副作用 |
|---|---|---|---|
| `set_ap` | `set_ap <ssid> <passwd>` | 2 参数必填；密码 <8 字符时提示 `AP will be open (no passwd needed).`；出厂默认 SSID `ESP32_NAT_Router`、空密码（开放） | 写 NVS `ap_ssid`/`ap_passwd`；**重启生效**；同样做 `%XX`/`+` 解码 |
| `set_ap_ip` | `set_ap_ip <ip>` | 默认 `192.168.4.1` | 写 NVS `ap_ip`。**若新 IP 与旧 IP 不在同一 /24：自动清空全部 DHCP 保留与端口映射**（日志 `… clearing reservations and port mappings`）。**重启生效** |
| `set_ap_mac` | `set_ap_mac <o1> … <o6>` | 6 个十进制 0–255 | NVS blob `ap_mac`；**重启生效**；无范围校验 |
| `set_ap_dns` | `set_ap_dns <dns>`（`""` = 跟随上游） | 默认空＝使用上游下发的 DNS | 写 NVS `ap_dns`，同时更新内存；打印 `AP DNS set to: X` / `DNS will be learned from upstream (default behavior).` + `Restart to apply.` |
| `set_ap_hidden` | `set_ap_hidden <true\|false\|on\|off\|yes\|no\|1\|0>` | 默认可见 | NVS `ap_hidden`；**重启生效** |
| `set_ap_known_only` | `set_ap_known_only <on\|off 等同上>` | 默认 off | NVS `ap_known_only`；开启后**只有带固定 IP 保留的客户端能连 AP**；对**新连接**生效，无需重启 |
| `set_ap_auth` | `set_ap_auth <wpa2\|wpa3\|wpa2wpa3>`（也接受 `wpa2/wpa3`） | 默认 `wpa2wpa3`(0) | NVS `ap_authmode`；**重启生效** |
| `set_ap_channel`（EWB） | `set_ap_channel <0\|1-13>` | 0=auto（默认），1–13 固定 | 仅以太网上行变体（WiFi 上行时 AP 信道跟随 STA）；NVS `ap_channel`；**重启生效** |
| `ap` | `ap` / `ap enable` / `ap disable` | 默认启用 | **立即**启停 AP 接口（无需重启）并持久化 `ap_disabled`；无参数打印运行态 + NVS 值 |
| `set_ap_nat` | `set_ap_nat <on\|off>`（也接受 `1/0`） | 默认 **on** | NVS `ap_nat`；off = 路由模式（不做 NAT，上游需有回程路由）；**重启生效** |
| `set_tx_power` | `set_tx_power <dBm>` | 0=最大/默认；合法 2–20 **dBm**（内部 0.25 dBm 步进，实际档位 2/5/7/8/11/13/14/15/16/18/20） | 保存 NVS `tx_power`；非 0 值**立即调用** `esp_wifi_set_max_tx_power`，0 需重启；打印实测 `TX power set to N.N dBm (applied immediately, saved for reboot).` |
| `set_wifi_country` | `set_wifi_country <CC>` | 必须**恰好 2 字符**，自动转大写；默认 `01`（world-safe） | 保存 NVS `wifi_cc` 并立即 `esp_wifi_set_country_code`；失败时提示已保存但未能即时应用 |
| `set_antenna` | `set_antenna`（查状态）/ `set_antenna off` / `set_antenna <0\|1>`（复用已配 GPIO）/ `set_antenna <gpio> <0\|1> [<enable_gpio>\|none]` | 0=板载天线，1=外置；GPIO 范围 `-1..GPIO_NUM_MAX-1` | 立即驱动引脚并持久化 NVS `ant_gpio`/`ant_en`/`ant_sel`；`off` 释放引脚；使用提示 `ANTENNA_BOARD_HINT`（C5: GPIO26；C6: GPIO14+使能 GPIO3） |
| `set_rf_switch_XIAO`（C6） | `set_rf_switch_XIAO <0\|1>` | 0=内置陶瓷（默认），1=外置 | 固定操作 GPIO14（选择）+ GPIO3（使能），并同步写旧键 `rf_switch`；立即生效并持久化 |

### 3.4 DHCP / 保留地址（1 个）

| 命令 | 完整语法 | 默认/范围 | 作用、输出与副作用 |
|---|---|---|---|
| `dhcp_reserve` | `dhcp_reserve add <mac> <ip> [-n <name>]`<br>`dhcp_reserve del <mac> [-n <name>]`<br>`dhcp_reserve block <mac> [-n <name>]` | MAC 支持 `AA:BB:CC:DD:EE:FF` 或 `AA-BB-…`（小写十六进制由 `%02x` 解析，大写亦可）；IP 必须与 AP 同 **/24**；`block` 等于保留 `0.0.0.0`；name ≤31 字符（结构缓冲 32）；槽位 **AP_MAX_CONNECTIONS+2 = 7（C3/C5）/ 10（其它）** | 立即写 NVS 并生效（无需重启）。输出：`DHCP reservation added` / `DHCP reservation deleted` / `Client blocked` / `No more slots available for DHCP reservations` / `Failed to delete DHCP reservation` / IP 越网段时 `IP x must be in same network as AP (x.x.x.1/24)`。`block` 也是「拒绝该客户端」的实现方式 |

> ⚠ 代码事实：`add` 时 `<ip>` 在 argtable 里声明为**可选**（`arg_str0`），但 `add` 分支**未检查 `count`** 就直接 `sval[0]` 传给 `esp_ip4addr_aton()`；若省略 `<ip>` 可能触发空指针。说明书写「add 必须带 IP」，不要示例省略。

### 3.5 端口映射 / NAPT（1 个）

| 命令 | 完整语法 | 默认/范围 | 作用、输出与副作用 |
|---|---|---|---|
| `portmap` | `portmap add <TCP\|UDP> <ext_port> <int_ip\|device_name> <int_port> [STA\|VPN]`（EWB：`[ETH\|VPN]`，默认 ETH）<br>`portmap del <TCP\|UDP> <ext_port> <int_ip> <int_port>` | 最多 **32** 条（lwIP `IP_PORTMAP_MAX=32`）；同一协议下外部端口不可重复；internal IP 必须在 AP 的 /24 内；`int_ip` 可写 DHCP 保留里的设备名（自动解析为 /32）；接口取值 `STA`/`VPN`（EWB `ETH`/`VPN`），默认上行接口 | 立即写入 lwIP NAPT 并持久化 NVS `portmap_tab`（整表 blob）；无需重启。**成功时没有 printf 输出**（只有串口日志 `New portmap table stored.`），失败才打印：`External port N/TCP is already mapped`、`Internal IP x must be in same network as AP (.../24)`、`Invalid IP address or device name: x`、`Must be 'add' or 'del'`、`Must be 'TCP' or 'UDP'`、`Interface must be 'STA' or 'VPN'`。端口未做 1–65535 校验（arg_int→uint16 截断）；表满时 `add_portmap` 返回 `ESP_ERR_NO_MEM`，串口最后会打印 `Command returned non-zero error code: 0x%x` |

> ⚠ 代码事实：`del` 只用到首 3 个参数，但 argtable 把 `<int_ip>`、`<int_port>` 都声明为**必填**；所以实际必须写成 `portmap del TCP 8080 0.0.0.0 0` 才能通过解析。

### 3.6 防火墙 ACL（1 个）

| 命令 | 完整语法 | 默认/范围 | 作用、输出与副作用 |
|---|---|---|---|
| `acl` | `acl <list> <proto> <src> [<s_port>] <dst> [<d_port>] <action>`<br>`acl <list> del <index>`<br>`acl <list> clear`<br>`acl <list> clear_stats` | `list`：`to_esp`/`from_esp`/`to_ap`/`from_ap`（大小写不敏感）；`proto`：`IP`/`ICMP`/`TCP`/`UDP`；地址：`IP/掩码`、CIDR、`any`、或 DHCP 设备名；端口：数字或 `*`（仅 TCP/UDP，可省略）；`action`：`allow`/`deny`/`allow_monitor`/`deny_monitor`。每表 **16** 条、共 **4** 表 | 空列表＝默认放行（`no_match` 计数）。增删/清空**立即保存 NVS 并生效**（无需重启）。输出：`Rule added to <list>`、`Deleted rule N from <list>`、`No rule at index N`、`ACL list <list> cleared.`、`ACL statistics for <list> cleared.`、表满 `Failed to add rule (list may be full)`、`Invalid ACL list: x`、`Invalid rule index: N (0-15)`。`*_monitor` 的动作会额外把命中包送 PCAP（配合 `pcap mode acl`）。无参数调用打印用法（返回 0） |

### 3.7 VPN / WireGuard（1 个）

| 命令 | 完整语法 | 默认/范围 | 作用、输出与副作用 |
|---|---|---|---|
| `set_vpn` | `set_vpn [<private_key>] [<public_key>] [<endpoint>] [<address>]<br>  [-k\|--psk <preshared_key>] [-m\|--mask <netmask>] [-d\|--dns <dns_ip>]<br>  [-p\|--port <port>] [-a\|--keepalive <sec>] [-M\|--mtu <1280-1420>]<br>  [-e\|--enable <0\|1>] [-K\|--killswitch <0\|1>] [-R\|--route-all <0\|1>]` | 4 个位置参数**全部可选**（`arg_str0`），顺序固定：私钥 → 对端公钥 → endpoint → 隧道 IP；MTU 仅接受 **1280–1420**（默认 1420）；`-p` 默认 **51820**；`-a` 默认 **0**；`-K` 默认 **1（on）**；`-R` 默认 **1（全流量走 VPN）**，0=split tunnel | 只写 NVS（`vpn_privkey`/`vpn_pubkey`/`vpn_endpoint`/`vpn_ip`/`vpn_psk`/`vpn_mask`/`vpn_dns`/`vpn_port`/`vpn_ka`/`vpn_mtu`/`vpn_enabled`/`vpn_ks`/`vpn_rall`），**先校验 MTU 再整体写入**（避免半套配置），最后 `VPN settings saved. Restart to apply.`。非法 MTU：`MTU must be 1280-1420`。**`.conf` 文件导入只在 Web UI**（`vpn_import_conf`）。隧道 MTU 会派生 `MSS Clamp = MTU-40`、`Path MTU = MTU` |

### 3.8 抓包 PCAP（1 个）

| 命令 | 完整语法 | 默认/范围 | 作用、输出与副作用 |
|---|---|---|---|
| `pcap` | `pcap mode [off\|acl\|promisc]`<br>`pcap status`<br>`pcap snaplen [64-1600]`<br>`pcap start` / `pcap stop`（旧版兼容） | 模式默认 **off**；snaplen 默认 **64 B（C3/C5）/ 96 B（其它）**，范围 64–1600；环形缓冲 **16 KB（C3/C5）/ 32 KB（其它）**；TCP 端口 **19000**，同时仅 1 个抓包客户端 | `mode`：off=停；acl=只抓带 `+M` 的 ACL 命中包（任意接口）；promisc=抓所有 AP 客户端流量（不含 STA）。设置后打印 `Connect Wireshark to TCP port 19000`。`status` 打印 `Mode:/Client:/Snaplen:/Buffer: used / total (%.1f%)/Captured:/Dropped:` + `Connection: nc <esp32_ip> 19000 \| wireshark -k -i -`。`snaplen` 超范围打印 `Error: snaplen must be between 64 and 1600`。模式不持久化（重启回 off） |

### 3.9 Web / 密码（2 个）

| 命令 | 完整语法 | 默认/范围 | 作用、输出与副作用 |
|---|---|---|---|
| `web_ui` | `web_ui`（查状态）<br>`web_ui enable` / `web_ui disable`<br>`web_ui port <1-65535>`<br>`web_ui bind <ap[,sta\|eth][,vpn]\|all>` | 默认启用、端口 **80**、bind 三接口全开 | `enable/disable/port` 写 NVS（`web_disabled`/`web_port`）并**需重启**；`bind` 写 NVS `web_bind` 并**立即生效**（打印 `takes effect immediately`）。状态行：`Web interface: enabled (port 80, bind: AP STA VPN )`。非法值：`Invalid port: x (must be 1-65535)`、`Unknown interface 'x' (valid: ap, sta, vpn, all)`、bind 全空时回退 AP 并提示 |
| `set_router_password` | `set_router_password <password>` / `set_router_password ""` | 长度未校验；空串＝关闭密码保护 | 存 `web_password`＝`salt_hex:hash_hex`（16 B 盐 + SHA-256，共 97 字符），**同一密码同时用于 Web UI 和 SSH 远程控制台**；输出 `Password updated successfully.` / `Password protection disabled.`。注意 SSH 端只接受 **≤64 字符**的密码（`RC_MAX_PW_LEN`），超长密码只能在 Web/串口用 |

> ⚠ 代码事实：`web_ui bind` 会把值写入 NVS `web_bind`，但仓库内**没有找到启动时读取该键的代码**（`http_server.c` 中 `s_web_bind` 只有静态初值 `AP|STA|VPN`，`web_ui_get_bind()` 直接返回内存值）。按代码推断重启后会回到「全部接口」。说明书不要承诺该设置持久化，或标注「代码中未实现回读」。

### 3.10 SSH / 远程控制台（1 个）

| 命令 | 完整语法 | 默认/范围 | 作用、输出与副作用 |
|---|---|---|---|
| `remote_console` | `remote_console status`<br>`remote_console enable` / `disable`<br>`remote_console port <1-65535>`<br>`remote_console bind <ap,sta,vpn>`（EWB 语义同，bit 名 STA）<br>`remote_console timeout <sec>`<br>`remote_console kick` | 默认**关闭**；端口 **22**；bind **AP**；空闲超时 **300 s**（0=不限）；NVS `rc_enabled`/`rc_port`/`rc_bind`/`rc_timeout` | `enable/disable` 立即启停并持久化；`port`/`bind` 需重启或 disable→enable 才生效；`timeout` 立即生效并持久化；`kick` 断开当前会话。`status` 输出：`Enabled/Port/Interface/Idle timeout/State(disabled\|listening\|auth wait\|active)/Client IP/Session time/Idle/Connections: N total/Auth failures: N/Protocol: SSH (password = router password)/Host key: ecdsa-sha2-nistp256 SHA256:…`，未设密码时额外 `NOTE: No router password set - SSH logins are refused.` |

### 3.11 MQTT / Home Assistant

**没有任何 CLI 命令**。代码中 `components/mqtt_ha/` 只通过 Web UI（`mqtt_*` NVS 键）和编译开关 `CONFIG_MQTT_HOMEASSISTANT` 配置；控制台命令表里 grep 不到 mqtt 命令。说明书写「MQTT/HA 只能通过 Web UI 配置」。

### 3.12 LED / OLED / 显示（5 个，按目标裁剪）

| 命令 | 完整语法 | 默认/范围 | 作用、输出与副作用 |
|---|---|---|---|
| `set_led_gpio` | `set_led_gpio <gpio\|none\|-1>` | 0–48；`none`/`-1`=禁用 | 保存 NVS `led_gpio`（int，-1 禁用）；打印 `Restart the device for changes to take effect.` |
| `set_led_lowactive` | `set_led_lowactive <true\|false>`（也接受 yes/no/on/off/1/0） | 默认 false（高电平点亮） | 保存 NVS `led_low` 并更新全局变量；**立即生效**（`Change takes effect immediately.`） |
| `set_led_strip` | `set_led_strip <gpio\|none\|-1>` | 0–48 | WS2812/SK6812 数据脚；保存 NVS `ls_gpio`；**需重启** |
| `set_oled`（C3/S3） | `set_oled` / `set_oled <enable\|disable>` | 默认按板级（S3 默认开启，GPIO17/18） | 保存开关，**重启生效**（`will be enabled/disabled after reboot`）；无参数打印状态与 I2C GPIO |
| `set_oled_gpio`（C3/S3） | `set_oled_gpio <sda> <scl>` | 0–48，且 SDA≠SCL | 保存 I2C 引脚；**重启生效**；错误：`Invalid SDA GPIO. Use 0-48.`、`SDA and SCL must be different GPIOs.` |

### 3.13 TTL / DNS / MSS / MTU

| 命令 | 完整语法 | 默认/范围 | 作用、输出与副作用 |
|---|---|---|---|
| `set_ttl` | `set_ttl <value>` | **0–255**，0=禁用（默认）；`1` 只改上行（下行需 ≥2） | 保存 NVS `sta_ttl` 并立即生效（netif hook 改写 IPv4 TTL 并增量更新校验和）；输出 `TTL override set to N for upstream and downstream packets.` / `TTL override disabled (no change to packets).`。典型用途：绕过运营商热点检测 |
| `set_ap_dns` | 见 3.3 | 默认空＝上游 DNS | 客户端 DHCP 下发的 DNS 覆盖值 |
| MSS Clamp / Path MTU | **无 CLI 命令** | `ap_mss_clamp`、`ap_pmtu` 默认为 0（关） | 仅 `show vpn` 可只读查看 `MSS Clamp:`、`Path MTU:`；实际值由 VPN MTU 派生（`MSS=MTU-40`）或 Web UI 设置。代码中没有对应 console 注册 |

### 3.14 OTA / 固件信息 / 恢复（跨组）

| 能力 | 入口 | 说明 |
|---|---|---|
| 固件版本/构建时间 | `show ota` | `Firmware version`、`Built`、`IDF version`、分区与 OTA image 状态 |
| 芯片/IDF 版本 | `version` | 不含应用版本号 |
| 升级固件 | **仅 Web UI**（`/api/ota` 上传） | **没有 CLI OTA 命令** |
| 恢复出厂 | `factory_reset`（串口/SSH）或长按 BOOT 5 s | 擦除 `esp32_nat` 命名空间并重启 |
| 配置导出/导入 | 仅 Web UI `/api/*` | 无 CLI 命令；导出时敏感键（`passwd`、`ap_passwd`、`vpn_privkey`、`vpn_psk`、`web_password`、`mqtt_pass`、`rc_hostkey`）被排除 |

---

## 4. 命令中体现的限制汇总（写说明书「限制」小节可直接用）

| 项目 | 数值 | 来源 |
|---|---|---|
| AP 最大客户端数 | **5**（C3/C5）/ **8**（其它） | `AP_MAX_CONNECTIONS` |
| `show status` 客户端明细行数 | 最多 8（硬编码 `connected_client_t clients[8]`） | `cmd_router.c:1631` |
| DHCP 保留槽位 | `AP_MAX_CONNECTIONS+2` = **7** / **10** | `MAX_DHCP_RESERVATIONS` |
| DHCP 保留设备名 | ≤ **31** 字符（缓冲 32） | `DHCP_RESERVATION_NAME_LEN=32` |
| 端口映射条数 | **32**（lwIP 上限，`IP_PORTMAP_MAX`） | lwIP `lwip_napt.h` 默认值 |
| ACL 列表/规则 | **4** 个列表 × **16** 条/表 | `MAX_ACL_LISTS` / `MAX_ACL_ENTRIES` |
| PCAP snaplen | **64–1600** 字节；默认 64（C3/C5）/96 | `PCAP_SNAPLEN_MAX` 等 |
| PCAP 环形缓冲 | 16 KB（C3/C5）/ 32 KB；TCP 19000 单客户端 | `pcap_capture.c` |
| SSH 行长度 / 密码长度 | 行 ≤ **256** 字符；密码 ≤ **64** 字符 | `RC_MAX_LINE_LEN` / `RC_MAX_PW_LEN` |
| SSH 失败策略 | 3 次/连接；20 个认证请求；60 s 握手窗口；退避 1 s→30 s；失败后最小再延迟 5 s | `remote_console.c` |
| SSH 输出截断 | **10 240 字节**（超出丢弃） | `RC_CAPTURE_BUF_SIZE` |
| 串口命令行 | ≤ 32 token、≤ 256 字符；历史 100 条 | `initialize_console()` |
| 主机名 | ≤ 32 字符，仅字母/数字/`-` | `set_hostname` |
| Web/SSH 端口 | 1–65535 | `web_ui port` / `remote_console port` |
| syslog server | ≤ 63 字符；默认端口 514 | `SYSLOG_MAX_SERVER_LEN=64` |
| TX 功率 | 0（最大）或 2–20 dBm | `set_tx_power` |
| AP 信道 | 0=auto 或 1–13（仅 EWB） | `set_ap_channel` |
| 国家码 | 恰好 2 字符 | `set_wifi_country` |
| TTL | 0–255 | `set_ttl` |
| 看门狗 | 0–65535 s | `set_watchdog` |
| VPN MTU | 1280–1420 | `VPN_MTU_MIN/MAX` |
| GPIO 类参数 | 0–48（CLI 自校验）；天线用 `GPIO_NUM_MAX` | 各命令 |
| 深睡 GPIO 唤醒 | 仅 ESP32/S2 目标实现 | `cmd_system.c` |

---

## 5. 「重启才生效」清单一览（写说明书的高频坑）

**需重启**：`set_sta`、`set_sta_static`、`set_sta_mac`、`set_sta_band`、`set_ap`、`set_ap_ip`、`set_ap_mac`、`set_ap_dns`、`set_ap_hidden`、`set_ap_auth`、`set_ap_channel`、`set_ap_nat`、`set_hostname`、`set_led_gpio`、`set_led_strip`、`set_oled`、`set_oled_gpio`、`web_ui enable/disable/port`、`remote_console port/bind`、`set_tx_power 0`、`set_vpn`。

**立即生效（无需重启）**：`restart`/`factory_reset`（本身重启）、`ap enable|disable`、`set_ap_known_only`、`set_ap_dns` 的内存值、`set_led_lowactive`、`set_ttl`、`set_watchdog`、`set_tx_power 2-20`、`set_wifi_country`、`set_antenna`、`portmap`、`dhcp_reserve`、`acl`、`pcap`、`bytes reset`、`set_router_password`、`web_ui bind`、`remote_console enable/disable/timeout/kick`、`syslog`、`set_tz`、`log_level`、`client_stats`。

---

## 6. 输出格式与 `esp_nat_bridge.py`（MCP 桥）的依赖

桥的连接模型：**一条命令一个 SSH exec**（`RouterConnection._run`），取 `result.stdout`，只做 `\r\n → \n` 和首尾 `strip()`，**不做提示符/ANSI 清洗**（因此 SSH exec 不会混入 `esp32> ` 提示符）。超时 `COMMAND_TIMEOUT=10 s`（`ping` 用 15 s），连接超时 10 s。

### 6.1 真正被正则解析的输出：只有 `show acl`

```python
raw = await _cmd("show acl")
sections = re.split(r"(?=^ACL: )", raw, flags=re.MULTILINE)   # 按行首 "ACL: " 切段
for section in sections:
    if section.startswith("ACL: to_ap"):   ...  # 改名/重排为 “Upstream”
    elif section.startswith("ACL: from_ap"): ... # 改名/重排为 “Downstream”
return "\n\n".join(parts) if parts else raw
```

依赖的关键行格式（**必须保持稳定**）：

| 依赖点 | 稳定格式 | 位置 |
|---|---|---|
| 段起始行 | `ACL: to_esp` / `ACL: from_esp` / `ACL: to_ap` / `ACL: from_ap`（`ACL:` 后一个空格，行首无缩进） | `acl_print_with_names()` `printf("\nACL: %s\n", …)` |
| 桥实际使用的两段 | `ACL: to_ap`（→ “Upstream”）、`ACL: from_ap`（→ “Downstream”）；改名会让桥**静默回退为原文**（不报错） | `esp_nat_bridge.py:213-222` |
| 段内统计行 | `Stats: allowed=%lu, denied=%lu, no_match=%lu` | 同上 |
| 段内表头 | `Idx  Proto  Source  Destination  SPort  DPort  Action  Hits`（桥只做段切分，不解析列，但说明书引用「稳定」时以此为准） | `acl_print_with_names()` |

其余命令的输出都**当作不透明文本**直接回给上层：`show status`、`show config`、`show mappings`、`heap`、`version`、`bytes`、`scan`、`ap`、`pcap mode/status/snaplen`、`set_ttl`（查询）、`ping`、`restart` 等。桥还**依赖命令语法**（而非输出）拼字符串，例如 `set_sta_mac` 会把 `AA:BB:…` 用 `re.split(r"[:\-]")` 转成十进制、`dhcp_reserve add … -n …`、`acl <list> <proto> <src> <sport> <dst> <dport> <action>`。

### 6.2 稳定性建议（写说明书时）

- 可标注「输出格式稳定」：`show acl` 的**段头行**（尤其 `ACL: to_ap` / `ACL: from_ap`）与 `Stats:` 行；改动这些文本必须同步改 `esp_nat_bridge.py`。
- 不建议承诺稳定：`version`（IDF/芯片信息）、`tasks`（FreeRTOS 格式）、`help`（argtable 术语表）、`show routes`（接口名）、`show status` 的客户端明细（列宽/可选 TX-RX 列）。
- 非控制台但被桥使用的「协议」：PCAP 流（TCP 19000，标准 pcap 全局头 magic/版本，桥用 `struct.unpack` 校验）、SSH 主机密钥指纹（`SHA256:`，桥可 pin）。
- 桥与固件不一致的两处（代码事实，建议报给上游）：`delete_portmap` 发送 `portmap del <proto> <port>`（缺必填的 `<int_ip> <int_port>`，argtable 会报错）；`set_ap`/`set_sta` 传空密码时拼出尾随空格（token 被丢弃，缺少必填参数）。手工 CLI 不受影响。

---

## 7. 值得注意的坑（说明书「注意」框素材）

1. **SSID/密码中的 `+` 和 `%XX` 会被解码**：`set_sta`/`set_ap`/`set_sta_static`/`set_ap_ip`/`set_ap_dns`/`set_hostname` 都走 `preprocess_string()`，`+`→空格、`%41`→`A`。SSID 含 `+` 必须写 `%2B`。
2. **空字符串参数必须写成 `""`**：`esp_console_split_argv` 只保留引号内的空 token；`set_ap_dns ""`、`set_router_password ""`、`set_hostname ""` 可用，直接不写参数会被 argtable 判为缺参。
3. **串口无鉴权、显示明文密码**：`show config` 在串口输出明文 SSID 密码/AP 密码；只有通过 SSH 抓取时才打 `***`。物理串口即最高权限。
4. **`set_ap_ip` 换网段会静默清空 DHCP 保留 + 端口映射**（/24 变化时），这是破坏性操作。
5. **`portmap del` 要补齐 5 个参数**（argtable 必填项），否则只报解析错误；且 `add` 成功时**没有任何输出**，容易误判失败。
6. **`dhcp_reserve add` 的 `<ip>` 实为必填**（代码未防空指针），说明书写法固定为 3 参数。
7. **MAC 地址用「6 个十进制数」**：CLI 的 `set_sta_mac`/`set_ap_mac` 参数是 0–255 的十进制，不认 `AA:BB:…` 形式（MCP 桥代为转换）；`dhcp_reserve` 相反，认冒号/横线十六进制。文档要分开写。
8. **大输出在 SSH 会被截断**：捕获缓冲 10 240 B（例如客户端很多时的 `show status`、`tasks`）；串口不受限。
9. **`show ota` 才是固件版本**，`version` 只报芯片/IDF；`help` 的输出格式由 IDF 决定。
10. **`web_ui bind` 的持久化缺口**：保存了 `web_bind` 但代码未见启动回读 → 重启后回到全部接口。
11. **`deep_sleep`/`light_sleep` 会让路由器直接下线**，属于 IDF 示例命令，说明书应归入「调试/慎用」而非日常功能。
12. **`pcap` 模式不持久化**，重启回 off；PCAP 19000 端口**无鉴权**，任何能路由到设备的主机都能抓包。
13. **`factory_reset` 会清掉 Web 密码**，之后 SSH 远程控制台会拒登（需串口/Web 重设密码）；同时 `esp_wifi_restore()` 会复位 WiFi 校准数据。
14. **`set_tx_power 0` 需重启**，而 2–20 立即生效——同一命令两种时序，文档要写清。
15. **VPN 配置只能整段保存**（`set_vpn` 一次写多个键），改一项需重启；`.conf` 导入只有 Web UI；VPN 开启后按 MTU 自动改写 MSS/PMTU，会覆盖手工设置（代码中 MSS/PMTU 无 CLI）。

---

## 8. 「代码中未明确 / 未实现」清单（不要在说明书里写死）

- **串口退出方式**：没有软件退出命令；只有 `idf.py monitor` 的 `Ctrl+]`（工具行为，非固件命令）。
- **MQTT/Home Assistant**：无 CLI 命令，仅有 Web UI 与编译开关。
- **MSS Clamp / Path MTU 手工设置**：无 CLI；只在 `show vpn` 只读展示。
- **OTA 升级**：无 CLI，仅 Web UI 上传。
- **`web_ui bind` 重启后是否保持**：写入 NVS 但未见读取代码 → 推断不保持，代码未明确表态。
- **`show config` 中 hostname 默认值文案**：`DEFAULT_HOSTNAME` 是 `esp32-nat-router`，但空 hostname 的提示文案写作 `default 'espressif'`，两处不一致。
- **ESP_LOG 是否出现在 SSH 输出**：只包装了 printf/puts/putchar/fputs/fwrite；ESP_LOG 路径未包装，行为未明确（不建议在说明书承诺日志可见）。
- **IP/端口参数的边界校验**：`set_sta_static`、`set_sta_mac`、`set_ap_mac`、`portmap` 端口、`dhcp_reserve` 之外的 IP 串均未做完整校验；非法值的运行时行为（启动失败/回退 DHCP）代码未明确。
- **超长 SSID / 密码**：`set_sta`/`set_ap` 直接 `nvs_set_str`，CLI 未做 SSID 长度校验；超过 WiFi 驱动 32 字节上限时的截断/启动行为代码中未明确。
- **默认 AP 认证与空密码的组合**：出厂 `ap_passwd` 为空且 `ap_authmode` 为 `wpa2wpa3`，代码按 `strlen(passwd)<8` 走开放网络分支；开放网络的最终协商细节属 WiFi 驱动行为，代码中未明确。
