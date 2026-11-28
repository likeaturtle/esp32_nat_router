# 05 · NVS 持久化配置参数全集 — 调研笔记

> 用途：编写中文产品说明书附录「全部持久化配置项 / 配置备份与恢复 / 恢复出厂 / 凭据处理」。
> 调研基线：仓库 `master` 分支（只读）；未修改任何已有文件，未编译、未烧录。
> 方法：grep 全仓库 `main/`、`components/`、`include/` 中所有 `get_config_param_{str,int,blob}` / `set_config_param_{str,int,blob}` / `nvs_get_*` / `nvs_set_*` / `nvs_erase_*` 调用，并核对 `include/*.h` 与各组件内 `NVS_KEY_*` 宏；键名、类型、默认值、上下限全部回到源码确认。
> 约定：代码中找不到默认值/上限的写「未明确」，不做推测；「类型」列写 NVS 实际存储宽度（i32/u8/u16/u32/str/blob）。
> 相关笔记：`01-cli.md`（控制台命令）、`02-webui.md`（Web 页面）、`04-build-hardware.md`（构建/恢复出厂硬件细节）；本文只覆盖 NVS 侧事实。

---

## 0. 证据来源速查

| 主题 | 主要依据（仓库内路径:行） |
|---|---|
| 命名空间与键长约束 | `include/router_config.h:16`（`PARAM_NAMESPACE "esp32_nat"`）；存取接口声明 `include/wifi_config.h:99-105`；`CLAUDE.md`「Keys are ≤15 chars」 |
| 6 个 NVS 存取封装 | `components/cmd_router/cmd_router.c:199-314` |
| 启动时批量加载/默认值 | `main/esp32_nat_router.c:1274-1700` |
| 日志脱敏名单 | `components/cmd_router/cmd_router.c:186-197`（`is_secret_param`） |
| 配置导出/导入 | `components/http_server/http_server.c:591-771`（实现）、`:788-933`（HTTP handler） |
| 明文导出排除清单 | `components/http_server/http_server.c:606-626` |
| 恢复出厂（CLI） | `components/cmd_system/cmd_system.c:151-184` |
| 恢复出厂（BOOT 键） | `main/esp32_nat_router.c:322-329,334-338,371-394`；按住阈值 5000 ms |
| BOOT 键阈值/GPIO | `main/esp32_nat_router.c:322-329`（GPIO0/9/28；仅 WiFi 上行构建编译） |
| ACL 持久化 | `components/acl/acl_nvs.c:15-101` |
| 端口映射持久化 | `main/portmap.c:77-164` |
| DHCP 保留持久化 | `main/dhcp_manager.c:24-46,140-180` |
| MQTT / Syslog / 远程控制台 / OLED 键 | `components/mqtt_ha/mqtt_ha.c:37-42`；`components/syslog/syslog_client.c:47-50`；`components/remote_console/remote_console.c:39-43`、`ssh_transport.c:41,308-330`；`components/oled_display/oled_display.c:39-40,467-520` |
| 抓包无持久化 | `components/pcap_capture/*.c`（全组件无 `nvs_*` 调用） |

---

## 1. 总览

- **命名空间**：`esp32_nat`（`include/router_config.h:16`）。所有键均在同一个命名空间，没有第二个应用命名空间（OLED 组件另有一份同名宏，值相同：`components/oled_display/oled_display.c:40`）。
- **键总数：78 个**（按仓库全部 `nvs_set_*`/`set_config_param_*` 写入点去重统计；含 4 个 ACL 列表键 `acl_0..acl_3`，不含从未落盘的 PCAP 参数）。
- **键名长度**：全部 ≤ 13 字符（最长 `ap_known_only`），满足 NVS 键名 ≤15 字符的限制；仓库内无超长键。
- **读写封装**：`set_config_param_*` 每次 `nvs_open(READWRITE)` → `nvs_set_*` → `nvs_commit` → `nvs_close`（逐键提交，无批量事务）；`get_config_param_str` 会 `malloc` 返回值，调用方负责 `free`。缺键统一返回 `ESP_ERR_NVS_NOT_FOUND`，不自动写默认值——**默认值只在启动加载时的局部变量里体现**。
- **类型分布（78 键）**：`str` 27、`i32` 35、`u8` 4（`log_level`、`syslog_en`、`rc_enabled`、`rc_bind`）、`u16` 2（`syslog_port`、`rc_port`）、`u32` 1（`rc_timeout`）、`blob` 9（`mac`、`ap_mac`、`dhcp_res`、`portmap_tab`、`acl_0..3`、`rc_hostkey`）；27+35+4+2+1+9 = 78。
- **敏感凭据：7 个**——`passwd`、`ap_passwd`、`web_password`、`vpn_privkey`、`vpn_psk`、`mqtt_pass`、`rc_hostkey`（与 `is_secret_param()` 和明文导出排除清单完全一致）。
- **目标差异**：`mac`/`ssid`/`passwd`/`ent_*`/`eap_*`/`ttls_phase2`/`cert_bundle`/`no_time_chk`/`sta_band` 只在 WiFi 上行构建存在；`ap_channel` 只在 `CONFIG_ETH_UPLINK` 构建读写；`rf_switch` 只在 ESP32-C6 读取（旧键兼容）；`oled_*` 只在 C3/S3 构建读写。跨变体恢复配置时，不适用的键会留在 NVS 中并被原样再次导出。

