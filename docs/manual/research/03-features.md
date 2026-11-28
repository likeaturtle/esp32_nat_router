# 网络功能实现与限制（产品说明书调研笔记 03）

> **代码基线**：`master` @ `a4ad86e`，`PROJECT_VER` 2.5.0，ESP-IDF 5.5.x（另配置了 C3/C5/C6/S3、WT32-ETH01、ESP32-POE-ISO 变体）。
> **方法**：只读静态阅读源码与仓库内 `sdkconfig`/`sdkconfig.defaults`，未编译、未烧录；运行期数值为代码推导值。
> **约定**：`默认` = 无对应 NVS 键时首次启动的行为；`未明确` = 代码未给出明确实现或取值；所有配置存 NVS 命名空间 `esp32_nat`，键长 ≤15 字符。
> **统一说明**：以下"代价"均为代码可推导的静态/动态开销；所有可选功能在关闭时基本不占 RAM（热路径用标志位短路），这是本项目的核心设计约束。

---

## 0. 一页速览

| 功能 | 默认开关 | 关键默认值 | 上限/资源 | 主要 NVS 键 |
|---|---|---|---|---|
| AP / DHCP / NAT | 开 | AP `192.168.4.1/24`，池 `.2–.101`，租期 7200 s | 客户端 5（C3/C5）/ 8；池 100；NAPT 表 512 | `ap_ip` `ap_nat` |
| TTL 改写 | 关 | 0 = 不改写 | 1–255（下行需 ≥2） | `sta_ttl` |
| MSS 钳制 | 关 | 0 = 关；VPN 时 `MTU-40` | 随 `vpn_mtu` | 无（由 VPN 派生） |
| Path MTU（ICMP Frag Needed） | 关 | 0 = 关；VPN 时 = `vpn_mtu` | 1280–1420 | 无（由 VPN 派生） |
| 每客户端统计 | 关 | 关闭 | 5/8 个槽位 | `cstats_en` |
| DHCP 保留地址 | 空表 | 无保留 | 7（C3/C5）/ 10 条 | `dhcp_res` |
| 端口转发 | 空表 | 空 | 32 条 | `portmap_tab` |
| 防火墙 ACL | 空表（全放行） | 无规则 | 4 方向 × 16 条 | `acl_0`…`acl_3` |
| 抓包 PCAP | 关 | 模式 off，snaplen 64/96 | 环形 16/32 KB；snaplen 64–1600 | 无（不持久化） |
| WireGuard VPN | 关 | 端口 51820，MTU 1420，kill switch 开，route-all 开 | 单 Peer，MTU 1280–1420 | `vpn_*`（13 个键） |
| WPA2-Enterprise | 关（普通 PSK） | 无用户名 | 4 种 EAP 选择项 | `ent_*` `eap_method` 等 |
| MQTT HA | 关（编译期开） | 30 s 发布 | 缓冲 1024 B；5–3600 s | `mqtt_*` |
| SSH 远程控制台 | 关 | 端口 22，仅 AP，空闲 300 s | 单会话 | `rc_*` |
| syslog | 关 | UDP 514 | 队列 16 条 × 256 B | `syslog_*` |
| mDNS | 开（C5 无此组件） | `esp32-nat-router.local` | — | `hostname` |
| 天线切换 | 关 | GPIO −1 | 两路 GPIO | `ant_gpio` `ant_en` `ant_sel` |
| 静态 IP 上行 | 关（DHCP） | 空 = DHCP | 需三项齐全 | `static_ip` `subnet_mask` `gateway_addr` |

---

## 1. NAT / 路由基本行为

**作用**：把 AP 侧客户端作为独立 L3 网段接入上游（WiFi STA 或以太网），由 lwIP 做 IPv4 转发并用 NAPT 做地址/端口转换；上游可以是公司 WiFi（含 WPA2-Enterprise）或 LAN8720 以太网。这是本固件的核心功能，其余功能都挂在这条转发路径上。

### 1.1 接口与地址

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| AP IP | `192.168.4.1`（`DEFAULT_AP_IP`） | 任意 IPv4；**掩码固定 `255.255.255.0`，不可配** | `ap_ip` | 无 | 改变 /24 会**清空** DHCP 保留与端口映射（`set_ap_ip` 显式执行） |
| AP SSID / 密码 | `ESP32_NAT_Router` / 空 | 密码 <8 字符时 AP 为**开放网络** | `ap_ssid` `ap_passwd` | 无 | 与 WPA2-Enterprise 无关（那是上行） |
| AP 认证模式 | 0 = WPA2/WPA3 混合 | 0 混合 / 1 仅 WPA2 / 2 仅 WPA3 | `ap_authmode` | 无 | — |
| AP 最大客户端 | 8（C3/C5 为 5） | `AP_MAX_CONNECTIONS`，每客户端约 5 KB RAM | 无 | 编译期常量，决定 DHCP 保留/统计槽上限 | 直接限制所有"每客户端"功能的上限 |
| AP 隐藏 / 仅已知客户端 | 关 / 关 | 0/1 | `ap_hidden` `ap_known_only` | 无 | 仅已知 = 无保留的 MAC 在关联时被 deauth |
| AP 禁用 / NAT 开关 | 关 / 开 | 0/1 | `ap_disabled` `ap_nat` | 无 | `ap_nat=0` 为"路由模式"：仍做 IP 转发但**不做 NAPT**，上游需有回程路由 |
| 上游类型 | 编译期选择 | WiFi STA 或 ETH（LAN8720），二选一 | 编译期 `CONFIG_*_UPLINK` | — | WPA2-Enterprise、扫描、5GHz 仅 WiFi 上行变体 |
| 静态 IP 上行 | DHCP | 见 §12.4 | `static_ip` `subnet_mask` `gateway_addr` | 无 | 静态 IP 时 DNS 回退 8.8.8.8 |

- **NAPT**：`ip_napt_enable(my_ap_ip, 1)` 在 `app_main` 与每次 AP 启动、每次上行 GOT_IP 时重复执行（防止 AP 重启/换信道后 NAT 丢失）。lwIP NAPT 表 **512 项**（IDF 默认 `IP_NAPT_MAX`）。
- **L3 转发**：`CONFIG_LWIP_IP_FORWARD=y`；IPv4 可转发，**IPv6 未启用转发**（`CONFIG_LWIP_IPV6_FORWARD` 未开），AP 侧没有 RA/DHCPv6，故客户端 IPv6 不能上网。
- 代码注释明确：NAPT 未分配表之前 `ip_portmap_add()` 是静默 no-op，因此所有恢复流程都是"先 `delete_portmap_tab()` 再 `apply_portmap_tab()`"。

### 1.2 DHCP 服务器（`components/dhcpserver`，自定义实现，链接期 `--wrap` 替换 IDF 同名函数）

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 地址池 | 由 AP IP 推导：`192.168.4.1` → **`.2–.101`（100 个）** | 最多 **100**（`DHCPS_MAX_LEASE=0x64`）；取 AP IP 两侧较大的一侧，再截断到 100 | 无（计算值） | 无 | 改 AP IP 后池范围随之变化 |
| 租期 | **7200 s（2 h）** | `DHCPS_LEASE_TIME_DEF=120` × `CONFIG_LWIP_DHCPS_LEASE_UNIT=60` | 无 | 无 | 无 CLI/UI 可改（未明确是否支持） |
| 网关选项 | AP IP（option 3） | — | 无 | 无 | — |
| DNS 选项 | 下发 1 个 DNS（主），见 §1.3 | 仅 `DNS_TYPE_MAIN`；备用 DNS 从未设置 | 无 | 无 | VPN/手动 DNS 会覆盖 |
| DHCP MTU 选项 | **固定 1500**（option 26 硬编码 `0x05dc`） | 不随后端路径或 VPN MTU 变化 | 无 | 无 | VPN 低 MTU 时靠 MSS 钳制/PMTU 兜底，客户端仍认为 MTU=1500 |
| Hostname 捕获 | 记录 option 12（≤31 字符，非 RFC1123 字符替换为 `_`） | `DHCPS_MAX_HOSTNAME_LEN=32` | 无（租约表内） | 每租约约 64 B（含链表节点） | 客户端列表显示名；保留名优先于 DHCP hostname |
| 租约上限 | — | `CONFIG_LWIP_DHCPS_MAX_STATION_NUM=16` | 无 | — | 实际受 AP 最大客户端（5/8）限制更紧 |
| 保留地址 / 黑名单 | 空 | 见 §3 | `dhcp_res` | 每条 48 B | 供 DHCP 分配与关联准入使用 |

### 1.3 DNS 下发与上游 DNS

**作用**：把 DNS 服务器地址通过 DHCP 下发给 AP 客户端；路由器本身不做 DNS 代理（除"未配置上游"时的强制门户 DNS），客户端查询经 NAT 直接发往该地址。

优先级（`effective_ap_dns()`）：

1. `vpn_enabled && vpn_dns` 非空 → VPN DNS
2. `ap_dns` 非空 → 手动覆盖（`set_ap_dns`，空串 = 清除）
3. 上游 DHCP 提供的 DNS：每次上行 GOT_IP 时把 STA/ETH 的 DNS 复制给 AP
4. 兜底：静态 IP 时路由器**自身**的 DNS 设为 `ap_dns` 或 **8.8.8.8**；而 AP DHCP 在拿到上游地址之前先下发 **1.1.1.1**；WiFi 上行但**未配置 SSID** → 指向 AP 自身（`my_ap_ip`）

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 手动 DNS | 空（跟随上游） | 任意 IPv4 字符串 | `ap_dns` | 无 | 优先于上游 DNS，低于 VPN DNS |
| VPN DNS | 空 | 任意 IPv4 字符串 | `vpn_dns` | 无 | 仅在 `vpn_enabled` 时生效；只影响 AP 客户端，不影响路由器自身解析 |
| 强制门户 DNS | 仅在"无上游 WiFi"或 ETH"未设密码"时启动 | UDP/53，所有 A 查询应答 AP IP（TTL 60） | 无 | 任务栈 4096 B + 512 B 栈缓冲 | 与 Web 强制门户 302 跳转配合 |

> 注意：没有 DNS 转发/缓存；也没有 DoH/DoT。

### 1.4 TTL 改写（`netif_hooks.c`）

**作用**：伪装/规避上游对 TTL 的检测（如手机热点 tethering 检测），把经过路由器的 IPv4 报文 TTL 固定为指定值并增量修正 IP 校验和（RFC 1624）。

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 固定 TTL | **0 = 关闭** | 0–255；1 只作用于上行 | `sta_ttl` | 每包一次头检查（关闭时 1 次分支） | 仅 IPv4；非 IPv4（ARP/IPv6）不改 |
| 上行方向 | 随开关 | >0 生效，在 uplink `linkoutput` 处、**PCAP 之前**改写 | — | — | 出 wire 的 TTL 恰为设定值 |
| 下行方向 | 随开关 | **>1 才生效**（避免 TTL=1 让所有转发包过期），在 uplink `input` 处、PCAP **之后**、`ip4_forward` 之前改写 | — | — | 客户端最终看到 TTL = 设定值 − 1（转发时再减 1） |

### 1.5 MSS 钳制与 Path MTU（仅 AP 侧，主要服务于 VPN）

**作用**：避免 AP 客户端发出超过隧道/路径承载能力的 TCP 段（MSS）和 DF 大包（PMTU），解决 VPN 场景下的"能 ping 不能开网页"。

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| MSS 钳制 | **0 = 关闭** | 由 `vpn_mtu − 40` 派生，默认 VPN 开启后 = **1380** | 无（无 CLI/UI，`show config` 只读显示） | 仅 TCP SYN/SYN-ACK 且含 MSS 选项时改写；增量校验和 | 只改小不改大；已建立连接不受影响；AP 输入/输出两个方向都做 |
| Path MTU | **0 = 关闭** | 由 `vpn_mtu` 派生，默认 VPN 开启后 = **1420** | 无 | 每个超限 DF 包**新建 pbuf 回 ICMP**（无速率限制） | 只对 AP 输入方向、DF=1 且非分片、非 ICMP 的 IPv4；源地址用 AP IP，TTL=64 |
| 隧道 netif MTU | — | 连接时设为 `vpn_mtu`（1280–1420） | `vpn_mtu` | — | 使 lwIP 在加密前分片非 DF 的内层报文 |

> 结论：MSS/PMTU 没有独立开关或 NVS 键，**只能随 VPN 启用**而生效；VPN 断开时二者被清零。DHCP 仍通告 MTU=1500。

### 1.6 L2→L3 转发

| 项目 | 取值 | 说明 |
|---|---|---|
| `CONFIG_LWIP_L2_TO_L3_COPY` | **y** | WiFi 驱动的 L2 帧在转发前复制为 L3 pbuf（这也是吞吐上限约 5–15 Mbps、每客户端约 5 KB RAM 的原因之一） |
| `CONFIG_LWIP_IP_FORWARD` | y | IPv4 转发 |
| `CONFIG_LWIP_IPV4_NAPT` | y | NAPT（含 portmap 表 32 项） |
| `CONFIG_LWIP_IPV6_FORWARD` | **未设置** | IPv6 不转发 |
| 路由模型 | 无静态路由表 | lwIP 按目的网段选接口，否则走 `netif_default`；`show routes` 只是快照，不能配置路由 |
| 广播/组播/ARP | 不跨接口转发 | AP 与上游是两个独立广播域；AP 内客户端互访由 WiFi AP 自身 L2 交换完成 |