**表格约定**：`UI / CLI` 列只写实际存在的入口——Web 路径（`/config`、`/mappings`、`/firewall`、`/vpn`、`/setup`）与控制台命令；写「无 Web」表示只能在控制台/MQTT 设置；`敏感` 列 ✓ 表示命中日志脱敏 + 明文导出排除。默认值一栏的「键缺失时」表示启动加载函数的局部默认值。

---

## 2. 分组明细

### 2.1 系统 / 身份（13 键）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `hostname` | str | `esp32-nat-router`（`DEFAULT_HOSTNAME`，键为空也回落到它） | ≤32 字符，仅 `[A-Za-z0-9-]`；空串 = 回落默认 | DHCP Option 12 主机名 + mDNS 名（`<hostname>.local`，C5 无 mDNS） | `/config`「Hostname」；`set_hostname` | ✗ |
| `tz` | str | 未设置 → UTC（`getenv("TZ")` 为空） | 未明确（POSIX TZ 串，应用不校验） | 本地时区，仅用于日志/显示时间戳 | `set_tz` | ✗ |
| `log_level` | u8 | 2（`ESP_LOG_WARN`） | 0–5（none/error/warn/info/debug/verbose）；越界忽略 | 全局默认日志级别 | `log_level <level>`（`-t` 指定 tag 时不落盘） | ✗ |
| `mac` | blob 6 B | 键缺失 → 不调 `esp_wifi_set_mac`，用芯片默认 STA MAC | 6 字节；每字节经 `arg_int`（0–255 未在此处校验） | STA 接口 MAC 覆写 | `/config`「STA MAC」；`set_sta_mac` | ✗ |
| `ap_mac` | blob 6 B | 同上，用芯片默认 AP MAC | 6 字节 | AP 接口 MAC 覆写 | `/config`「MAC address」；`set_ap_mac` | ✗ |
| `wifi_cc` | str | `01`（world-safe，`main/esp32_nat_router.c:102`） | 恰好 2 字符，保存前转大写；启动时只有长度=2 才采用 | WiFi 监管国家码，`esp_wifi_set_country_code` | `set_wifi_country` | ✗ |
| `tx_power` | i32 | 0（= 最大/默认） | 0 或 2–20 dBm；启动时仅 2–20 生效 | 最大发射功率（`dbm×4` 写入驱动） | `set_tx_power` | ✗ |
| `ant_gpio` | i32 | −1（禁用，引脚不动） | −1 或 0…`GPIO_NUM_MAX`−1 | 天线（RF）切换控制 GPIO | `/config` 天线区；`set_antenna` | ✗ |
| `ant_en` | i32 | −1（无使能脚） | −1 或可用 GPIO | RF 开关使能 GPIO（使用时拉低） | 同上 | ✗ |
| `ant_sel` | i32 | 0 | 0=板载/内置，1=外置 | 当前天线选择电平 | 同上 | ✗ |
| `rf_switch` | i32 | 0 | 0/1 | **ESP32-C6 旧键**（XIAO：1=外置）；仅当 `ant_gpio` 缺失时用于推导 GPIO14/GPIO3 | `set_rf_switch_XIAO`（同时写 `ant_*`） | ✗ |
| `cstats_en` | i32 | 0（关闭） | 0/1 | 每客户端流量统计开关（关闭时热路径零开销） | `client_stats enable\|disable` | ✗ |
| `wd_s` | i32 | 0（禁用） | 0–65535 秒；越界忽略 | 上行断线看门狗：连续断开超时自动重启 | `set_watchdog <秒>` | ✗ |

### 2.2 上行 WiFi（含企业级 EAP）（12 键）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `ssid` | str | `""`（未配置 STA，触发 Captive Portal DNS） | ≤31 有效字符（驱动 `ssid[32]`，`strlcpy` 截断） | 上行 WiFi SSID | `/config`、`/setup`；`set_sta` | ✗ |
| `passwd` | str | `""` | 空 = 开放；PSK 时 8–63；EAP 时同时作为 EAP 密码（长度未明确） | 上行 WiFi 密码 / EAP 密码 | `/config`、`/setup`；`set_sta` | ✓ |
| `ent_username` | str | `""` | 未明确（应用不校验；NVS 字符串上限 4000 B） | 非空即启用 WPA2-Enterprise；EAP 用户名 | `/config`、`/setup`；`set_sta -u` | ✗ |
| `ent_identity` | str | `""` | 未明确 | EAP 身份（空则沿用用户名） | 同上；`set_sta -a` | ✗ |
| `eap_method` | i32 | 0 | 0–3（0=Auto，1=PEAP，2=TTLS，3=TLS） | EAP 方法枚举；**代码只保存/显示，未下发给驱动**（仓库无 `esp_eap_client_set_eap_method` 调用，实际 EAP 方法为驱动默认值，默认值未明确） | `/config`、`set_sta -e` | ✗ |
| `ttls_phase2` | i32 | 0 | 0–3（MSCHAPv2/MSCHAP/PAP/CHAP）；0–3 才下发 | TTLS 二阶段方法，`esp_eap_client_set_ttls_phase2_method` | `/config`、`set_sta -p` | ✗ |
| `cert_bundle` | i32 | 0 | 0/1 | 使用 CA 证书包校验服务器（仅 `CONFIG_MBEDTLS_CERTIFICATE_BUNDLE` 编入时生效） | `/config` 复选框、`set_sta -c` | ✗ |
| `no_time_chk` | i32 | 0 | 0/1 | 关闭证书有效期检查 | `/config` 复选框、`set_sta -t` | ✗ |
| `static_ip` | str | `""`（= 用 DHCP） | IPv4 字符串；应用不做语法校验（`esp_ip4addr_aton`，失败为 0） | STA 静态 IP；三项需**同时**非空才启用静态 IP | `/config`「Static IP」；`set_sta_static`；`set_sta_static dhcp` 删除三键 | ✗ |
| `subnet_mask` | str | `""` | 同上 | 静态 IP 子网掩码 | 同上 | ✗ |
| `gateway_addr` | str | `""` | 同上 | 静态 IP 网关 | 同上 | ✗ |
| `sta_band` | i32 | 0（auto） | 0/1/2；仅 C5（`WIFI_HAS_5GHZ`）读写，越界回落 0 | STA 频段偏好：0=自动，1=2.4 GHz，2=5 GHz | `/config`「Band」；`set_sta_band` | ✗ |

### 2.3 AP（8 键）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `ap_ssid` | str | `ESP32_NAT_Router` | ≤31 有效字符（驱动 `ssid[32]` 截断）；空串未拦截 | SoftAP SSID | `/config`、`/setup`；`set_ap` | ✗ |
| `ap_passwd` | str | `""`（开放网络） | <8 → 强制 `WIFI_AUTH_OPEN`；≥8 按 WPA2（实际 ≤63） | SoftAP 密码 | `/config`、`/setup`；`set_ap` | ✓ |
| `ap_ip` | str | `192.168.4.1`（`DEFAULT_AP_IP`） | IPv4 字符串（应用不做严格校验）；网段固定 /24 | AP 接口 IP（同时作为网关与 DHCP 服务器地址） | `/config`、`/setup`；`set_ap_ip` | ✗ |
| `ap_disabled` | i32 | 0（启用） | 0/1 | 关闭 AP 接口（STA-only 模式） | `/config`「Enabled」；`ap enable\|disable`；MQTT `ap` 命令 | ✗ |
| `ap_nat` | i32 | 1（NAT 开） | 0/1 | 1=NAT（默认），0=路由模式（不做地址转换） | `/config`「NAT」；`set_ap_nat` | ✗ |
| `ap_hidden` | i32 | 0（广播） | 0/1 | 隐藏 SSID | `/config` 复选框；`set_ap_hidden` | ✗ |
| `ap_authmode` | i32 | 0 | 0/1/2；越界忽略 | 0=WPA2/WPA3，1=WPA2 only，2=WPA3 only | `/config`「Security」；`set_ap_auth` | ✗ |
| `ap_channel` | i32 | 0（自动） | 0 或 1–13；仅 `CONFIG_ETH_UPLINK` 存在 | 固定 AP 信道（WiFi 上行时信道跟随 STA，不可设） | `/config`；`set_ap_channel` | ✗ |

### 2.4 DHCP / 保留（2 键）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `ap_known_only` | i32 | 0（全部允许） | 0/1 | 仅允许有固定 IP 保留记录的客户端接入（对**新连接**生效） | `/mappings` 复选框；`set_ap_known_only` | ✗ |
| `dhcp_res` | blob | 无键 = 全零表（无保留、无拉黑） | 长度必须精确等于 `sizeof(struct dhcp_reservation_entry) × MAX_DHCP_RESERVATIONS`（`MAX = AP_MAX_CONNECTIONS+2`，即 10 或 7 条；结构体字段：`mac[6]`、`ip`、`name[32]`、`valid`）。长度不符 → `ESP_ERR_NVS_INVALID_LENGTH`，保留空表 | DHCP 静态保留 / 拉黑表：`ip==0` 表示拉黑该 MAC | `/mappings`；`dhcp_reserve add\|del\|block` | ✗ |

### 2.5 端口映射（1 键）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `portmap_tab` | blob | 无键 = 空表 | 长度必须精确等于 `sizeof(struct portmap_table_entry) × IP_PORTMAP_MAX`；`IP_PORTMAP_MAX` 由 lwIP/IDF 提供、**仓库未定义具体数值（未明确）**；每条：`daddr`、`mport`、`dport`、`proto`(6/17)、`valid`、`iface`(0=上行 STA/ETH，1=VPN)。加载时 `iface>1` 纠正为 0 | NAT 端口转发表（整表覆盖写） | `/mappings`；`portmap add\|del` | ✗ |

### 2.6 防火墙 ACL（4 键）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `acl_0` | blob | 无键 = 空规则表（全部放行） | 长度 = `sizeof(acl_entry_t) × MAX_ACL_ENTRIES`（16 条/列表）。加载**不校验精确长度**：长度不符时 `nvs_get_blob` 报错，保留空表；命中计数 `hit_count` 每次启动清零 | 列表 0 = `to_esp`（公网→ESP32） | `/firewall`；`acl to_esp …` | ✗ |
| `acl_1` | blob | 同上 | 同上 | 列表 1 = `from_esp`（ESP32→公网） | `/firewall`；`acl from_esp …` | ✗ |
| `acl_2` | blob | 同上 | 同上 | 列表 2 = `to_ap`（客户端→ESP32） | `/firewall`；`acl to_ap …` | ✗ |
| `acl_3` | blob | 同上 | 同上 | 列表 3 = `from_ap`（ESP32→客户端） | `/firewall`；`acl from_ap …` | ✗ |

规则字段：`src`/`s_mask`/`dest`/`d_mask`（预掩码）、`s_port`/`d_port`（0=任意）、`proto`（0=任意/1=ICMP/6=TCP/17=UDP）、`allow`（0=deny、1=allow，可或 `ACL_MONITOR`=0x02 送抓包）、`hit_count`（不持久语义，仅内存）。