### 1.7 与其它功能的相互影响（本节相关）

- ACL、PCAP、kill switch、统计全部挂在同一对 `netif->input`/`linkoutput` 钩子上，**顺序**决定语义：
  - 上游输入：ACL(`to_esp`) → PCAP → 下行 TTL → 计数 → lwIP 转发
  - 上游输出：ACL(`from_esp`) → 上行 TTL → PCAP → 计数 → 发送
  - AP 输入：ACL(`to_ap`) → VPN kill switch → PMTU → MSS 钳制 → 客户端统计(RX) → PCAP → 转发
  - AP 输出：ACL(`from_ap`) → MSS 钳制 → 客户端统计(TX) → PCAP → 发送
- 钩子函数带 `IRAM_ATTR` 且 `netif_hooks.c` 单独 `-O2`（其余 main 文件 `-Os`）；关闭的功能只剩一次标志判断。
- 修改 AP IP 的 /24 会联动清空 DHPC 保留与端口映射；AP 重启（如 5GHz 频段扫描导致换信道）会重新加 NAT 与端口映射。
- `ap_nat=0` 的路由模式下，端口映射不会被应用（NAPT 未启用）。

---

## 2. 每客户端统计与在线检测（`client_stats`）

**作用**：在 AP 输入/输出钩子上按源/目的 MAC 累加每个客户端的字节数与包数，供 Web、`show status`、MQTT 使用；"在线"由 WiFi 事件维护。

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 统计开关 | **关** | 0/1（`client_stats enable/disable`） | `cstats_en` | 关闭时每包一次 bool 判断 | 关闭时不再更新计数，MQTT 中各客户端数值为 0 或上次启用时的旧值 |
| 槽位上限 | — | `CLIENT_STATS_MAX = AP_MAX_CONNECTIONS`：**5（C3/C5）/ 8** | — | 每槽 32 B，静态共 160/256 B | 与 AP 最大客户端一致 |
| 计数内容 | — | 每客户端 `bytes_sent/bytes_received`（uint64）、`packets_sent/received`（uint32） | 无（RAM，重启清零） | 每包按 MAC 线性查找 ≤8 槽 | 统计在 ACL 之后、PCAP 之前累加 |
| 在线检测 | — | `connected` 标志，由 `WIFI_EVENT_AP_STACONNECTED/STADISCONNECTED` 置位/清零 | 无 | 无 | **无主动探测/超时**；仅关联事件 |
| 断线保留 | — | 断开后槽位保留（`connected=0`），重连不清零计数；新客户端优先复用"未使用"槽，其次复用"已断开"槽 | — | — | 计数只在重启时清零（`client_stats_reset_all()` 已实现但**无任何调用入口/CLI**） |
| 刷新周期 | — | **无周期刷新**；热路径实时累加，读取时快照（Web 按请求渲染、`show status` 即读、MQTT 每 30 s 发布） | — | 无 | 统计开启前已连接的客户端**没有槽位**，需重连后才开始统计 |

---

## 3. DHCP 保留地址（`main/dhcp_manager.c`）

**作用**：按 MAC 固定分配 IP（可带设备名），或把 MAC 加入黑名单（IP 记为 0）拒绝其接入。

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 条目上限 | 空表 | `MAX_DHCP_RESERVATIONS = AP_MAX_CONNECTIONS + 2`：**7（C3/C5）/ 10** | `dhcp_res`（blob，48 B/条 × 上限） | 静态 336/480 B | 与 AP 客户端上限绑定 |
| MAC 格式 | — | 6 字节；CLI 接受 `AA:BB:CC:DD:EE:FF` 或 `AA-BB-CC-DD-EE-FF`（大小写均可） | — | — | 与 ACL 设备名、MQTT 实体名共用同一张表 |
| 设备名 | 空 | ≤31 字符（缓冲 32） | 同上 blob | — | 显示优先级：保留名 > DHCP hostname |
| IP 约束 | — | 必须与 AP 同 /24（CLI 与 Web 均校验）；**可不在地址池内**，DHCP 仍强制分配 | — | — | 改 AP /24 时全部保留被清空 |
| 黑名单（block） | — | IP=0；客户端关联时被 `esp_wifi_deauth_sta()` 立即踢下线 | — | — | 与 `ap_known_only` 互补（后者拦所有无保留 MAC） |
| 生效方式 | — | 每次 DHCP 请求/续租时查表；**无需重启** | — | 每次请求线性查 ≤10 条 | 已建立租约的迁移行为未明确 |
| 保存 | — | 每次增删改立即写 NVS blob（长度不符则视为无效，不加载） | — | 一次 NVS 写 | — |

---

## 4. 端口转发（`main/portmap.c` / lwIP `ip_portmap_*`）

**作用**：把发往"上行 IP:外部端口"或"VPN 隧道 IP:外部端口"的连接做 DNAT 到 AP 内某设备。

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 条目上限 | 空 | **32**（`IP_PORTMAP_MAX`，IDF 默认） | `portmap_tab`（blob，12 B/条 = 384 B） | 静态 384 B | 占用 lwIP NAPT portmap 表 |
| 协议 | — | 仅 **TCP / UDP**（协议号 6/17） | 同上 | — | 不支持其他 IP 协议 |
| 端口 | — | 单个外部端口 → 单个内部端口；**不支持端口范围**；外部端口同协议内不可重复（含跨接口） | — | — | CLI/Web 的 `int` 参数未做 1–65535 校验，转 `uint16` 可能截断 |
| 内部地址 | — | 必须是 AP /24 内地址；可写设备名（解析为保留 IP） | — | — | 依赖 DHCP 保留设备名解析 |
| 绑定接口 | 0 = 上行（STA/ETH） | 0=上行 / 1=VPN；上行为空时用 `my_ip`，VPN 用隧道 IP | 条目内 `iface` 字段 | — | 绑定 IP 未知时**跳过**，GOT_IP / VPN 连上后重新应用 |
| 删除 | — | 按 `(协议, 外部端口)` 删除，`iface` 不参与匹配 | — | — | — |
| 可达性 | — | 外部端口绑定在上行 IP 上，因此**只对上游侧可达**；能否从公网访问取决于上游路由器/运营商 | — | — | 与 NAT 模式耦合：`ap_nat=0` 时不下发 |