### 2.7 TTL / DNS / MTU（2 键）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `sta_ttl` | i32 | 0（禁用） | 0–255；越界忽略。0=不改 TTL；1=仅上行改；≥2=上行+下行都改 | 上行 IPv4 TTL 覆写（下游改写仅 ≥2 生效） | `set_ttl` | ✗ |
| `ap_dns` | str | `""`（自动） | IPv4 字符串（不校验）；空 = 自动。优先级：`vpn_dns`（VPN 开启且有值）> `ap_dns` > 上游学习到的 DNS；无上游时回落 `1.1.1.1` 或 `8.8.8.8`（静态 IP 路径） | 下发给 AP 客户端的 DNS 服务器 | `/config`「DNS server」；`set_ap_dns` | ✗ |

> **MTU 说明**：仓库**没有**持久化的 MSS/PMTU 键。`ap_mss_clamp` 与 `ap_pmtu` 是运行期派生值：VPN 开启时 `ap_pmtu = vpn_mtu`、`ap_mss_clamp = vpn_mtu − 40`（`main/esp32_nat_router.c:1597-1602`）；关闭 VPN 时保持 0（不钳制）。

### 2.8 VPN（WireGuard，13 键）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `vpn_enabled` | i32 | 0（关闭） | 0/1 | VPN 总开关；导入 `.conf` 成功自动置 1 | `/vpn`；`set_vpn -e` | ✗ |
| `vpn_privkey` | str | `""` | 未明确（base64，导入时缓冲 128 B）；应用不校验格式 | WireGuard 本端私钥 | `/vpn`（password 框，空=不改）；`set_vpn`；`.conf` 导入 | ✓ |
| `vpn_pubkey` | str | `""` | 未明确（同上） | 对端公钥 | `/vpn`；`set_vpn`；`.conf` 导入 | ✗ |
| `vpn_psk` | str | `""` | 未明确（可为空） | 预共享密钥（可选） | `/vpn`（password 框，空=不改）；`set_vpn -k`；`.conf` 导入 | ✓ |
| `vpn_endpoint` | str | `""` | 未明确（主机名/IP） | 对端地址 | `/vpn`；`set_vpn` | ✗ |
| `vpn_port` | i32 | 51820 | 1–65535（Web 表单 min/max；CLI 未显式校验，导入按 `Endpoint` 的 `:port` 解析） | 对端 UDP 端口 | `/vpn`；`set_vpn -p` | ✗ |
| `vpn_ip` | str | `""` | IPv4 字符串（不校验）；导入必需字段 | 隧道本端地址 | `/vpn`；`set_vpn` | ✗ |
| `vpn_mask` | str | `255.255.255.0` | IPv4 掩码字符串；`.conf` 导入时按 `Address` 前缀换算，无前缀按 /32 → `255.255.255.255` | 隧道子网掩码 | `/vpn`；`set_vpn -m` | ✗ |
| `vpn_dns` | str | `""` | IPv4 字符串（不校验） | VPN 开启且非空时，作为 AP 客户端 DNS（优先于 `ap_dns`） | `/vpn`「DNS」；`set_vpn -d` | ✗ |
| `vpn_ka` | i32 | 0（禁用） | 0–65535 秒（Web min/max；CLI 不校验） | PersistentKeepalive | `/vpn`；`set_vpn -a` | ✗ |
| `vpn_mtu` | i32 | 1420（`VPN_MTU_DEFAULT`） | 1280–1420（`VPN_MTU_MIN/MAX`）；加载时钳制，Web/CLI 校验；导入仅在 >0 时写 | 隧道 MTU，并派生 MSS/PMTU | `/vpn`；`set_vpn -M` | ✗ |
| `vpn_ks` | i32 | 1（开） | 0/1 | Kill switch：VPN 断开时阻断 AP 客户端上网 | `/vpn`；`set_vpn -K` | ✗ |
| `vpn_rall` | i32 | 1（全局路由） | 0/1 | 1=全部流量走 VPN；0=仅 VPN 子网（split tunnel） | `/vpn`；`set_vpn -R`；导入按 `AllowedIPs` 是否含 `0.0.0.0/0` 自动置位 | ✗ |

### 2.9 抓包（0 个持久化键）

代码事实：`components/pcap_capture/` 整体**没有任何 `nvs_*` 调用**，PCAP 模式与 snaplen 均为运行期变量，重启后回到默认（模式 `PCAP_MODE_OFF`；snaplen 默认 C3/C5=64 B、其他=96 B，可设 64–1600 B；抓包服务 TCP 19000 按需启动）。因此「抓包」组**没有可导出/可备份的 NVS 参数**；Web `/config` 与 `pcap` 命令设置的值重启即失效。说明书不应把它列入「持久化配置」。

### 2.10 Web（4 键）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `web_disabled` | str | `"0"`（启用） | 字符串 `"0"`/`"1"`；启动时仅当等于 `"0"` 才启动 HTTP 服务 | 禁用 Web 服务（只能经串口/SSH 重新启用） | `/config`「Disable web UI」；`web_ui enable\|disable`；MQTT `web_ui` 命令 | ✗ |
| `web_port` | i32 | 80 | 1–65535（CLI 校验；Web 无输入框） | HTTP 监听端口 | `web_ui port <port>` | ✗ |
| `web_bind` | i32 | 0x07（AP\|STA\|VPN 全部） | 位掩码 `AP=0x01`、`STA=0x02`、`VPN=0x04`；0 视为 `AP`；启动时按三掩码裁剪 | 允许访问 Web 的接口集合 | `/config` Danger zone；`web_ui bind ap,sta,vpn` | ✗ |
| `web_password` | str | 无键 = 未设密码（不鉴权） | 哈希格式 `salt_hex(32) : hash_hex(64)` = 97 字符；空串 = 关闭密码；旧明文格式在**登录成功时**自动迁移为哈希 | Web/SSH 共用登录密码（SHA-256+16 B 随机盐）；不回显到页面 | 首页登录表单；`set_router_password` | ✓ |

### 2.11 远程控制台（SSH，5 键）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `rc_enabled` | u8 | 0（关闭） | 0/1 | 远程控制台总开关 | `/config`；`remote_console enable\|disable`；MQTT `remote_console` 命令 | ✗ |
| `rc_port` | u16 | 22 | 1–65535（CLI 校验；Web 表单 1–65535） | SSH 监听端口 | `/config`；`remote_console port` | ✗ |
| `rc_bind` | u8 | 0x01（仅 AP） | 位掩码 0x01/0x02/0x04，0 视为 AP；旧枚举值 0/1/2 在加载时迁移为掩码 | 允许连接的接口集合 | `/config`；`remote_console bind` | ✗ |
| `rc_timeout` | u32 | 300 秒 | 0 = 无超时；Web 表单 0–86400；CLI 取 `atoi`（负数转 uint32 未明确） | 会话空闲超时 | `/config`；`remote_console timeout` | ✗ |
| `rc_hostkey` | blob 32 B | 首次启用/初始化 SSH 时自动生成（P-256 私钥标量） | 固定 32 字节；无 UI/CLI 修改入口 | SSH 主机私钥（指纹可在 `/config` 与 `remote_console status` 查看） | 自动生成 | ✓ |

### 2.12 MQTT（Home Assistant，5 键；需 `CONFIG_MQTT_HOMEASSISTANT`，默认 y）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `mqtt_en` | i32 | 0（关闭） | 0/1 | MQTT HA 集成开关（启动时若已开启且 URI 非空则自动连接） | 无 Web；`mqtt enable\|disable` | ✗ |
| `mqtt_uri` | str | `""` | ≤127 字符（`MQTT_URI_MAX=128` 含 NUL，`strncpy` 截断） | Broker URI（如 `mqtt://host:1883`） | 无 Web；`mqtt broker <uri>` | ✗ |
| `mqtt_user` | str | `""` | ≤63 字符（`MQTT_CRED_MAX=64`） | Broker 用户名 | 无 Web；`mqtt user <user> <pass>` | ✗ |
| `mqtt_pass` | str | `""` | ≤63 字符（同上） | Broker 密码 | 无 Web；`mqtt user <user> <pass>` | ✓ |
| `mqtt_intv` | i32 | 30 秒（`CONFIG_MQTT_DEFAULT_INTERVAL`，Kconfig 默认 30，范围 5–3600） | 5–3600 秒；加载时钳制，CLI 校验 | 状态发布间隔 | 无 Web；`mqtt interval <秒>` | ✗ |

> 注：全仓库其他文档若称「MQTT 无 CLI 入口」，以代码为准——`components/mqtt_ha/mqtt_ha.c:701-826` 注册了 `mqtt` 命令（`status/enable/disable/broker/user/interval/rediscover`），并在 `app_main` 经 `mqtt_ha_init()` 注册（`main/esp32_nat_router.c:1720-1722`）。此外 MQTT 订阅 `esp32_nat_router/command/{restart,web_ui,remote_console,ap}` 四个控制主题：`web_ui` 写 `web_disabled`、`remote_console` 写 `rc_enabled`、`ap` 写 `ap_disabled`、`restart` 直接重启（`mqtt_ha.c:528-580`）。

### 2.13 LED / OLED（6 键）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `led_gpio` | i32 | −1（无状态灯） | −1 或 0–48（CLI 校验） | 状态 LED GPIO；重启生效 | `set_led_gpio` | ✗ |
| `led_low` | i32 | 0（高电平点亮） | 0/1 | LED 低电平有效（反相）；立即生效 | `set_led_lowactive` | ✗ |
| `ls_gpio` | i32 | −1（无灯带） | −1 或 0–48 | 可寻址灯带（WS2812/SK6812）数据脚；重启生效；C5 用 bit-bang 驱动 | `set_led_strip` | ✗ |
| `oled_en` | i32 | 0（关闭） | 0/1；仅 C3/S3 构建存在 | OLED 显示开关；重启生效 | `set_oled enable\|disable` | ✗ |
| `oled_sda` | i32 | 17（S3，Heltec）/ 5（C3） | 0–48，且必须 ≠ `oled_scl` | OLED I2C SDA 引脚；重启生效 | `set_oled_gpio <sda> <scl>` | ✗ |
| `oled_scl` | i32 | 18（S3）/ 6（C3） | 0–48，且必须 ≠ `oled_sda` | OLED I2C SCL 引脚；重启生效 | 同上 | ✗ |

### 2.14 其他（3 键）

| 键名 | 类型 | 默认值（键缺失时） | 范围 / 上限 | 含义 | UI / CLI | 敏感 |
|---|---|---|---|---|---|---|
| `syslog_en` | u8 | 0（关闭） | 0/1 | 远程 syslog 转发开关（UDP，RFC 3164） | 无 Web；`syslog enable\|disable` | ✗ |
| `syslog_srv` | str | `""` | ≤63 字符（`SYSLOG_MAX_SERVER_LEN=64`） | syslog 服务器（IP/主机名） | 无 Web；`syslog enable <server> [port]` | ✗ |
| `syslog_port` | u16 | 514（`SYSLOG_DEFAULT_PORT`） | 1–65535（CLI 校验） | syslog UDP 端口 | 无 Web；同上 | ✗ |