---

## 5. 防火墙 ACL（`components/acl`）

**作用**：在四个方向上按"协议/源 IP/目的 IP/端口"匹配报文，执行放行或丢弃；可选 MONITOR 标志把命中报文送入 PCAP。**方向不是规则字段，而是由 4 张独立规则表体现**。

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 规则表 | 全空 = 全放行 | 4 张表：`to_esp`（外网→ESP）、`from_esp`（ESP→外网）、`to_ap`（客户端→ESP）、`from_ap`（ESP→客户端） | `acl_0`…`acl_3`（blob，每表 16×32 B） | 静态 4×512 B = 2 KB + 统计 | 规则加载后重置 hit_count |
| 规则数上限 | 0 | **每方向 16 条**（`MAX_ACL_ENTRIES`），共 64 条 | 同上 | — | 满表时添加失败 |
| 动作 | — | `allow` / `deny`，可加 `+monitor`（`ACL_MONITOR=0x02`） | — | — | MONITOR 不改变转发，只影响 PCAP |
| 匹配字段 | — | 协议：`IP`(0,任意)/`ICMP`(1)/`TCP`(6)/`UDP`(17)；源/目的 IP + 掩码（CIDR、`any`、或 DHCP 保留设备名→/32）；源/目的端口（仅 TCP/UDP，0=任意） | — | — | 端口条件对 ICMP/其他协议永不命中 |
| 匹配策略 | **无匹配 = 放行** | 按表内顺序**首条匹配生效**；默认允许，需要在表尾加 `deny any` 才能形成默认拒绝 | — | — | 规则顺序即优先级 |
| 计数/日志 | — | 每条规则 `hit_count`；每表 `allowed/denied/nomatch` 统计；deny 日志按表**限速 1 条 / 0.5 s** | 无（RAM） | 日志走 ESP_LOGW（也会被 syslog 转发） | 统计可 `clear_stats` 清零 |
| 协议栈范围 | — | **仅 IPv4**；ARP/IPv6/非 IPv4 一律放行（返回 `ACL_NO_MATCH`） | — | — | 不能用于 IPv6 过滤 |
| 热路径代价 | — | 空表只要一次无锁计数判断；有规则时**每包取 ACL 互斥锁**并解析以太网/IP/TCP/UDP 头 | — | 有规则时是明显性能项（官方提示 ACL 会引入延迟） | 先于 kill switch/PCAP/统计执行，deny 直接释放 pbuf |
| 状态 | — | **无状态**（逐包判断，不跟踪连接） | — | — | 无法表达"仅允许已建立连接" | 

---

## 6. 抓包 PCAP（`components/pcap_capture`）

**作用**：在 AP 钩子上复制报文到环形缓冲，通过 TCP 19000 端口以标准 PCAP 流推送给 Wireshark 等客户端。

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| TCP 端口 | **19000（固定）** | 不可配置；监听 `INADDR_ANY`，**无认证** | 无 | — | 任何可达接口上的人都能连；建议配合 ACL |
| 抓包模式 | **off** | `off` / `acl`（仅 MONITOR 命中包，任意被钩接口）/ `promisc`（仅 AP 客户端流量，不含 STA） | **不持久化**，重启回 off | 关闭时每包 1 次判断 | `acl` 模式与 ACL 规则联动 |
| 缓冲 | 连接后才分配 | 环形 **16 KB（C3/C5）/ 32 KB（其他）**；session 结束即释放 | 无 | 16/32 KB 动态堆 | 无客户端连接时不分配、不抓包 |
| snaplen | 默认 **64 B（C3/C5）/ 96 B（其他）** | 64–1600（`pcap snaplen <n>`） | 无（不持久化） | — | 越大越占带宽/缓冲 |
| 过滤条件 | — | 只有"模式 + ACL MONITOR 标志 + 是否有客户端"三种门控；**没有 BPF/端口/IP 过滤** | 无 | — | 想只看某客户端需在 Wireshark 侧过滤 |
| 文件格式 | — | 标准 PCAP（magic `a1b2c3d4`、DLT_EN10MB、每包 16 B 头）；时间戳 `gettimeofday()`，**未对时则时间为开机时长** | 无 | 每包 memcpy | 依赖 SNTP 同步才有正确的墙钟时间 |
| 性能影响 | — | 每个被捕获包：**1.6 KB 栈缓冲**（`pcap_packet_header_t + 1600`）+ `gettimeofday` + 环形锁 + memcpy；在 lwIP 热路径内完成；环形满/锁忙则丢包并计数 | 无 | 显著（尤其 promisc 全量抓包） | 服务任务栈 3072 B、优先级 5；发送缓冲 1 KB |
| 抓包位置 | — | AP 输入：MSS 钳制之后；AP 输出：同上；被 ACL 拒绝且带 MONITOR 的包在丢弃前抓 | — | — | 抓到的包是"改写后"的版本 |

---

## 7. WireGuard VPN（`main/vpn_manager.c`，组件 `esp_wireguard`）

**作用**：路由器作为 **WireGuard 客户端**（单 Peer，无服务端/监听模式）把上游流量送进隧道，可全局路由或分流；AP 客户端无需装客户端。基于 `esp_wireguard_idf_5.5.x`。

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 启用 | **关** | 0/1 | `vpn_enabled` | 关闭时几乎零代价 | 开启后连接需先等 SNTP |
| 角色 | — | **仅客户端**，单 Peer；无服务端、无多 Peer | — | — | 不能给外部设备当 WG 服务器 |
| 私钥/公钥/PSK | 空 | base64 字符串；PSK 可选 | `vpn_privkey` `vpn_pubkey` `vpn_psk` | 字符串常驻 RAM | 缺私钥/公钥/Endpoint/Address 时连接报错 |
| Endpoint / 端口 | 空 / **51820** | 主机名或 IP + UDP 端口 | `vpn_endpoint` `vpn_port` | — | 主机名由 lwIP DNS 解析 |
| 隧道地址/掩码 | 空 / `255.255.255.0` | IPv4；掩码默认 /24 | `vpn_ip` `vpn_mask` | — | 用于隧道 netif 地址与 kill switch 的"VPN 子网" |
| PersistentKeepalive | **0（关）** | 秒（int，未限定范围） | `vpn_ka` | 定时小包 | 无 NAT 保活需求时可关 |
| MTU | **1420** | **1280–1420**（`VPN_MTU_MIN/MAX`；代码加载时钳制） | `vpn_mtu` | 隧道 netif MTU 同步设置 | 同时决定 `ap_mss_clamp = MTU−40`、`ap_pmtu = MTU` |
| 路由模式 | **route-all（全局）** | 1=全流量走 VPN；0=分流（只有 VPN 子网走隧道） | `vpn_rall` | — | 修改 lwIP 默认路由；上行 GOT_IP/续租后需重设默认路由（代码已处理） |
| Kill switch | **开** | 0/1 | `vpn_ks` | 每包 1 次判断（仅 AP 输入方向） | 见下方规则 |
| DNS | 空 | IPv4 | `vpn_dns` | — | 非空且 VPN 启用时覆盖下发给 AP 客户端的 DNS |
| 导入配置 | — | Web `/api/vpn-import`（POST，≤4096 B，成功后 3 s 自动重启）或 CLI `set_vpn` 逐字段 | 映射到上述 `vpn_*` | 解析时 `strdup` 文本 | 解析器只取第一个 IPv4 `Address`、第一个 `DNS`；`AllowedIPs` **只判断是否含 `0.0.0.0/0`** 来开关 route-all，不作实际路由表 |
| 连接时序 | — | 上行 GOT_IP 触发；先等 SNTP 墙钟（最多 **30 s**，超时仍继续）；连接任务栈 4096 B；并发连接有 pending 保护 | 无 | 连接期间 4 KB 任务 | WireGuard 需要 TAI64N 时间戳，因此依赖 SNTP（pool.ntp.org / time.nist.gov / time.google.com） |
| 状态查询 | — | `show vpn`、Web `/vpn`、`vpn_is_connected()`（`esp_wireguardif_peer_is_up`）：`peer up` / `handshake pending` / `disconnected` | 无 | — | 状态由 Peer 握手判断，非隧道 ping |