---

## 3. 配置导出（`nvs_export_to_json_robust`）

### 3.1 触发、鉴权与文件名

- 入口：`POST /api/config-export`（`components/http_server/http_server.c:788-847`）。
- 先过 CSRF 校验；若已设置 `web_password`，还要求已登录，否则 403。
- 可选请求体 `{"pass":"..."}`（≤127 字符）：**为空 → 明文导出；非空 → 加密导出**。
- 响应头：`Content-Type: application/json`、`Content-Disposition: attachment; filename="esp32_nat_config.json"`。
- 实现方式：`nvs_open(READONLY)` + `nvs_entry_find_in_handle(NVS_TYPE_ANY)` 遍历命名空间**全部键**（顺序由 NVS 迭代决定，无固定排序），逐个读取后拼成无缩进 JSON（`cJSON_PrintUnformatted`）。导出内容中**没有**命名空间名、固件版本、导出时间等元数据字段。

### 3.2 明文格式

JSON **数组**，每个元素一个对象：

```json
[{"key":"ap_ssid","type":33,"val":"ESP32_NAT_Router"},
 {"key":"ap_ip","type":33,"val":"192.168.4.1"},
 {"key":"sta_ttl","type":20,"val":0},
 {"key":"mac","type":66,"val":"aabbccddeeff"},
 {"key":"rc_port","type":2,"val":22}]
```

| 字段 | 说明 |
|---|---|
| `key` | NVS 键名（字符串，全部 ≤15 字符） |
| `type` | NVS 条目类型码，直接来自 `nvs_entry_info_t.type`（按 ESP-IDF `nvs_type_t`：U8=1、U16=2、U32=4、I32=0x14、STR=0x21、BLOB=0x42；导出的是原值） |
| `val` | U8/U16/U32/I32 → JSON 数字；STR → JSON 字符串；BLOB → **小写十六进制字符串**（无 `0x`、无分隔） |

### 3.3 加密格式

`{"enc":1,"s":"<32 位 hex 盐>","n":"<48 位 hex nonce>","c":"<base64(密文+16 B tag)>"}`

| 参数 | 值（`http_server.c:417-436`） |
|---|---|
| KDF | PBKDF2-HMAC-SHA256，盐 16 B、迭代 10000 次、输出 32 B 密钥 |
| 加密 | XChaCha20-Poly1305 AEAD，24 B nonce、16 B 认证 tag |
| 密文 | `base64(XChaCha20(无缩进 JSON) ‖ tag)` |
| 口令来源 | 导出：请求体 `{"pass":…}`；导入：请求头 `X-Config-Pass` |

### 3.4 明文导出排除清单（7 项，`http_server.c:606-626`）

| 排除键 | 说明（代码注释依据） |
|---|---|
| `passwd` | STA WiFi 密码（EAP 时也是 EAP 密码） |
| `ap_passwd` | AP WiFi 密码 |
| `vpn_privkey` | WireGuard 私钥 |
| `vpn_psk` | WireGuard 预共享密钥 |
| `web_password` | Web/SSH 登录密码的 `盐:哈希`；导出曾使哈希可被离线暴力破解 |
| `mqtt_pass` | MQTT Broker 密码 |
| `rc_hostkey` | SSH 主机私钥 |

- 该过滤**只作用于明文导出**；加密导出（带口令）会把全部键（含上述 7 项）写入密文内。
- 明文导出**仍会包含** `ent_username`、`ent_identity`、`mqtt_user`、`vpn_pubkey`、`vpn_endpoint` 等身份/网络信息（非凭据但属敏感信息，说明书附录需提示）。
- 导出时不会对 `key` 做长度/白名单校验（NVS 中的任何键都会原样导出，包括旧固件遗留键）。
- `get_config_param_str` 在日志里对这 7 个键打印 `<hidden>`（`cmd_router.c:186-197`），但 `config_get_handler`/`vpn_get_handler` 会以 INFO 级别打印**完整 URL 查询串**（含密码/私钥），说明书中「安全注意事项」应提醒：开启 syslog 时这些明文会外发。

---

## 4. 配置导入的校验

入口 `POST /api/config-import`（`components/http_server/http_server.c:849-933`；写入实现 `nvs_import_from_json_robust`，`:693-771`）。实际校验链条：

1. **CSRF**；若设置了 `web_password` 需已登录。
2. **请求体大小**：`0 < content_len ≤ 16384`（`CONFIG_IMPORT_MAX_SIZE`；按「明文 JSON ≤8192 B → 加密后 ~11 KB」估算），否则返回 `{"ok":false,"msg":"Invalid body size"}`。
3. **加密识别**：仅做字符串探测——正文同时含 `"enc"` 与 `"c"` 即按加密报文处理；此时必须带 `X-Config-Pass` 头（≤127 字符），空则报「Encrypted config requires passphrase」；解密失败（tag 不匹配/损坏）报「Decryption failed: wrong passphrase or corrupt file」。
4. **JSON 结构**（`nvs_import_from_json_robust`）：
   - 顶层必须是**数组**，否则 `ESP_ERR_INVALID_ARG`；
   - 第一遍只统计「结构完整」的元素：`key` 为字符串、`type` 为数字、`val` 存在（任意类型均计入）；
   - `valid_count == 0` → 直接失败，**不动 NVS**；
   - 只要 ≥1 条结构完整，**先 `nvs_erase_all(nvs)` 清空整个 `esp32_nat` 命名空间**，再逐条写回。