**Kill switch 规则（AP 输入方向）**：`vpn_enabled && vpn_killswitch && !vpn_is_connected()` 时，
- route-all：目的地址**不在 AP 子网**的 IPv4 报文全部丢弃（阻止泄漏到上游）；
- 分流：仅丢弃目的地址落在 **VPN 子网**（`vpn_ip & vpn_mask`）的报文，其余仍走直连。

**限制与相互影响**：
- 只拦 AP→ESP 方向的客户端流量；路由器自身出站、非 IPv4（ARP/IPv6）不受拦截（IPv6 本就未转发）。
- VPN 连上后会重设默认路由（`esp_wireguard_set_default`）；`esp_netif` 在上行 GOT_IP 时会覆盖默认路由，故代码在 GOT_IP 时重新断言（`vpn_reassert_default_route`），否则 route-all 会静默漏流量。
- VPN 连上时设置 MSS/PMTU，断开时清零；同时重算端口映射（VPN 绑定条目按隧道 IP 生效）。
- 上行断线（STA 断开/ETH link down）会立即 `vpn_disconnect()`。
- 导入的 `AllowedIPs` 不构成路由表：分流模式只能"VPN 子网直连隧道"，不能表达多网段策略路由。

---

## 8. WPA2-Enterprise（仅 WiFi 上行变体）

**作用**：让路由器作为 EAP 客户端接入企业 WiFi（PEAP/TTLS/TLS + 用户名密码），再以普通 WPA2-PSK 的 AP 对外提供网络。

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 启用条件 | 关（普通 PSK） | STA 配置里 `ent_username` 非空即启用企业模式 | `ent_username` | — | 与普通 PSK 密码共用 `passwd` 字段 |
| 用户名 / 身份 | 空 / 空 | 任意字符串；身份（outer identity）为空时用用户名 | `ent_username` `ent_identity` | — | `show config` 可显示 |
| 密码 | 空 | 任意字符串（即企业密码，与 PSK 共用） | `passwd` | — | 远程控制台会话期间显示为 `***` |
| EAP 方法选择项 | 0 = Auto | 0 Auto / 1 PEAP / 2 TTLS / 3 TLS（CLI `-e`，Web 下拉） | `eap_method` | — | **该值只保存/显示，代码未调用 `esp_eap_client_set_eap_method()`，实际方法由 IDF 客户端自动协商**（限制） |
| TTLS Phase2 | 0 = MSCHAPv2 | 0 MSCHAPv2 / 1 MSCHAP / 2 PAP / 3 CHAP | `ttls_phase2` | — | 仅 TTLS 生效，调用 `esp_eap_client_set_ttls_phase2_method()` |
| CA 证书 | 关 | 只有"使用默认 CA 证书包"开关（`CONFIG_MBEDTLS_CERTIFICATE_BUNDLE`）；**无自定义 CA 上传/配置** | `cert_bundle` | 证书包占 flash | 不勾选时未配置 CA，服务器证书校验行为由 IDF/mbedTLS 默认决定（未明确） |
| 时间校验 | 校验 | 可跳过证书有效期检查（设备无 RTC/未对时会用到） | `no_time_chk` | — | 与 SNTP 对时相关 |
| 客户端证书 | — | **未提供**：EAP-TLS 只有用户名/密码路径，无 client cert/key 配置 | — | — | 需双向证书的 EAP-TLS 未明确可用 |

---

## 9. MQTT Home Assistant（`components/mqtt_ha`）

**作用**：把路由器遥测、每客户端统计发布到 MQTT broker，并通过 HA Discovery 自动生成实体；同时订阅命令主题做远程开关。

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 编译期 | **开**（Kconfig `MQTT_HOMEASSISTANT=y`，约 +58 KB flash） | C3/C5 可关以省 flash | — | +58 KB flash | 关闭后无相关代码/任务 |
| 运行期 | **关** | 需先 `mqtt broker <uri>` 再 `mqtt enable` | `mqtt_en` | 关闭时无 broker 连接、无任务 | 启用才分配缓冲/任务 |
| Broker URI | 空 | ≤127 字符 | `mqtt_uri` | — | `mqtts://` 等 scheme 交给 esp-mqtt；**代码未配置 TLS 证书/校验参数（未明确）** |
| 用户名/密码 | 空 | ≤63 字符 | `mqtt_user` `mqtt_pass` | — | — |
| 发布周期 | **30 s**（Kconfig 默认，可改） | 5–3600 s（`mqtt interval`） | `mqtt_intv` | 定时器 | 每客户端数据也按此周期快照 |
| 缓冲 | 1024 B（Kconfig） | `CONFIG_MQTT_HA_BUFFER_SIZE` | — | 收发各 1 KB | — |
| Keepalive / LWT | 60 s / `offline` 保留 QoS1 | 固定 | — | — | 掉线由 broker 侧 LWT 标记 |
| 自动重连 | 未自定义 | 依赖 esp-mqtt 默认自动重连策略 | — | — | 断线期间不发布 |

**主题**（前缀固定 `esp32_nat_router`，设备 ID = `esp32_nat_router_<AP MAC>`）：

| 主题 | 方向 | 内容 |
|---|---|---|
| `esp32_nat_router/state` | 发布（QoS0，retain） | JSON：`uplink`（ON/OFF）、`clients`、`bytes_tx`、`bytes_rx`、`free_heap`、`uptime`、`rssi`、`ssid`、`web_ui`、`remote_console`、`ap_enabled` |
| `esp32_nat_router/availability` | 发布（retain） | `online` / `offline`（LWT） |
| `esp32_nat_router/clients/<12位大写MAC>` | 发布 | 仅对**有 DHCP 保留**的客户端：`present`、`tx`、`rx`、`rssi` |
| `esp32_nat_router/command/restart` | 订阅（QoS1） | 任意消息 → 重启 |
| `esp32_nat_router/command/web_ui` | 订阅 | `ON`/`OFF` 写 `web_disabled` |
| `esp32_nat_router/command/remote_console` | 订阅 | `ON`/`OFF` 启停 SSH 控制台 |
| `esp32_nat_router/command/ap` | 订阅 | `ON`/`OFF` 启停 AP |

**HA Discovery**：每次连上 broker 后重新发布（`homeassistant/<component>/<device_id>/<entity>/config`，retain，QoS1）。路由器级实体：上行状态（connectivity）、客户端数、发送/接收字节（total_increasing）、空闲堆、运行时长、上行 RSSI、上行 SSID、重启按钮、Web UI 开关、远程控制台开关、AP 开关；每个 DHCP 保留额外 4 个实体（presence、TX、RX、RSSI）。`mqtt rediscover` 可手动重发。

**限制**：无断线消息补发/离线队列（LWT 只负责在 broker 侧标记 `offline`）；无 TLS 证书配置；每客户端实体只覆盖 DHCP 保留设备（临时客户端不出现在 HA）。

---

## 10. 远程控制台 SSH（`components/remote_console` + `ssh_transport.c`）

**作用**：把串口 CLI 通过自研的最小 SSH-2 服务（mbedTLS 实现）暴露到网络，认证口令 = 路由器 Web 密码。

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 启用 | **关** | `remote_console enable/disable` | `rc_enabled` | 关闭时无任务/无监听 | 可通过 MQTT 远程开关 |
| 端口 | **22** | 1–65535（改后需重启或 disable/enable 生效） | `rc_port` | — | 与 Web 密码共用 |
| 绑定接口 | **仅 AP**（`RC_BIND_AP`） | 位掩码 AP/STA/VPN，可组合；按连接本地 IP 过滤 | `rc_bind` | — | VPN 绑定要求隧道地址已存在 |
| 认证方式 | 密码 | **仅 password**（`ssh-userauth`），无公钥/键盘交互；未设路由器密码时**拒绝所有登录**并给 banner | — | 校验时 64 B 栈缓冲 | 与 Web 登录共享失败退避 |
| 失败退避 | — | 单连接 **3 次**失败断开；单连接最多 20 次 auth 请求；全局退避 1 s 起、每 3 次失败翻倍、上限 **30 s**、静默 15 min 重置；失败 3 次后再额外等待 | 无 | 每连接计数 | 与 Web 登录完全共享（防绕过） |
| 登录宽限 | 60 s | 握手 + 认证总时长 | 无 | — | 超时断开 |
| 空闲超时 | **300 s** | 0 = 不超时；任一命令/输入刷新 | `rc_timeout` | — | `kick` 可立即断开 |
| 并发 | **1 个会话** | 同一时刻仅一个连接；后续连接直接被关闭；每连接仅 1 个 shell 通道 | 无 | 任务栈 6144 B，每连接缓冲按需分配 | 会话期间命令的 printf 输出会被捕获缓冲截获并回显到 SSH |
| 加密算法 | — | kex `curve25519-sha256`（含 @libssh.org 别名，strict-kex）；hostkey `ecdsa-sha2-nistp256`（首次生成存 NVS `rc_hostkey`）；cipher `aes128/256-gcm@openssh.com`；无压缩 | `rc_hostkey` | 首次生成需较大栈，放专用任务里做 | 指纹可在 `remote_console status` 查看，便于首次连接核对 |
| 通道参数 | — | 行缓冲 256 B；通道窗口 8192 B；单包 ≤1024 B；输出捕获缓冲 10240 B/会话 | — | 捕获缓冲按会话 malloc | 捕获期间 `show config` 对密码打码 |
| 日志/审计 | — | `total_connections`、`failed_auths`、会话时长/空闲秒数（`remote_console status`） | 无 | — | — |

---

## 11. syslog（`components/syslog`）

**作用**：把 ESP_LOG 输出通过 UDP 转发到远程 syslog 服务器（RFC 3164 风格），用于集中日志。

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 启用 | **关** | `syslog enable <server> [port]` / `disable` | `syslog_en` | 关闭时 vprintf 钩子立即返回 | — |
| 目标 | 空 | 主机名或 IPv4，≤63 字符；域名在 GOT_IP 后解析，重连重新解析 | `syslog_srv` | 解析在独立任务 | 依赖上行在线（`ap_connect`） |
| 端口 | **514** | 1–65535 | `syslog_port` | — | UDP，无重传 |
| 级别 | 跟随全局日志级别 | 用 ESP_LOG 首字母映射：E→err(3)、W→warning(4)、I→info(6)、D/V→debug(7)、其他→notice(5)；facility = local0(16) | 无独立级别配置 | — | `log_level` 命令（NVS `log_level`）直接决定哪些日志会产生 |
| 缓冲 | — | 格式缓冲 2×256 B；**队列 16 条**；逐行（含换行）成包；忙/满即丢 | 无 | 队列约 4 KB + 2×256 B + 任务栈 3072 B | 队列/任务在 enable 时创建、disable 时销毁 |
| 报文格式 | — | `<priority>Mon dd hh:mm:ss <hostname> <message>`，剥离 ANSI 颜色，跳过"仅 tag"的半行 | 无 | 每条日志多一次 vsnprintf（仅启用时） | 未对时时用 `Jan  1 00:00:00` |
| 可用性 | — | 仅在上行已连接时发送；断开期间日志只走本地 | — | — | 与 SNTP/时区（`tz`）相关 |

---

## 12. 双频/5GHz、mDNS、天线、WiFi 重连、静态 IP 上行