5. **逐条写入**：按 `type` 分派到 `nvs_set_u8/u16/u32/i32/str/blob`；BLOB 要求 `val` 是十六进制字符串且长度为偶数；未知 type、`val` 类型不匹配、奇数长度十六进制 → **该条静默跳过**。`nvs_set_*` 的返回值**不做检查**（单键写入失败也继续）。
6. **收尾**：`nvs_commit` → 返回 `{"ok":true,"msg":"Config imported. Rebooting..."}` → 3 秒后重启（`esp_timer_start_once(restart_timer, 3000000)`）。

**明确未做的校验（说明书应提示的风险）**：

- 不校验键名白名单/是否属于本固件已知的 78 个键，也不校验键名长度（>15 字符的键由 NVS 拒绝，但错误被忽略）；
- 不校验取值范围、IP/MAC 格式、类型是否与键的预期一致（完全按文件里的 `type` 写）；
- 不校验必填项/完整性：任意残缺子集都能导入，缺失的键在重启后按默认值运行；
- 无版本号/机型字段，跨固件版本、跨芯片变体可互相导入；
- 明文备份不含 7 个凭据键，导入时又先 `erase_all` —— **用明文备份恢复会把 WiFi 密码、AP 密码、Web 密码、VPN 私钥/PSK、MQTT 密码、SSH 主机密钥全部清空**（表现为 AP 变开放、Web 变无密码、VPN 失效），这是附录必须写明的注意点。

---

## 5. 恢复出厂 / 清空范围

| 触发方式 | 行为 | 依据 |
|---|---|---|
| 控制台 `factory_reset` | `nvs_open(esp32_nat, READWRITE)` → `nvs_erase_all` → `nvs_commit`，然后 `esp_wifi_restore()` + `esp_restart()`；失败则报错不重启 | `components/cmd_system/cmd_system.c:151-184` |
| 长按 BOOT 键 5000 ms（每 50 ms 轮询；状态 LED 快速闪烁、灯带红/蓝交替提示） | 同样 `nvs_erase_all` 本命名空间 → `esp_wifi_restore()` → `esp_restart()`。**仅 WiFi 上行构建编译**此逻辑（ETH 构建 `#if !CONFIG_ETH_UPLINK` 排除，注释说明 GPIO0 被 WT32-ETH01 以太网时钟占用）；BOOT GPIO：C5=28，C3/C2/C6=9，其他=0 | `main/esp32_nat_router.c:322-329,334-338,371-394` |
| Web | **没有**「恢复出厂」按钮。`/setup` 的保存只是把 AP/STA 相关键重置为默认值（`ap_ip`、`ap_dns`、`ap_hidden`、`ap_known_only`、`ap_authmode`、`ap_disabled`、`ap_nat`、`static_ip`、`subnet_mask`、`gateway_addr`、`ent_username`、`ent_identity`、`eap_method`、`ttls_phase2`、`cert_bundle`、`no_time_chk`），不清空命名空间；`/config?reset=1` 仅重启 | `http_server.c:3559-3620`、`:1696-1698`、`:2403-2412` |
| 启动时自动擦除 | 仅当 `nvs_flash_init()` 返回 `ESP_ERR_NVS_NO_FREE_PAGES` 或 `ESP_ERR_NVS_NEW_VERSION_FOUND` 时 `nvs_flash_erase()`（**整个 NVS 分区，含其他命名空间**）再初始化 | `main/esp32_nat_router.c:226-234` |

**清空范围（前两种触发）**：

- `esp32_nat` 命名空间内**全部键**（包含 7 个凭据键、`acl_0..3`、`dhcp_res`、`portmap_tab`、`rc_hostkey`、通过导入写入的任何键）；
- WiFi 驱动自身的持久化设置（`esp_wifi_restore()` 将其恢复为默认）；
- 不擦除固件/分区表/OTA 状态，不格式化文件系统（`CONFIG_STORE_HISTORY` 的命令历史在文件系统，不在 NVS，不受影响）。

---

## 6. 未持久化 / 派生项（附录中不要写成 NVS 参数）

| 项 | 事实 |
|---|---|
| PCAP 模式 / snaplen | 无 NVS 键；默认 OFF、snaplen 64 B（C3/C5）/96 B（其他），范围 64–1600，重启复位 |
| MSS clamp / Path MTU | 派生自 `vpn_mtu`（`ap_mss_clamp=vpn_mtu-40`、`ap_pmtu=vpn_mtu`），无独立键 |
| 字节计数、连接数、运行时间、PCAP 计数、ACL `hit_count` | 纯内存，重启清零（ACL 命中计数在加载时显式置 0） |
| Web/SSH 登录失败退避状态 | 纯内存 |
| MQTT/TCP 连接状态、设备 ID | 设备 ID 由 AP MAC 现场生成，不落盘 |
| 命令历史 | 文件系统（`CONFIG_STORE_HISTORY`），非 NVS |
| Web 会话 Cookie | 内存 |

---

## 7. 敏感凭据处理小结（7 键）