### 12.1 5GHz（仅 ESP32-C5）

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 支持范围 | — | 仅 C5 定义 `WIFI_HAS_5GHZ=1`；C6/S3/C3/ESP32 为 2.4 GHz | 编译期 | — | C5 的 UI/CLI 才有频段选项 |
| STA 频段偏好 | **0 = auto** | 0 auto / 1 仅 2.4 GHz / 2 仅 5 GHz | `sta_band` | 连接时做一次阻塞定向扫描 + `malloc` AP 列表 | 偏好频段不可用时自动回退另一频段 |
| 实现 | — | 扫描目标 SSID，在偏好频段选 RSSI 最强的 BSSID，写入 STA 配置（`bssid_set`）后连接；每次重连重新扫描选择 | — | 扫描耗时/内存 | AP 与 STA 同信道（APSTA），扫描换信道会重启 AP，触发 NAPT 重加 |
| AP 侧频段 | — | **无独立频段/5GHz 开关**：WiFi 上行时 AP 信道 0 = 自动（APSTA 下通常与 STA 同信道，属 IDF 约束）；ETH 变体可固定 `ap_channel` 1–13（仅 2.4 GHz） | `ap_channel`（仅 ETH） | — | — |

### 12.2 mDNS

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 启用 | **开**（`espressif/mdns`，**C5 变体不编译**，为省 flash） | hostname 非空即启用；无独立开关 | `hostname`（默认 `esp32-nat-router`） | flash/RAM（组件） | 与 Web UI 端口联动 |
| 名称 | `esp32-nat-router.local` | hostname 校验：≤32 字符，仅字母/数字/连字符 | `hostname` | — | 同时作为 DHCP hostname（option 12） |
| 服务 | `_http._tcp` | 端口 = `web_port`（默认 80），仅 Web UI 启用时注册 | `web_port` | — | Web 禁用则不注册 HTTP 服务 |
| 解析行为 | — | 在哪个接口收到查询就用该接口 IP 应答（AP 侧答 AP IP，上游侧答上行 IP）；**不做跨接口反射/中继** | — | — | 上游看不到 AP 客户端服务，反之亦然 |

### 12.3 天线切换（RF switch）

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 控制引脚 | **−1 = 关闭**（不动任何引脚） | 任意可用输出 GPIO；可选 enable GPIO | `ant_gpio` `ant_en` | 无 | 未配置时不影响任何板子 |
| 选择值 | 0 = 板载 | 0 板载 / 1 外置；enable 引脚为**低有效**（使用期间拉低） | `ant_sel` | 无 | C5 提示 GPIO26；C6 提示 GPIO14 + enable GPIO3 |
| 旧键兼容 | — | C6 遗留 `rf_switch`（=1 映射到 14/3/外置） | `rf_switch`（C6） | — | 新 `ant_*` 键存在时优先 |
| 生效 | — | 立即生效并持久化；`off` 释放引脚回默认态 | — | 无 | — |

### 12.4 WiFi 漫游 / 重连（WiFi 上行）

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 重连退避 | 250 ms 起，逐次翻倍 | 上限 **16000 ms**；连接成功后复位 | 无 | 一次性 esp_timer | 扫描进行中会推迟重连，避免与扫描冲突 |
| 断线联动 | — | STA 断开 → 立即 `vpn_disconnect()`、`ap_connect=false` | — | — | VPN 断开后 MSS/PMTU 清零、端口映射重算 |
| 重连看门狗 | **关** | 0–65535 s；上游持续断开超时 → `esp_restart()` | `wd_s` | 每秒轮询 | WiFi 变体还要求已配置 SSID 才启用；ETH 变体只看超时值 |
| 漫游能力 | — | **无 802.11r/k/v、无 RSSI 门限漫游**；由 ESP-IDF 驱动默认行为决定，代码仅在连接前按频段挑 BSSID | — | — | 频段偏好的 BSSID 固定只作用于单次连接尝试 |
| 扫描命令 | — | `scan`（阻塞扫描，同时通过事件/页面展示）；扫描期间暂停重连 | — | 扫描时 WiFi 不稳定 | Web `/scan` 页面同源 |

### 12.5 静态 IP 上行

| 项目 | 默认 | 范围/上限 | NVS 键 | 代价 | 相互影响 |
|---|---|---|---|---|---|
| 启用 | DHCP | 三项**全部非空**才启用静态（WiFi 还要求 SSID 非空） | `static_ip` `subnet_mask` `gateway_addr` | 无 | — |
| 行为 | — | 停止 DHCP 客户端并直接设 IP；随后主动 `apply_portmap_tab()` | — | — | 端口映射在拿到固定 IP 后立即生效 |
| DNS | — | 无 DHCP 供 DNS：用 `ap_dns` 覆盖值，否则 **8.8.8.8** | `ap_dns` | — | 与 §1.3 的优先级一致（VPN DNS 仍最高） |
| CLI | — | `set_sta_static <ip> <mask> <gw>`；`set_sta_static dhcp` 清除三键 | — | — | 地址格式未校验（`esp_ip4addr_aton` 失败时行为未明确） |
| 适用上行 | — | WiFi STA 与 Ethernet 两种变体都支持 | — | — | `has_static_ip` 标志仅被赋值，未见其它读取点 |

---

## 13. 横向速查：默认关闭的功能与资源开销

| 功能 | 关闭时开销 | 打开后主要开销 | 是否持久化 |
|---|---|---|---|
| TTL 改写 | 1 次判断 | 每包头改写+校验和 | 是（`sta_ttl`） |
| 每客户端统计 | 1 次判断 | 每包按 MAC 查 ≤8 槽；256 B 静态 | 是（`cstats_en`） |
| ACL | 1 次无锁计数判断 | 有规则时每包互斥锁+头部解析；2 KB 静态 | 是（`acl_n`） |
| PCAP | 1 次判断 | 1.6 KB 栈 + 拷贝，仅在有客户端+非 off 时 | **否** |
| WireGuard | 几乎 0 | mbedTLS/隧道任务；MSS/PMTU 生效 | 是（`vpn_*`） |
| SSH 控制台 | 无任务 | 任务 6144 B + 会话缓冲 10 KB | 是（`rc_*`） |
| MQTT | 无任务 | 2 KB 缓冲 + esp-mqtt 任务（+58 KB flash 编译期） | 是（`mqtt_*`） |
| syslog | vprintf 钩子 1 次判断 | 约 4 KB 队列 + 任务 | 是（`syslog_*`） |
| mDNS | 组件常驻（C5 无） | 组件 RAM/flash | hostname 是 |
| 端口映射 / DHCP 保留 | 空表 | 384 B / 480 B 静态 | 是（blob） |

---

## 附录 A：NVS 键总表（命名空间 `esp32_nat`）