| 键 | 写入入口 | 日志 | 明文导出 | 页面回显 |
|---|---|---|---|---|
| `passwd` | `set_sta` / `/config` / `/setup` | `get_config_param_str` 打 `<hidden>`；但 `config_get_handler` 的 URL 日志会打印明文 | 排除 | 密码框 placeholder「unchanged」 |
| `ap_passwd` | `set_ap` / `/config` / `/setup` | 同上 | 排除 | 同上 |
| `web_password` | `set_router_password` / 登录后改密 | 哈希，不打印明文 | 排除 | 仅显示「已设置」语义，不回显 |
| `vpn_privkey` | `/vpn` / `set_vpn` / `.conf` 导入 | `<hidden>` | 排除 | password 框，placeholder「unchanged」 |
| `vpn_psk` | 同上 | `<hidden>` | 排除 | 同上 |
| `mqtt_pass` | `mqtt user` | `<hidden>` | 排除 | 无 Web |
| `rc_hostkey` | 首次 SSH 初始化自动生成 | 仅指纹 | 排除 | 仅指纹（`/config`、`remote_console status`） |

补充：

- 仓库默认配置**未启用 NVS 加密**（`sdkconfig.defaults*` 无 `CONFIG_NVS_ENCRYPTION` 相关项）；凭据以明文存放在 NVS 分区，物理读取 flash 即可获得。
- `show config` 对 STA/AP 密码的遮蔽仅在「输出被远程控制台捕获」时生效（`hide_pw = remote_console_is_capturing()`），**串口本地仍打印明文**。
- `ent_username`/`ent_identity`（EAP 身份）、`mqtt_user`、`vpn_pubkey`/`vpn_endpoint` 不在脱敏/排除名单内。

---

## 8. 逐键速查（按字母序，含分组与敏感标记）

| 键 | 分组 | 类型 | 敏感 |
|---|---|---|---|
| `acl_0`、`acl_1`、`acl_2`、`acl_3` | 防火墙 ACL | blob | ✗ |
| `ant_en` / `ant_gpio` / `ant_sel` | 系统/身份 | i32 | ✗ |
| `ap_authmode` / `ap_channel` / `ap_disabled` / `ap_dns` / `ap_hidden` / `ap_ip` / `ap_known_only` / `ap_mac` / `ap_nat` / `ap_ssid` | AP / DHCP / DNS | str,i32,blob | ✗ |
| `ap_passwd` | AP | str | ✓ |
| `cert_bundle` / `cstats_en` | 上行 WiFi / 系统 | i32 | ✗ |
| `dhcp_res` | DHCP | blob | ✗ |
| `eap_method` / `ent_identity` / `ent_username` | 上行 WiFi | str,i32 | ✗ |
| `gateway_addr` | 上行 WiFi（静态 IP） | str | ✗ |
| `hostname` | 系统/身份 | str | ✗ |
| `led_gpio` / `led_low` / `ls_gpio` | LED/OLED | i32 | ✗ |
| `log_level` | 系统/身份 | u8 | ✗ |
| `mac` | 系统/身份 | blob | ✗ |
| `mqtt_en` / `mqtt_intv` / `mqtt_uri` / `mqtt_user` | MQTT | str,i32 | ✗ |
| `mqtt_pass` | MQTT | str | ✓ |
| `no_time_chk` / `ssid` / `static_ip` / `subnet_mask` / `ttls_phase2` | 上行 WiFi | str,i32 | ✗ |
| `passwd` | 上行 WiFi | str | ✓ |
| `portmap_tab` | 端口映射 | blob | ✗ |
| `rc_bind` / `rc_enabled` / `rc_port` / `rc_timeout` | 远程控制台 | u8/u16/u32 | ✗ |
| `rc_hostkey` | 远程控制台 | blob | ✓ |
| `rf_switch` / `sta_band` / `tx_power` / `tz` / `wd_s` / `wifi_cc` | 系统/身份 / 上行 WiFi | str,i32 | ✗ |
| `sta_ttl` | TTL/DNS/MTU | i32 | ✗ |
| `syslog_en` / `syslog_port` / `syslog_srv` | 其他 | u8/u16/str | ✗ |
| `vpn_dns` / `vpn_enabled` / `vpn_endpoint` / `vpn_ip` / `vpn_ka` / `vpn_ks` / `vpn_mask` / `vpn_mtu` / `vpn_port` / `vpn_pubkey` / `vpn_rall` | VPN | str,i32 | ✗ |
| `vpn_privkey` / `vpn_psk` | VPN | str | ✓ |
| `web_bind` / `web_disabled` / `web_port` | Web | i32/str | ✗ |
| `web_password` | Web | str | ✓ |
| `oled_en` / `oled_sda` / `oled_scl` | LED/OLED | i32 | ✗ |

合计：**78 键**（13+12+8+2+1+4+2+13+0+4+5+5+6+3），**14 个分组**，**敏感 7 键**。

---

## 9. 说明书附录建议写法（基于以上事实）

1. 附录表格直接用第 2 节 14 张表；「默认值」一栏可把「键缺失时」简化为「出厂默认」。
2. 明确标注三处易误解：`eap_method` 仅保存未生效；PCAP 参数不持久化；MSS/PMTU 无独立键。
3. 配置备份一节必须写：「明文备份不含 7 项凭据，恢复后需重设密码/密钥；如需完整迁移请用加密备份」。
4. 恢复出厂一节写清两条途径（`factory_reset` 命令、长按 BOOT 5 秒，后者仅 WiFi 上行机型）以及「不影响固件与 OTA 分区」。
5. 安全提示：默认未启用 NVS 加密；串口 `show config` 会打印密码；URL 查询串日志可能泄露密码/私钥到串口与 syslog。