| 分类 | 键 | 类型 | 默认/说明 |
|---|---|---|---|
| AP | `ap_ip` `ap_ssid` `ap_passwd` `ap_dns` `ap_mac` `ap_authmode` `ap_hidden` `ap_known_only` `ap_disabled` `ap_nat` `ap_channel` | str/blob/int | `ap_ip=192.168.4.1`；`ap_channel` 仅 ETH 变体 |
| STA/ETH | `ssid` `passwd` `mac` `static_ip` `subnet_mask` `gateway_addr` `hostname` `wifi_cc` `tx_power` | str/blob/int | `hostname=esp32-nat-router`；`wifi_cc=01` |
| Enterprise | `ent_username` `ent_identity` `eap_method` `ttls_phase2` `cert_bundle` `no_time_chk` | str/int | 全 0/空 |
| 5GHz | `sta_band` | int | 0=auto（仅 C5） |
| 转发/路由 | `sta_ttl` `wd_s` `cstats_en` `ap_nat` | int | 均 0（`ap_nat` 默认 1） |
| 表 | `portmap_tab` `dhcp_res` `acl_0`…`acl_3` | blob | 空表 |
| VPN | `vpn_enabled` `vpn_privkey` `vpn_pubkey` `vpn_psk` `vpn_endpoint` `vpn_port` `vpn_ip` `vpn_mask` `vpn_dns` `vpn_ka` `vpn_mtu` `vpn_ks` `vpn_rall` | str/int | 端口 51820、MTU 1420、ks=1、rall=1 |
| SSH | `rc_enabled` `rc_port` `rc_bind` `rc_timeout` `rc_hostkey` | int/blob | 端口 22、仅 AP、300 s、关 |
| syslog | `syslog_en` `syslog_srv` `syslog_port` | int/str | 关、空、514 |
| MQTT | `mqtt_en` `mqtt_uri` `mqtt_user` `mqtt_pass` `mqtt_intv` | int/str | 关、空、30 s |
| 天线 | `ant_gpio` `ant_en` `ant_sel` `rf_switch`(C6 旧键) | int | −1/−1/0 |
| 其它 | `web_disabled` `web_port` `web_bind` `web_password` `log_level` `tz` `led_gpio` `led_low` `ls_gpio` | int/str | Web 开、80、AP+STA+VPN 绑定 |

> 所有键名满足 NVS 15 字符上限；配置导出会转储以上键（凭据类键在明文导出中排除，代码中有显式名单）。

---

## 附录 B：未明确 / 需要产品说明书谨慎表述的点

1. **MQTT TLS**：代码只在 URI 中接受 scheme，未设置 CA/证书/校验参数 → 是否校验证书、能否连自签名 broker，`未明确`。
2. **EAP 方法选择项**（`eap_method`）只持久化并在 UI/CLI 显示，未调用对应 IDF API → 实际协商方法不受该选择约束。
3. **EAP-TLS 客户端证书**：代码未提供任何 client cert/key 配置入口 → 双向证书场景 `未明确`。
4. **5GHz AP 频段**：未找到 AP 侧独立频段配置，推断随 STA（APSTA 同信道）/自动，`未明确`。
5. **DHCP 租期**：无 CLI/UI 配置入口，固定 7200 s；是否有隐藏的 option 设置路径 `未明确`。
6. **端口转发端口范围**：无 1–65535 校验，非法值会被 `uint16` 截断（代码行为，非文档承诺）。
7. **已生效 DHCP 租约在保留地址变更后的迁移行为**：`未明确`（下次请求才按新表分配）。
8. **漫游**：无 802.11r/k/v；重连退避与看门狗是代码事实，驱动内部漫游行为 `未明确`。
9. **PMTU ICMP 限速**：无速率限制，每个超限 DF 包都会回一个 ICMP（高流量下可能放大）。
10. **`vpn_ka`/`vpn_port` 的范围校验**：CLI 无显式范围校验，`未明确` 非法值行为。
11. **`has_static_ip`**：仅赋值未读取（可能是历史遗留）。

---

## 附录 C：主要代码依据索引

| 主题 | 位置 |
|---|---|
| 热路径、钩子顺序、TTL/MSS/PMTU/kill switch/统计/PCAP 调用 | `main/netif_hooks.c`（TTL 138–170；钩子 173–280、524–672；MSS 380–432；PMTU 437–521；kill switch 548–571） |
| 上限宏 | `include/router_config.h:24-29`（AP_MAX_CONNECTIONS）、`include/client_stats.h:12`、`include/dhcp_reservations.h:16`、`components/acl/include/acl.h:34`；IDF `lwip_napt.h`（`IP_NAPT_MAX=512`、`IP_PORTMAP_MAX=32`） |
| NAT/AP/DHCP/DNS/静态 IP/mDNS | `main/esp32_nat_router.c`（NAPT 710–713/747–756/1649–1661；DNS 优先级 154–159；GOT_IP 697–746；eth_init 862–993；wifi_init 995–1157；默认值加载 1339–1602；mDNS 1675–1697） |
| DHCP 服务器定制 | `components/dhcpserver/dhcpserver.c`（池 1374–1420；保留 1126–1170；DNS/MTU 选项 455–500；租约枚举 1726–1751） |
| 保留地址 / 端口映射 | `main/dhcp_manager.c`（69–95、110–215）、`main/portmap.c`（23–163）、`components/cmd_router/cmd_router.c`（portmap 1361–1478） |
| ACL | `components/acl/acl.c`（240–407 匹配；155–198 添加；30 日志限速）、`acl_nvs.c`（36–66 键） |
| PCAP | `components/pcap_capture/pcap_capture.c`（26–37 参数；252–312 抓包；396–404 snaplen）、`pcap_ringbuf.c`（131–172 写） |
| VPN | `main/vpn_manager.c`（40–122 连接；124–160 断开/重断言；170–231 SNTP）、`include/vpn_config.h`（18–20 MTU 范围）、`cmd_router.c:340-430`（.conf 导入） |
| 客户端统计 | `main/netif_hooks.c:55-134`、`esp32_nat_router.c:480-530/757-815`（事件） |
| SSH | `components/remote_console/remote_console.c`（40–61 参数；599–643 退避；1156–1240 accept；918–935 空闲超时）、`ssh_transport.h:5-11`（算法） |
| syslog | `components/syslog/syslog_client.c`（47–70 参数；222–320 vprintf 钩子；363–420 DNS/连接） |
| MQTT | `components/mqtt_ha/mqtt_ha.c`（38–52 键/主题；149–411 discovery；429–519 状态；589–650 start） |
| 构建开关 | `main/Kconfig.projbuild`、`sdkconfig.defaults`（`CONFIG_LWIP_L2_TO_L3_COPY`、`IP_FORWARD`、`IPV4_NAPT`、`DHCPS_*`） |
