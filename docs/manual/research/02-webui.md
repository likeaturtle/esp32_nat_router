# 02 · Web 配置界面调研笔记

> 用途：编写中文产品说明书的素材底稿。全部结论来自只读代码走查（未编译、未烧录）。
> 代码基线：`master` @ `a4ad86e`（2026-11-28），ESP-IDF 5.5.x。
> 取证范围：`components/http_server/`（`http_server.c`、`pages/page_*.h`、`theme.h`、`theme.css`/`theme_css.h`、`i18n/`、`THEME.md`）、`include/web_password.h`、`include/wifi_config.h`、`components/cmd_router`（NVS 访问、密码哈希/退避）、`components/remote_console`（SSH 共享锁定）、`components/pcap_capture`、`components/mqtt_ha`、`main/esp32_nat_router.c`（启动 Web/OTA 回滚）。
> 标注约定：**未明确** = 代码中找不到依据；**需实测** = 仅静态分析推断，本笔记不下确定结论。

---

## 1. 页面清单与实际路由

### 1.1 路由总表

`start_webserver()` 在 `components/http_server/http_server.c:3915`，注册表见 `:3947-3973`，`max_uri_handlers = 14`（`:3922`）。

| 路由 | 方法 | 处理器 / 模板 | `<title>` | 用途 | 密码保护时的访问 |
|---|---|---|---|---|---|
| `/` | GET + POST | `index_get_handler` / `page_index.h` | `ESP32 NAT Router`（以太网构建为 `ESP32 NAT Router (LAN)`） | 仪表盘：连接状态、客户端数、流量、运行时间；登录/设置密码 | **不拦截**：状态数据对未登录者可见；仅登录/改密表单受控 |
| `/config` | GET | `config_get_handler` / `page_config.h` | `Configuration` | AP、上行 STA/ETH、静态 IP、SSH 远程控制台、PCAP、天线、OTA/备份、危险区 | 未登录 → 303 `/?auth_required=1` |
| `/mappings` | GET | `mappings_get_handler` / `page_mappings.h` | `Mappings` | 已连客户端、DHCP 固定地址/黑名单、端口转发 | 同上 303 |
| `/firewall` | GET | `firewall_get_handler` / `page_firewall.h` | `Firewall` | ACL 防火墙 4 张规则表、增删清空、命中统计 | 同上 303 |
| `/vpn` | GET | `vpn_get_handler` / `page_vpn.h` | `WireGuard VPN` | WireGuard 状态、参数、`.conf` 导入 | 同上 303 |
| `/scan` | GET | `scan_get_handler` / `page_scan.h` | `WiFi Scan` | 扫描附近 WiFi、一键跳到 `/setup` 预填 SSID | **不拦截**：SSID/信号/加密方式公开可见；仅“Connect”按钮需登录 |
| `/setup` | GET | `setup_get_handler` / `page_setup.h` | `Getting Started` | 首次使用向导：AP + 上行 SSID/密码 | 未登录 → 303 `/?auth_required=1` |
| `/style.css` | GET | `theme_css_get_handler`（`:1237`） | — | 主题样式（`theme.css` 约 23 KB，生成到 `theme_css.h`） | 公开 |
| `/i18n.js` | GET | `i18n_js_get_handler`（`:1262`） | — | 中英切换脚本（`i18n_js.h` 生成，约 26 KB） | 公开 |
| `/favicon.png` | GET | `favicon_get_handler`（`:1222`） | — | 图标（内嵌 PNG） | 公开 |
| `/api/config-export` | POST | `config_export_handler` | — | 导出配置 JSON | 需会话 + CSRF |
| `/api/config-import` | POST | `config_import_handler` | — | 导入配置 JSON | 需会话 + CSRF |
| `/api/vpn-import` | POST | `vpn_import_handler` | — | 导入 WireGuard `.conf` | 需会话 + CSRF |
| `/api/ota-upload` | POST | `ota_upload_handler` | — | OTA 固件上传 | 需会话 + CSRF |

补充：

- **`/started` 不是一个实际路由**。仓库根目录虽有 `UI_Started.png` 截图，但代码中不存在 `/started` 的 URI 注册；对应的功能页是 `/setup`（“Getting Started”）。说明书中不要写 `/started`。
- 没有 `/logout` 路由：退出是 `GET /?logout=1`。
- 没有 `/api/status`、`/api/scan`、`/api/reboot` 等接口；状态由各页面服务端直出 HTML。
- 未登录访问受保护页统一 303 到 `/?auth_required=1`，首页显示提示 “Please log in to access that page.”（中文“请登录后再访问该页面。”）。
- `/` 的处理器同时注册 GET 与 POST（`:1614-1626`）：登录/改密表单用 POST 提交，密码不进 URL；导航与退出用 GET。
- 静态资源 `/style.css`、`/i18n.js` 带 `Cache-Control: no-cache` + 内容 ETag，命中 `If-None-Match` 返回 304（`:1237-1285`）。
- 404：`http_404_error_handler`（`:1153`）**已定义但从未注册**。仅在“未配置”的首次启动场景，注册了 404→302 的强制门户跳转（`:3976-3990`、`:4080`）。

### 1.2 页面共同结构

所有页面由 C 字符串宏分块流式输出（`SEND_CHUNK`），结构统一为：

`THEME_DOC_OPEN(标题)`（`theme.h:20`）→ `THEME_TOPBAR_OPEN` → [登录态下的退出链接] → `THEME_TOPBAR_CLOSE`（含 `<main id='container'>`）→ 页头（eyebrow + h1 + 副标题）→ 若干 `card` → 页脚 → `THEME_PAGE_END`。

页头小标签（eyebrow）：首页 `Dashboard`、配置 `Network`、映射 `Network`、防火墙 `Security`、VPN `Tunnel`、扫描 `Wireless`、首次使用 `First run`；禁用界面后的整页替换为 `Web UI`。

页脚两种：

- 首页（`page_index.h:55`）：`v<版本> / Build <ISO 日期> <时间> / ESP-IDF <版本> / Source code`。
- 其它页（`theme.h:42`）：`ESP32 NAT Router / Source code`，上方一行 `← Home` 返回按钮。

### 1.3 顶栏

- 左侧品牌：内联云朵 SVG 图标（`theme.h:7`）+ `ESP32 NAT Router` + 等宽小字 `Web UI`，链接到 `/`，`aria-label="ESP32 NAT Router home"`（有中文翻译）。
- 右侧动作区 `.topbar-actions`：**语言切换按钮由 `i18n.js` 动态插入为第一个子元素**，其后才是退出链接。
- 退出链接（`THEME_LOGOUT`）：`/?logout=1`，带 SVG 图标，仅在有会话时出现在 `/`、`/config`、`/mappings`、`/firewall`、`/vpn`；`/setup` 与 `/scan` 页面模板没有退出槽位（但语言按钮仍会出现）。
- 顶栏不吸顶（普通 `header` 文档流），无全局菜单；首页用 6 个（WiFi 构建）/4 个（以太网构建）导航卡片，其余页用 `← Home`。

---

## 2. 语言切换（English ⇄ 简体中文）

### 2.1 机制与保存

- **纯前端方案**：英文原文即词典 key；`i18n/zh.json`（346 条）→ `tools/gen_i18n.py` 注入 `i18n/i18n.js` 生成 `i18n_js.h`，由固件在 `/i18n.js` 提供。**不写 NVS，不进配置导出**；未知文案自动回落英文，不会编译失败或白屏（`THEME.md` 的 Languages 一节）。
- **语言检测优先级**（`i18n/i18n.js`）：`?lang=zh|en` 查询参数（命中后写入存储）→ `localStorage["webui.lang"]` → Cookie `lang=en|zh` → `navigator.languages[0]`（前缀 `zh` 判为中文）→ 默认 `en`。
- **保存位置**：`localStorage` 键 `webui.lang` + Cookie `lang=zh|en; path=/; max-age=31536000; SameSite=Lax`（一年；非 HttpOnly）。
- **切换按钮**：按钮文案为“另一种语言”——中文界面显示 `EN`，英文界面显示 `中文`；`aria-label` 分别为 “切换到中文” / “Switch to English”。点击后保存选择，然后 `location.replace(pathname + hash)` 重载，**主动丢弃所有查询参数**（包括一次性的 `lang`、`error`、`saved` 标志）。因此 `?lang=zh` / `?lang=en` 是“本次访问覆盖并记住”。
- **无闪烁**：`<head>` 中同步执行、给 `<html>` 加 `i18n-pending`，`theme.css:697` 用 `visibility:hidden` 隐藏 body，DOM 翻译完再移除；关闭 JS 时没有该 class，直接显示英文页。

### 2.2 翻译范围与边界

- 翻译：文本节点、`placeholder`/`title`/`aria-label`/`alt` 属性、`input[type=submit/button/reset]` 的 `value`、`document.title`；翻译后 `<html lang="zh-CN">`。
- 跳过：`SCRIPT`/`STYLE`/`NOSCRIPT`/`TEXTAREA`/`CODE`/`PRE`、品牌区、语言按钮、`[data-i18n-skip]`、`.mono` 数字/地址单元格、`.name` 单元格；数据表格单元格只翻译白名单静态词（Open、No networks found、No clients connected、No DHCP reservations configured、No port mappings configured、No rules (all packets allowed)），避免把用户数据（SSID、设备名）误翻译。
- 动态整句用锚定正则（顺序即优先级），例如 `N associated`、`Allowed N`、`Denied N`、`No match N`、`Pool …`、`since …`、`Too many failed logins. Try again in N s.`、`Build …`、`(N captured, N dropped)`、`Uploading... N%`。
- 仅 JS 生成的提示（OTA 进度、导入导出状态）必须 `t('...')` 包裹。
- **未翻译的可见文案**（词典无 key，中文界面保持英文）：产品名 `ESP32 NAT Router`、`Web UI`、`/vpn` 的 `<title>` `WireGuard VPN`、以及“未命中词典”的任何新增文案。
- 维护工具：`tools/i18n_extract.py` 列出页面中缺失/过期的 key，未翻译时退出码非 0。

### 2.3 主题规范要点（`components/http_server/THEME.md` + `theme.css`）

| 维度 | 规范 |
|---|---|
| 风格 | 唯一亮色“仪表”主题：暖中性底色、1px 发丝线、单一深绿信号色、等宽数字；**无渐变、无发光** |
| 文件 | `theme.css` 是唯一真源（约 23 KB）→ `tools/gen_theme_css.py` 生成 `theme_css.h`；页面模板只放结构；`theme.h` 放 head/顶栏/页脚等公共标记 |
| 色板 | 背景 `#f2f1ec`；卡面 `#ffffff`；正文 `#17181a`；次要文字 `#666a71`；分隔线 `#e3e2dc`；主强调绿 `#1a5c4a`；成功 `#1a7a55`；警告 `#9a6412`；危险 `#b3261e`；圆角 4px |
| 字体 | 系统无衬线栈（含 PingFang SC）；正文 15px/1.6；等宽栈用于 MAC/IP/端口/计数；标题字重 650，微标签大写+字距 |
| 组件 | 卡片 `card`（标题栏 + 内容）、状态表 `status-table`（右对齐值）、数据表 `data-table`、导航块 `nav-tile`、表单 `form-table`、按钮（深墨 `ok-button`、危险描边 `red-button`、绿色 `select-button`、橙色 `orange-button`、中性 `btn-home`）、提示 `callout`、进度条、错误弹窗、重启屏 |
| 约束 | 不引用任何外部 CSS/字体/图标库；图标全部内联 SVG；必须能在隔离的 AP/强制门户里离线显示；页面为分块 C 字符串，编辑时保持 `%s`/`%d` 占位符顺序 |
| 响应式 | 页面外壳 360–1200px 可用；宽表横向滚动；手机上折叠选中的列 |
| 缓存 | 样式以 `no-cache` + ETag 提供，OTA 后普通刷新即可生效，无需加 cache-busting 参数 |

---

## 3. 各页面详表

### 3.1 `/` 首页仪表盘

**状态表行**（服务端逐行流式生成，`http_server.c:1413-1560`）：

| 行 | 取值/文案 |
|---|---|
| Access point | AP SSID（HTML 转义）；AP 被禁用时只显示一行 `AP interface` = `Disabled` |
| AP address | AP 的 IPv4 地址 |
| Clients | `N associated`（中文 `N 个客户端`；值来自 `resync_connect_count()`） |
| Uplink | WiFi：`Connected`（附 `(-NN dBm)`）或 `Disconnected`；以太网：`Ethernet connected` / `Ethernet disconnected` |
| Station address / Ethernet address | 上行 IPv4；未连接时 `N/A` |
| VPN | 仅当 VPN 启用时出现：`WireGuard connected` / `Handshake pending` / `Disconnected` |
| Traffic | 发送字节 `out` / 接收字节 `in`（人类可读单位） |
| Monitoring | PCAP 关闭时 `Off`；否则 `ACL Monitor` 或 `Promiscuous` + `(N captured, N dropped)` |
| Uptime | 运行时长 + 小字 `since <启动时刻>` |

**登录/密码区**：

- 未设密码：黄色提示块 `No password protection` + `Anyone on this network can access router settings. Set a password below.`，并显示“Set password”表单。
- 已设密码且未登录：显示登录卡片（标题 `Access`，标签 `Password`，按钮 `Log in`）；表单为 POST，隐藏一个 `username=admin` 字段供 iOS/Safari 与密码管理器联想自动填充，密码框 `autocomplete="current-password"`。
- 已登录或未设密码：显示密码卡片（标签 `New password` / `Confirm password`，按钮 `Set password` 或 `Change password`），密码框 `autocomplete="new-password"`；**留空保存=关闭密码保护**。
- 操作消息以 `callout` 显示：`Logged out successfully.`、`ERROR: Incorrect password.`、`ERROR: Too many failed logins. Try again in N s.`、`ERROR: Passwords do not match.`、`ERROR: Not authorized to change password.`、`ERROR: CSRF check failed.`、`ERROR: Failed to save password.`；显示时去掉 `ERROR: ` 前缀并按错误/成功着色。
- 登录成功：创建会话 → 303 回 `/`；改密成功：清会话强制重新登录 → 303 回 `/`。
- 失败登录后**不在本请求内 sleep**：拒绝下一次密码校验由全局退避控制（见 4.3）。

**导航卡片**：WiFi 构建 6 个（01 Getting started、02 Wi-Fi scan、03 Configuration、04 Mappings、05 Firewall、06 VPN）；以太网构建 4 个（Configuration、Mappings、Firewall、VPN）。

### 3.2 `/setup` 首次使用（仅 WiFi 上行构建，`!CONFIG_ETH_UPLINK`）

| 区块 | 字段 | 说明 |
|---|---|---|
| Access point | SSID、Password（占位 `unchanged`） | 密码留空=保留旧密码；`Open network (no password)` 勾选则清空密码 |
| Uplink | SSID、Password（同上）、`Open network (no password)` | 支持 `?ssid=` 从扫描页预填，也可手动改 |
| 按钮 | `Save & reboot` | 见下 |

- 提交为 GET `/setup?...`；一旦带 `ap_ssid=` 或（`ssid=` 且 `password=`），页面 JS 会立刻把整页替换为 “Rebooting / Settings saved. The device returns in about 10 seconds.”，10 秒后跳回 `/`；服务端 0.5 秒后重启。
- **“快速设置”会把其它参数重置为默认**：AP 侧 `ap_ip=192.168.4.1`、`ap_dns=""`、`ap_hidden=0`、`ap_known_only=0`、`ap_authmode=0`、`ap_disabled=0`、`ap_nat=1`；STA 侧 `static_ip/subnet_mask/gateway_addr/ent_username/ent_identity=""`、`eap_method=0`、`ttls_phase2=0`、`cert_bundle=0`、`no_time_chk=0`。说明书应提醒：此页会清掉静态 IP 与企业级认证等高级设置。
- 无退出链接、无登录入口；已设密码时未登录会被 303 到首页。

### 3.3 `/scan` WiFi 扫描（仅 WiFi 上行构建）

- 不受密码保护；已登录才出现每行的 `Connect` 链接（`/setup?ssid=<urlencoded>`），隐藏 SSID 不出现 Connect。
- 列：`SSID`、`Signal`（4 格信号条 + `-NN dBm`）、`Ch`（C5 上附 `2.4G`/`5G` 小字）、`Security`（Open/WEP/WPA/WPA2/WPA\/WPA2/WPA3/WPA2\/WPA3/WPA2-Ent/Unknown）、`Action`。
- 最多展示 20 个 AP；无结果时显示 `Scanning...`（刚启动）或 `No networks found`；隐藏网络显示 `Hidden network`。
- **自动刷新**：默认 15 秒；无旧结果时 2 秒后快速刷新。提供 `Pause auto-refresh` / `Resume auto-refresh`（`?paused=1`）以满足 WCAG 2.2.2。
- 打开扫描页会置 `wifi_scan_active=true` 暂停 STA 重连尝试；离开到其它页面时 `resume_sta_if_scan_idle()` 恢复重连。
- 按钮/链接：`Scan again`（= `/scan`）、暂停/恢复、`← Home`。
- **安全提示**：即使设置了 Web 密码，未登录者也能看到该页的周围 SSID/信号列表（只是不能点连接）。

### 3.4 `/config` 配置页

页面分 8 个卡片（WiFi 构建第 2 张为 Station settings；以太网构建替换为只读 `Uplink` 卡），`CONFIG_CHUNK_*` 见 `page_config.h`，保存逻辑见 `config_get_handler`（`http_server.c:1666-2400`）。

#### 3.4.1 Access point（`form action='' method='GET'`，按钮 `Save & reboot`）

| 字段 | 表单元素 / 取值 | 服务端处理与限制 |
|---|---|---|
| SSID | 文本框，值回显 | `set_ap` 写 `ap_ssid` |
| Password | password，占位 `unchanged` | 留空=保留旧值；写 `ap_passwd`；**不校验长度**（`set_ap` 仅打印“AP will be open”提示） |
| AP IP address | 文本，占位 `192.168.4.1` | `set_ap_ip`；留空不保存；改成不同 /24 网段会**清空全部 DHCP 保留与端口转发** |
| Hostname | 文本，`maxlength=32`、`pattern=[A-Za-z0-9-]*` | `set_hostname` 再校验（仅字母数字连字符，≤32），同时用于 mDNS 名 |
| DNS server | 文本，占位 `empty = use upstream DNS` | 写 `ap_dns`，更新全局；空=跟随上行 DNS |
| MAC address | 文本，占位 `AA:BB:CC:DD:EE:FF` | 格式不合法则静默忽略；合法则 `set_ap_mac` |
| Channel | number，`min=0 max=13`，提示 `(0 = auto)` | **仅以太网上行构建显示**；写 `ap_channel` |
| Security | 下拉 `WPA2 / WPA3`（0，默认）/ `WPA2 only`（1）/ `WPA3 only`（2） | 写 `ap_authmode`，仅在 0–2 时接受 |
| NAT | 复选框 `Enabled (uncheck for routed mode)` | 勾选=1；写 `ap_nat`；取消后端口转发不可用 |
| Enabled | 复选框 `AP interface active` | 勾选=启用；写 `ap_disabled` 的取反 |
| Options | `Open (no password)`、`Hidden SSID` | Open 清空 `ap_password`；Hidden 写 `ap_hidden` |
| 按钮 | `Save & reboot` | 全部写 NVS 后 0.5 秒重启；页面 JS 检测到 `ap_ssid=` 等参数后显示 10 秒重启屏 |

#### 3.4.2 Station settings（仅 WiFi 上行构建，`Save & reboot`）

| 字段 | 取值 | 备注 |
|---|---|---|
| SSID / Password | 文本 / password（`unchanged`） | 留空保留旧密码；写 `ssid`、`passwd` |
| Open network | 复选框 | 勾选=空密码 |
| Band | `Auto (strongest signal)` / `2.4 GHz only` / `5 GHz only`（0/1/2） | **仅 ESP32-C5 显示**；写 `sta_band`，越界回落 Auto |
| Username / Identity | 文本 | WPA2-Enterprise；写 `ent_username`、`ent_identity`（Identity 空则默认同用户名） |
| EAP method | `Auto`(0)/`PEAP`(1)/`TTLS`(2)/`TLS`(3) | 写 `eap_method` |
| TTLS phase 2 | `MSCHAPv2`(0)/`MSCHAP`(1)/`PAP`(2)/`CHAP`(3) | 写 `ttls_phase2` |
| Options | `Use CA cert bundle`、`Skip cert time check` | 写 `cert_bundle`、`no_time_chk` |
| MAC address | 文本 | 可选；写 NVS 键 `mac`（STA MAC，格式解析同 AP） |
| 按钮 | `Save & reboot` | 写 NVS 后 0.5 秒重启 |

以太网构建下该卡片被替换为只读的 `Uplink` 卡片（`Mode: Ethernet (LAN8720)`）。

#### 3.4.3 Static IP（`Save & reboot`）

- 字段：`Static IP`、`Subnet mask`、`Gateway`，均文本回显，提示“Leave empty for DHCP. Saving reboots the router.”。
- 提交写 `static_ip`/`subnet_mask`/`gateway_addr`（`set_sta_static`），**不做格式校验**；三个字段都为空则走 DHCP。仅 WiFi 上行有意义。

#### 3.4.4 Remote console（SSH，按钮 `Save`，立即生效并 303 回 `/config`）

| 字段 | 取值/限制 |
|---|---|
| Service | 单选 Enabled / Disabled（写入 `rc_enabled`） |
| Status | `Disabled`（灰）/ `Listening`（绿）/ `Authenticating...`（黄）/ 已连客户端 IP（绿）+ `Kick` 链接（`/config?rc_kick=1`） |
| Port | number 1–65535（默认 22，写 `rc_port`） |
| Bind interfaces | 复选框 AP / STA（以太网构建显示 ETH）/ VPN；全不勾则强制 AP（写 `rc_bind`）。**默认仅绑定 AP** |
| Idle timeout | number 0–86400 秒，0=不超时（写 `rc_timeout`，默认 300） |
| SSH host key | 只读显示主机密钥指纹 |
| 按钮 | `Save` |

#### 3.4.5 Packet capture（PCAP，按钮 `Save`，立即生效并 303 回 `/config`）

| 字段 | 取值 |
|---|---|
| Mode | `Off` / `ACL monitor` / `Promiscuous` |
| Client | `Connected`（绿）/ `Not connected`（灰）——指 19000 端口抓包客户端 |
| Stats | `N captured / N dropped` |
| Snaplen | 文本框，占位 `64-1600`，单位 bytes；服务端仅接受 64–1600 |
| 提示 | `Connect using nc <上行IP> 19000 \| wireshark -k -i -`（连接到 PCAP 服务的提示） |
| 按钮 | `Save` |

**注意**：PCAP 的模式与 snaplen **只存在 RAM，不写 NVS**（`pcap_capture.c:314-410`），重启后回到默认（默认 snaplen 96；C3/C5 为 64）。

#### 3.4.6 Antenna switch（按钮 `Save`，立即生效）

- `Control GPIO`：number，-1..63，-1=禁用；`Enable GPIO`：number，-1..63，可选（拉低）；`Antenna`：`On-board` / `External`；`Status`：`Disabled` / `Active - external antenna` / `Active - on-board antenna`。
- 页面提示按目标板给出（`ANTENNA_BOARD_HINT`，如 Waveshare C5-Zero 控制 GPIO26、XIAO C6 控制 GPIO14+使能 GPIO3），文案注明“Applied immediately, no reboot needed.”；写 `ant_gpio`/`ant_en`/`ant_sel`。

#### 3.4.7 Device management

- **OTA**（标题 `Firmware update (OTA)`）：动态显示 `Running`（分区标签，通常 `ota_0`）、`Chip`、`Version`、`Built`（ISO 日期 + 时间）；文件选择器只接受 `.bin`，按钮 `Upload firmware`，带进度条与状态行。详见第 6 节。
- **Config backup / restore**（`Config backup / restore`）：导出密码框（`Passphrase (leave empty for plain)`）+ `Write config`；导入密码框（`Passphrase (if encrypted)`）+ 选择 `.json` + `Read config`；两个状态行。详见第 5 节。
- **Reboot**：`Reboot now`（`reset` 参数）→ 0.5 秒后重启；JS 同样显示重启屏（10 秒倒计时）。

#### 3.4.8 Danger zone（红色卡片，`meta` 文案 `lockout risk`）

- `Web UI access`：勾选允许访问的接口 AP / STA（以太网为 ETH）/ VPN + `Save access`；提交前浏览器 `confirm` 警告“Restricting access may lock you out. Continue?”；全不勾则强制 AP；**立即生效并 303 回 `/config`**；NVS 键 `web_bind`。
- `Disable web interface`：`Disable web UI` 按钮 + `confirm` 二次确认；写 `web_disabled=1` 并 0.5 秒重启；页面 JS 检测到 `disable_interface=` 时把整页替换为 `Interface disabled`，并提示用控制台 `web_ui enable` 恢复。
- 页面文字明确给出恢复命令：`web_ui bind all`、`web_ui enable`。
- 页面顶部 JS 逻辑（`page_config.h:18-27`）：只要 URL 含 `ap_ssid=`、`ssid=`+`password=`、`staticip=`、`reset=` 之一就显示重启屏；含 `disable_interface=` 则显示禁用屏。

### 3.5 `/mappings` 映射页

1. **Connected clients**：MAC、IP、设备名、`Traffic (TX / RX)`（仅当控制台开启每客户端统计时出现该列）、`Reserve` 按钮（把 MAC/IP/名称填进下方“Add reservation”表单并滚动过去）。最多显示 8 个客户端；空表显示 `No clients connected`。
2. **DHCP reservations**：
   - 显示 DHCP 池范围 `Pool <start> – <end>`。
   - `Allow only known clients` 开关：勾选/取消时弹 `confirm`（“Only clients with a fixed-IP reservation below will be able to connect…”），提交后立即 303 回 `/mappings`；写 `ap_known_only`（MAC 白名单，仅对新连接生效）。
   - 保留表：MAC、IP（被拉黑的行显示红色 `Blocked`）、Name、`Delete`；空表 `No DHCP reservations configured`。
   - 新增表单：`MAC address`（冒号或短横线分隔、大小写均可）、`IP address`（必须与 AP 同 /24，否则错误弹窗）、`Name (optional)`（≤31 字符）、按钮 `Add reservation` 与 `Block device`（后者把 IP 置 `0.0.0.0` 表示阻止）。
   - 容量：`MAX_DHCP_RESERVATIONS = AP_MAX_CONNECTIONS + 2` → C3/C5 为 7，其它目标为 10。
3. **Port forwarding**（NAT 关闭时整块替换为提示“Port forwarding is not available in routed mode (NAT disabled).”）：
   - 表：Interface（STA/ETH 或 VPN）、Protocol、Ext. port、Internal IP、Int. port、`Delete`；空表 `No port mappings configured`。
   - 新增表单：Interface（`STA (WiFi)`/`ETH (Ethernet)`、`VPN`）、Protocol（TCP/UDP）、External port（number 1–65535）、Internal IP（IP 或设备名）、Internal port（number 1–65535）、按钮 `Add forward`。
   - 服务端校验：内网 IP 必须与 AP 同 /24；同一协议下外部端口不能重复；**端口范围仅由 HTML 的 min/max 约束，服务端只做 `atoi` 后截断为 `uint16_t`**（未再校验）。
   - 端口映射表容量由 lwIP 的 `IP_PORTMAP_MAX` 决定（本仓库未定义该宏，值未明确）。

错误处理：任何校验失败通过 `303 /mappings?error=<msg>` 回到本页，用模态框显示（`role="dialog"`、`aria-modal="true"`、`aria-labelledby`/`aria-describedby`，`OK` 按钮、Esc 关闭、聚焦 OK，关闭时 `history.replaceState` 去掉 `?error`）。错误文案：`Invalid MAC address format`、`Invalid IP address`、`IP must be in the same network as the AP`、`Invalid IP address or device name`、`Internal IP must be in the same network as the AP`、`External port is already in use`。

刷新重复提交：新增保留/转发与删除操作成功后**不重定向**（直接重渲染，URL 参数仍在），刷新可能重复提交；只有 `set_known` 开关和错误分支会 303。

### 3.6 `/firewall` 防火墙（ACL）

- 4 张列表，顺序固定（`acl.c:38-52`）：`Internet to ESP (to_esp)`、`ESP to Internet (from_esp)`、`Clients to ESP (to_ap)`、`ESP to clients (from_ap)`；每张表最多 **16 条规则**（`MAX_ACL_ENTRIES`）。
- 每张卡片头部：`Allowed N`、`Denied N`、`No match N` 统计；有规则时显示橙色 `Clear` 按钮。
- 规则表列：`#`、Proto（IP/ICMP/TCP/UDP）、Source、Sport、Dest、Dport、Action（`Allow`/`Deny`/`Allow + monitor`/`Deny + monitor`，绿/红着色）、Hits、`Delete`；空表 `No rules (all packets allowed)`。
- 规则自上而下匹配，**命中第一条即生效；无命中=允许**；非 IPv4（ARP/IPv6）默认放行（`acl.c`）。
- 新增表单：Direction（4 选一，值 0–3）、Protocol（`IP (any)`=0 / TCP=6 / UDP=17 / ICMP=1）、Source IP（空=any，可 `IP`、`IP/CIDR` 或设备名）、Source port（`*` 或端口号）、Dest IP、Dest port、Action（`Allow`=1 / `Deny`=0 / `Allow + monitor`=3 / `Deny + monitor`=2）、按钮 `Add rule`。
- **行为不一致（写作需注意）**：表单标题写 `top of list`（“列表顶部”），但 `acl_add()` 实际写入**第一个空槽位**（`acl.c:166-183`）：通常表现为追加到已有规则之后，删除产生空洞时新规则会填进空洞，但**不会插到最前**。说明书不要承诺“新规则置顶”。
- 新增/删除/清空成功后 303 回 `/firewall` 防止刷新重复提交；校验失败用同款错误模态框（错误文案：`Invalid source IP address or device name`、`Invalid destination IP address or device name`）；规则持久化到 NVS `acl_0`–`acl_3` blob（`acl_nvs.c:36`）。
- 无“编辑/排序”功能，只能删除/清空后重加。

### 3.7 `/vpn` WireGuard

**状态卡**（只读）：

| 行 | 取值 |
|---|---|
| Tunnel | `Connected`（绿）/ `Handshake pending`（黄）/ `Disconnected`（红）/ `Disabled`（灰） |
| Tunnel address | 隧道地址（有则显示） |
| MSS clamp / Path MTU | 运行时数值 |
| Kill switch | `On` / `Off` |
| Route all | `Yes` / `No (split tunnel)` |

**配置表单**（`form action='/vpn' method='GET'`，按钮 `Save & reboot`）：

| 字段 | 类型/范围 | 说明 |
|---|---|---|
| Enabled | 下拉 On/Off | 写 `vpn_enabled` |
| Private Key | password，占位 `unchanged`（无值时 `Base64 private key`） | 留空=保留旧值；写 `vpn_privkey` |
| Public Key | 文本 | 写 `vpn_pubkey` |
| Preshared Key | password，占位 `unchanged`/`Optional` | 留空=保留旧值；写 `vpn_psk` |
| Endpoint | 文本（Host 或 IP） | 写 `vpn_endpoint` |
| Port | number 1–65535 | 写 `vpn_port` |
| Tunnel IP | 文本，占位 `e.g. 10.0.0.2` | 写 `vpn_ip` |
| Netmask | 文本，占位 `255.255.255.0` | 写 `vpn_mask` |
| DNS | 文本，占位 `Optional, e.g. 10.2.0.1` | 写 `vpn_dns` |
| Keepalive (sec) | number 0–65535 | 写 `vpn_ka` |
| MTU | number 1280–1420；提示可降到 1280–1320 解决 CGNAT/PPPoE/LTE 隧道通但流量停滞 | 写 `vpn_mtu`，**越界值被忽略**（保留原值） |
| Kill Switch | On/Off | 写 `vpn_ks` |
| Route All | `Yes (all traffic)` / `No (split tunnel)` | 写 `vpn_rall` |
| 按钮 | `Save & reboot` | 写 NVS → 0.5 秒重启；页面 JS 检测 `vpn_enabled=`/`vpn_privkey=` 显示 10 秒重启屏 |

**导入配置卡**：多行文本框（占位给出 `[Interface]`/`[Peer]` 示例），按钮 `Import & reboot`；调用 `POST /api/vpn-import`，成功提示“WireGuard config imported. Rebooting...”并 10 秒后跳回 `/`；失败显示服务端返回消息或 `Request failed`。服务端 3 秒后重启。

页面无“登录”相关特殊处理；`<title>WireGuard VPN` 未被翻译（中文界面仍为英文标题）。

### 3.8 按钮语义对照（说明书写法）

| 按钮/链接 | 出现位置 | 实际行为 | 生效方式 | 页面反馈 |
|---|---|---|---|---|
| `Save & reboot`（保存并重启） | AP、Station、Static IP、/setup、/vpn | 先写 NVS/更新全局变量，再由 `restart_timer` **0.5 秒后 `esp_restart()`** | 需重启生效 | 表单页 JS 检测参数后整页替换为 `Rebooting` 屏，10 秒倒计时后回 `/` |
| `Save`（保存） | Remote console、Packet capture、Antenna | 立即应用（RC/PCAP 立即改运行态，天线立即改 GPIO），303 回 `/config` | 立即生效，无需重启 | 页面直接刷新显示新状态 |
| `Save access`（保存访问控制） | Danger zone | 写 `web_bind`，立即对新连接生效，303 回 `/config` | 立即生效 | 刷新后勾选状态变化 |
| `Reboot now`（立即重启） | Device management | 0.5 秒后重启，不保存任何配置 | 仅重启 | 重启屏 10 秒倒计时 |
| `Disable web UI`（禁用网页界面） | Danger zone | 写 `web_disabled=1`，0.5 秒后重启；需控制台 `web_ui enable` 恢复 | 重启后生效 | 整页 `Interface disabled` + 控制台命令提示 |
| `Upload firmware`（上传固件） | Device management | POST OTA，成功后 3 秒重启 | 重启进入新固件 | 进度条/百分比；成功显示 `Firmware updated` + 10 秒倒计时 |
| `Write config`（导出配置） | Device management | POST 导出并下载 `esp32_nat_config.json` | 不重启 | `Downloaded (plain).` / `Downloaded (encrypted).` |
| `Read config`（导入配置） | Device management | POST 导入，成功后 3 秒重启 | 重启后生效 | `Config imported` + 5 秒倒计时 |
| `Import & reboot`（导入并重启） | /vpn | POST `.conf`，成功后 3 秒重启 | 重启后生效 | 10 秒后跳回 `/` |
| `Log in` / `Log out` | 首页顶栏 | 建/清会话 | 立即 | 303 或提示 `Logged out successfully.` |
| `Set password` / `Change password` | 首页 | 写哈希；改密后强制重新登录 | 立即 | 303 回 `/` |
| `Add reservation` / `Block device` / `Add forward` / `Delete` / `Add rule` / `Clear` | /mappings、/firewall | 写 NVS/运行态 | 立即 | 303（防火墙）或重渲染（映射） |
| `Kick` | /config 远程控制台 | 断开当前 SSH 会话 | 立即 | 303 回 `/config` |
| `Reserve` | /mappings 客户端行 | 仅前端填表，不提交 | — | 滚动到表单 |
| `Pause/Resume auto-refresh` | /scan | 切换 `?paused=1` | 立即 | 页面重载，停止/恢复定时刷新 |

---

## 4. 安全

### 4.1 Web 密码的设置与校验

| 项 | 实现 |
|---|---|
| 存储键 | NVS `web_password`，格式 `"<salt_hex>:<hash_hex>"` = 32 + 1 + 64 = 97 字符（`cmd_router.c:1169`） |
| 哈希算法 | SHA-256(salt ‖ password)，salt 16 字节随机（`esp_fill_random`）；**不是 PBKDF2/Argon2**，靠失败退避与随机盐加固 |
| 比较 | 常量时间逐字节异或比较；SSH 侧同样调用 `verify_web_password`，密码缓冲区用后 `mbedtls_platform_zeroize` |
| 旧格式 | 历史明文密码在首次成功校验后自动迁移为哈希格式（`cmd_router.c:1248-1257`） |
| 设置/修改 | 首页表单 POST `/`：`new_password` + `confirm_password`；两次一致才保存；**空字符串=关闭保护**；改密后 `clear_session()` 强制重新登录 |
| 未设密码时 | 任何人都可打开首页并**设置**密码（设计如此）；已设密码时改密需已登录会话 |
| 密码强度 | 无最小长度/复杂度限制（无相关代码）；输入框无 `maxlength`；Web/SSH 校验使用同一密码 |
| 按钮反馈 | `Set password`（未设）/`Change password`（已设），错误见 3.1 |

### 4.2 会话与 Cookie

- 会话为**全局单会话**：`current_session_token[33]`、`session_active`、`session_expiry_time` 三个静态变量（`http_server.c:197-199`）。同一时刻只存在一个有效 token；**另一处登录会使先前会话失效**。
- Token：`esp_random()` 生成 31 个十六进制字符（约 124 bit）。
- 有效期 **30 分钟滑动窗口**：每次通过 `is_authenticated()` 的请求都会把到期时间续到当前 +30 分钟。
- Cookie：`session=<token>; Path=/; Max-Age=1800; SameSite=Strict; HttpOnly`。**没有 `Secure` 属性**（因为只有 HTTP）。
- 退出：`GET /?logout=1` → `clear_session()`，首页提示 `Logged out successfully.`。
- 登录成功返回 303 到 `/` 并 `Set-Cookie`；页面不把 token 写进 HTML/JS。

### 4.3 登录失败退避与 SSH 共享锁定

实现：`cmd_router.c:1273-1302`，声明与说明见 `include/web_password.h:22-31`。

- 规则：失败后下一次尝试至少等 **1 秒**；每连续 **3 次**失败翻倍（1s → 2s → 4s → 8s → 16s → 30s），上限 **30 秒**；成功登录或 **15 分钟**无失败则清零。
- **Web 与 SSH 共用同一组计数器与下一次允许时间**：在一端猜密码会同时拖慢另一端；退避期间“不校验任何密码”，而不是 sleep 挂起 Web 任务。
- Web 端：退避期间登录请求被拒绝，提示 `ERROR: Too many failed logins. Try again in N s.`（中文 `失败次数过多，请 N 秒后再试。`）。
- SSH 端（`remote_console.c:496-643`）：单连接最多 3 次密码尝试（`RC_MAX_AUTH_ATTEMPTS`）、最多 20 次认证请求（`RC_MAX_AUTH_REQUESTS`），密码最长 64 字节；退避期间 `delay_abortable()` 分段等待且仍可被 Kick/禁用打断；超过尝试次数断开连接。
- 退避状态只在 RAM，**重启清零**；没有按 IP 的独立锁定，也没有持久化封禁。

### 4.4 绑定接口、端口、HTTPS

| 项 | 实现 |
|---|---|
| 绑定接口 | 位掩码：AP=`0x01`、STA/ETH=`0x02`、VPN=`0x04`（`remote_console.h:27-29`）；默认全部允许；NVS 键 `web_bind`；改动立即生效（`web_ui_set_bind`） |
| 强制机制 | `http_open_fn()`（`:127-188`）在 HTTP 解析前对每个 accept 的 socket 调 `getsockname()`，按本地 IP 判定入口接口；不在允许位掩码内或本地地址未知 → **直接关 socket**（日志 `HTTP connection rejected`）。不是页面层 403 |
| 恢复途径 | 控制台 `web_ui bind ap\|sta\|vpn\|all`（以太网构建为 `eth`），立即生效；危险区页面也给出该命令提示 |
| 端口 | 默认 80；控制台 `web_ui port <1-65535>` 修改，**重启后生效**；控制台 `web_ui enable/disable` 同样重启后生效 |
| 启用开关 | NVS `web_disabled`（字符串 `"0"`/`"1"`），启动时 `main/esp32_nat_router.c:1663-1672` 判断；禁用后只能控制台恢复 |
| 强制门户 | 未配置时（WiFi：`ssid` 为空；以太网：`ap_passwd` 为空且未设 Web 密码）启动 53/udp DNS 服务，把所有 A 查询应答为 AP IP，并把 404 302 到 `http://<AP IP>/`（`:3976-4090`） |
| mDNS | 有 hostname 且 Web 启用时注册 `_http._tcp`（ESP32-C5 编译时关闭 mDNS），可用 `<hostname>.local` 访问；访问时 CSRF 的同源判断会接受匹配 Host 头的 Origin |
| **HTTPS** | **没有**。仓库内无 `httpd_ssl`/TLS 服务端配置，Web 管理面为纯 HTTP（默认 80），无 HSTS/CSP/X-Frame-Options 等响应头（未检索到） |

### 4.5 CSRF 与其他请求校验

- `check_csrf()`（`:299-341`）：若请求带 `Origin` 头，则必须等于 `http://<Host>`，或等于 AP IP、STA/上行 IP、VPN 隧道 IP 之一的 `http://` 形式；**没有 Origin 的请求（curl/API 客户端）直接放行**。
- 实际校验点（全文仅 5 处）：4 个 `/api/*` 端点 + 首页“设置/修改密码”分支。**页面上的 GET 状态变更操作（保存 AP/STA/静态 IP、加删映射、加删防火墙规则、保存 VPN、重启、禁用 Web、保存 web_bind/RC/PCAP/天线）没有 CSRF 校验**，可被跨站构造 GET 请求触发（浏览器同源策略对此类导航/图片请求不拦截）。
- 受保护页的 GET 处理器在会话无效时统一 303 到首页，不返回数据。
- `?error=` 回显经过 `html_escape`，防止反射型 XSS。

### 4.6 明文传输与日志泄露风险（说明书安全章节需要提醒）

- 除首页登录/改密外，**所有配置表单都是 `method='GET'`**：WiFi 密码（`ap_password`/`password`）、WireGuard 私钥（`vpn_privkey`）、PSK 等会出现在浏览器 URL、历史记录以及服务端日志中。
- `config_get_handler` 在 INFO 级日志打印完整查询串 `Found URL query => %s`（`:1698`），`vpn_get_handler` 打印 `VPN query => %s`，`mappings`/`firewall` 同样打印查询串。**因此 WiFi 密码和 VPN 私钥会进入串口/日志**（`syslog` 若开启也会转发）。`set_ap`/`set_sta` 自身只记录 SSID，不记录密码；NVS 读取函数对 `is_secret_param()` 列出的密钥隐藏日志。
- 密码框本身不回显服务端已存密码（只显示占位 `unchanged`），符合“不回显密码”约定。
- HTML 输出统一 `html_escape()`（`\ ' " & # ; < >` 转成 `&#NN;` 数字实体），SSID/设备名等用户数据均转义；`/mappings` 的设备名另做 JS 字符串白名单过滤后放入 `onclick`。
- 首页仪表盘与 `/scan` 在设置密码后仍公开显示 SSID、客户端 MAC/IP、流量、运行时间与周围 WiFi；说明书应说明“密码只保护配置与操作，不隐藏状态/扫描数据”。

---

## 5. 配置备份 / 恢复

### 5.1 导出（`POST /api/config-export`）

- UI：`/config` → `Config backup / restore` → 输入可选口令 → `Write config`。
- 请求体：`{"pass":"<口令>"}`（仅当 `Content-Length` 为 1–255 字节时解析；口令最长 127 字符，超长截断）。
- 响应：`Content-Type: application/json`、`Content-Disposition: attachment; filename="esp32_nat_config.json"`；失败为 403/500 文本。
- 内容：遍历 NVS 命名空间 `esp32_nat` 的**全部键**，输出 JSON 数组，每项 `{"key":名称,"type":NVS 类型数值,"val":值}`；字符串直接字符串，数值为数字，blob 以**十六进制字符串**表示（`nvs_export_to_json_robust`，`:591-691`）。没有任何元数据（无版本号、无导出时间）。
- 两种模式：
  - 不填口令：**明文 JSON**；排除下列 7 个密钥：`passwd`（STA WiFi 密码，也用作企业级 EAP 密码）、`ap_passwd`、`vpn_privkey`、`vpn_psk`、`web_password`（盐+哈希）、`mqtt_pass`、`rc_hostkey`（SSH 主机私钥）。
  - 填口令：**加密信封 JSON**：`{"enc":1,"s":"<16B salt hex>","n":"<24B nonce hex>","c":"<base64 密文+16B tag>"}`；PBKDF2-HMAC-SHA256 **10,000 次**派生 32B 密钥，XChaCha20-Poly1305 加密；**加密导出包含全部密钥**（含上述 7 个）。
- UI 状态：`Downloading...` → `Downloaded (encrypted).` / `Downloaded (plain).`；失败 `Export failed`。

### 5.2 导入（`POST /api/config-import`）

- UI：选择 `.json` 文件 + 可选口令 → `Read config`；前端 `FileReader` 读文本后整体 POST，口令放请求头 `X-Config-Pass`。
- 限制：`Content-Length` 必须 >0 且 ≤ **16384** 字节，否则 `{"ok":false,"msg":"Invalid body size"}`（服务端 JSON 返回，HTTP 200）。
- 加密识别：**不做完整 JSON 解析**，仅检查正文是否同时含子串 `"enc"` 与 `"c"`；命中则要求口令，否则报 `Encrypted config requires passphrase`；解密失败报 `Decryption failed: wrong passphrase or corrupt file`。
- 明文校验：必须是 JSON 数组，且至少有 1 项同时具备字符串 `key`、数值 `type`、存在 `val`；否则返回 `{"ok":false,"msg":"Import failed: invalid JSON"}`，**不清空 NVS**。
- 写入流程：校验通过 → `nvs_erase_all()` **先擦除整个命名空间** → 逐项写入（未知类型/非法项跳过，blob 要求偶数长度十六进制）→ commit。
- 成功：`{"ok":true,"msg":"Config imported. Rebooting..."}`，**3 秒后重启**；页面显示 `Config imported` 与 5 秒倒计时。
- 失败：返回 `ok:false`，页面在状态行显示红色消息，不重启。

### 5.3 风险与说明书注意点

1. **破坏性恢复**：导入前会清空 `esp32_nat` 命名空间全部键；文件中没有的键（包括新版本/未来版本新增项）都会被删除。
2. **明文文件恢复会清空密码**：由于 7 个密钥不在明文文件中，恢复后 Wi-Fi/AP 密码、Web 密码、VPN 私钥/PSK、MQTT 密码、SSH 主机密钥均为空 → AP 变开放、Web 变无密码、VPN 失效。说明书必须提醒“明文备份只管配置、不管密钥；跨设备恢复需用加密备份并重新设置密码”。
3. **无版本/兼容校验**：不校验键名长度（NVS 键 ≤15 字符）、类型与当前固件语义是否匹配，也不做 dry-run/合并。
4. **导入非原子**：先擦除后逐项写入，若中途掉电可能得到部分配置（代码未做回滚）。
5. 加密口令仅用于备份文件，不落盘、不与 Web 密码关联；口令错误无法恢复数据。

---

## 6. OTA 固件更新

### 6.1 入口与 UI

- `/config` → `Device management` → `Firmware update (OTA)`：显示当前 `Running` 分区（通常是 `ota_0`）、`Chip`、`Version`、`Built`；文件选择器（accept `.bin`）、`Upload firmware`、进度条 `otaBarFill`、状态行 `otaStatus`。
- 前端校验：未选文件 → `Select a firmware file first.`；文件名不以 `.bin` 结尾 → `Please select a .bin file`；上传用 `XMLHttpRequest` + `upload.onprogress` 显示 `Uploading... N%`。
- 成功：隐藏主内容，显示 `rebootScreen`：`Firmware updated`、`The device is rebooting with new firmware.`、10 秒倒计时后回 `/`。
- 失败：进度条归零并隐藏，状态行红色显示服务端 `msg`（或 `Upload failed`）；网络错误显示 `Connection error`。

### 6.2 服务端校验与写入（`POST /api/ota-upload`，`http_server.c:1007-1145`）

顺序校验：

1. CSRF（带 Origin 时）与会话（若已设 Web 密码）。
2. `esp_ota_get_next_update_partition(NULL)`，为空 → `No OTA partition found`。
3. `content_len == 0` → `Empty request`。
4. `content_len > 分区大小` → `Firmware too large for partition`（分区表 `ota_0`/`ota_1` 各 **1536 KiB**，见 `partitions_example.csv`）。
5. `esp_ota_begin(..., OTA_WITH_SEQUENTIAL_WRITES)`，失败 → `OTA begin failed`。
6. 首块（≥ `esp_image_header_t`）校验：长度不足 → `File too small to be firmware`；magic 错 → `Invalid firmware file (bad magic)`；`chip_id` 与当前固件不一致 → `Wrong chip type (firmware: 0xXXXX, this device: 0xXXXX)`。
7. 4 KB 缓冲循环 `esp_ota_write`；接收超时/断开 → `esp_ota_abort` 并关闭连接；写失败 → `OTA write failed`。
8. `esp_ota_end`（校验镜像；失败 → `Firmware validation failed: <esp_err_to_name>`）。
9. `esp_ota_set_boot_partition`（失败 → `Failed to set boot partition`）。
10. 成功 → `{"ok":true,"msg":"Firmware updated! Rebooting..."}`，**3 秒后重启**。

除上述外**没有**应用层的签名/哈希/MD5 自校验，也没有“上传前显示固件版本/型号”的确认步骤；镜像合法性依赖 ESP-IDF `esp_ota_end`（以及若启用的 Secure Boot）。上传请求体为原始二进制（非 multipart），服务端不检查 `Content-Type`。

### 6.3 双分区与回滚

- 分区表：`ota_0`、`ota_1` 各 1536K + `otadata`（`partitions_example.csv`）。
- 写入**非运行分区**并切换启动分区；`sdkconfig.defaults:60` 启用 `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y`。
- 新固件启动后 `main/esp32_nat_router.c:1290-1300`：若运行分区状态为 `ESP_OTA_IMG_PENDING_VERIFY`，立即 `esp_ota_mark_app_valid_cancel_rollback()` 确认。
- 因此：**新固件只要能启动到 `app_main` 该点就被确认**；若启动阶段崩溃/复位，由 bootloader 的 rollback 机制回退到旧分区。**没有**应用层健康检查（网络/配置可用性）后再确认，也没有 Web 上的“手动回滚”按钮；主动降级只能重新上传旧固件。
- 上传中断/写入失败会 abort，启动分区未切换，重启仍进入旧固件；写一半掉电同样由 otadata 保证仍启动旧固件（新分区不完整不会被选中）。

### 6.4 ⚠️ 静态分析发现：OTA handler 可能未注册（需实测）

- `start_webserver()` 把 `config.max_uri_handlers` 设为 **14**（`http_server.c:3922`），但 WiFi 上行构建实际注册 **15** 个 handler（`:3947-3973`）：`/`(GET)、`/`(POST)、`/config`、`/mappings`、`/firewall`、`/scan`、`/vpn`、`/setup`、`/favicon.png`、`/style.css`、`/i18n.js`、`/api/config-export`、`/api/config-import`、`/api/vpn-import`、`/api/ota-upload`。
- ESP-IDF v5.5 `httpd_register_uri_handler()` 在槽位耗尽时返回 `ESP_ERR_HTTPD_HANDLERS_FULL` 并打印 `no slots left for registering handler`；本仓库调用处**不检查返回值**。
- 按注册顺序，第 15 个 `/api/ota-upload` 很可能注册失败 → 该构建下 OTA 上传 POST 会 404，前端表现为 `Upload failed`/`Connection error`。以太网上行构建只注册 13 个，不受影响。
- 版本追溯：`b394aaf` 时 13 个 handler / 上限 14（正常）；合并上游 v2.5.0 + SSH 的 `0f3fa74` 后变为 15 个，但 `max_uri_handlers` 仍为 14，此后未调整。
- **结论状态：需实测**（看启动日志是否出现 `no slots left`，或直接在设备上 POST 该端点）。说明书在确认前不应把“Web OTA”写成对全部 WiFi 型号可用；若确认属实现缺陷，应反馈代码修复（将 `max_uri_handlers` 提到 ≥15）。

---

## 7. `/api/*` 端点与其它服务的 Web 入口

### 7.1 API 清单

所有 API 均为 `POST`；无 GET/REST 查询接口。鉴权：设置 Web 密码时要求有效会话，否则 403（`httpd_resp_send_err`，纯文本 `Not authenticated`）；CSRF 规则见 4.5。

| 端点 | 请求 | 成功响应 | 失败响应（均为 HTTP 200 + JSON，除非注明） |
|---|---|---|---|
| `/api/config-export` | 可选 JSON `{"pass":"..."}`（<256B） | `application/json` 附件 `esp32_nat_config.json`；明文数组或加密信封 | 403 CSRF/未登录；500 `Export failed` / `Encryption failed`（文本） |
| `/api/config-import` | 原始 JSON ≤16384B；加密时请求头 `X-Config-Pass` | `{"ok":true,"msg":"Config imported. Rebooting..."}` | `{"ok":false,"msg":"Invalid body size"}` / `"Encrypted config requires passphrase"` / `"Decryption failed: wrong passphrase or corrupt file"` / `"Import failed: invalid JSON"` |
| `/api/vpn-import` | 原始 WireGuard `.conf` 文本，1–4096B | `{"ok":true,"msg":"WireGuard config imported. Rebooting..."}` | `{"ok":false,"msg":"Invalid body size"}` / `{"ok":false,"msg":"Import failed: need PrivateKey, PublicKey, Endpoint and Address"}` |
| `/api/ota-upload` | 原始 `.bin`，1B–分区大小 | `{"ok":true,"msg":"Firmware updated! Rebooting..."}` | `{"ok":false,"msg":<见 6.2 各条>}`；403 鉴权/CSRF、408 超时、500 OOM（文本） |

### 7.2 Web 上的其它功能入口

| 功能 | Web 入口 | 说明 |
|---|---|---|
| **PCAP 抓包** | `/config` → Packet capture | 可设模式/快照长度、看客户端连接与丢包计数；抓包数据流不在 Web 上，而是 **TCP 19000** 端口的 PCAP 流（`nc <上行IP> 19000 \| wireshark -k -i -`）；设置不持久化 |
| **SSH 远程控制台** | `/config` → Remote console | 开关、端口、绑定接口、空闲超时、状态/Kick、主机密钥指纹；密码复用 Web 密码；无 Web 密码时 SSH 拒绝所有登录（banner 提示先设置密码）；默认端口 22、默认关闭、默认仅绑定 AP、空闲超时默认 300 秒 |
| **MQTT / Home Assistant** | **无 Web 入口** | 代码中仅见 NVS 键 `mqtt_en/mqtt_uri/mqtt_user/mqtt_pass/mqtt_intv` 由 `components/mqtt_ha` 读取；Web 侧唯一相关点是明文导出排除 `mqtt_pass`。这些键由谁写入**未明确**（控制台命令表中未找到 MQTT 命令）；说明书不应描述“Web 可配置 MQTT” |
| Syslog / OLED | **无 Web 入口** | 仅控制台/编译期配置（本次未展开） |
| 语言切换 | 所有页面顶栏按钮 | 见第 2 节 |
| 重启 | `/config` → Reboot now | 无独立 API |
| 状态/扫描/映射/防火墙/VPN | 各 HTML 页面 | 无 JSON API |

---

## 8. NVS 参数访问（Web 相关）

### 8.1 访问函数

声明见 `include/wifi_config.h:96-109`，实现在 `components/cmd_router/cmd_router.c:199-315`；命名空间 `PARAM_NAMESPACE = "esp32_nat"`（`router_config.h:16`），键名 ≤15 字符。

| 函数 | 行为 |
|---|---|
| `get_config_param_str(char *name, char **param)` | 打开 NVS、按需 `malloc` 字符串并返回；键不存在返回 `ESP_ERR_NVS_NOT_FOUND`；调用方负责 `free`；日志中 `passwd/ap_passwd/vpn_privkey/vpn_psk/web_password/mqtt_pass/rc_hostkey` 显示为 `<hidden>` |
| `get_config_param_int(char *name, int *param)` | 读 i32；不存在返回错误 |
| `get_config_param_blob(char *name, uint8_t **blob, size_t blob_len)` | 读取严格等于 `blob_len` 的 blob，长度不符返回 `ESP_ERR_NVS_INVALID_LENGTH`；调用方 `free` |
| `set_config_param_str/int/blob(...)` | 打开读写 → 设置 → **立即 commit** → 关闭；成功返回 `ESP_OK` |

Web 处理器通过 `get_*` 读取渲染值，通过 `set_*` 或 `cmd_router.c` 里的 `set_ap/set_sta/set_sta_static/set_hostname` 等封装写入；配置导出/导入（第 5 节）绕过这些函数直接操作整个命名空间。

### 8.2 Web 涉及的主要 NVS 键

| 键 | 类型/格式 | 写入入口 | 备注 |
|---|---|---|---|
| `web_password` | 字符串 `salt:hash` | 首页密码表单（已登录或当前未设密码） | 空=关闭保护 |
| `web_bind` | i32 位掩码 | `/config` Danger zone（或控制台） | 立即生效 |
| `web_disabled` | 字符串 `"0"`/`"1"` | 仅 Web 写 1；恢复用控制台 | 重启生效 |
| `web_port` | i32 | 仅控制台 `web_ui port` | 重启生效，默认 80 |
| `ap_ssid`、`ap_passwd`、`ap_ip`、`ap_dns`、`hostname`、`ap_mac`、`ap_hidden`、`ap_authmode`、`ap_disabled`、`ap_nat`、`ap_channel`(仅 ETH) | 字符串/i32 | `/config` AP、`/setup` | AP IP 换网段会清空保留与转发 |
| `ssid`、`passwd`、`ent_username`、`ent_identity`、`eap_method`、`ttls_phase2`、`cert_bundle`、`no_time_chk`、`mac`(STA MAC)、`sta_band`(仅 C5) | 字符串/i32 | `/config` STA、`/setup` | — |
| `static_ip`、`subnet_mask`、`gateway_addr` | 字符串 | `/config` Static IP、`/setup` | 空=DHCP |
| `rc_enabled`、`rc_port`、`rc_bind`、`rc_timeout`、`rc_hostkey` | u8/u16/u32/blob | `/config` Remote console 经 `remote_console` API | `rc_hostkey` 属密钥 |
| `ant_gpio`、`ant_en`、`ant_sel` | i32 | `/config` Antenna | 立即生效 |
| `ap_known_only` | i32 | `/mappings` 开关 | 仅新连接生效 |
| `dhcp_res` | blob | `/mappings` 增删保留 | 见 `main/dhcp_manager.c` |
| `portmap_tab` | blob | `/mappings` 端口转发 | 见 `main/portmap.c` |
| `acl_0`…`acl_3` | blob（每表 16 条） | `/firewall` | 见 `components/acl/acl_nvs.c` |
| `vpn_enabled`、`vpn_privkey`、`vpn_pubkey`、`vpn_psk`、`vpn_endpoint`、`vpn_port`、`vpn_ip`、`vpn_mask`、`vpn_dns`、`vpn_ka`、`vpn_mtu`、`vpn_ks`、`vpn_rall` | 字符串/i32 | `/vpn`、`/api/vpn-import` | `vpn_privkey`/`vpn_psk` 属密钥 |
| PCAP 模式、Snaplen | —（仅 RAM） | `/config` Packet capture | 重启丢失 |
| `mqtt_en`、`mqtt_uri`、`mqtt_user`、`mqtt_pass`、`mqtt_intv` | 各自类型 | **Web 无入口；写入方未明确** | 明文导出排除 `mqtt_pass` |

---

## 9. 可访问性与移动端要点

### 9.1 无障碍（A11y）

- 语义结构：`<header class='topbar'>`、`<main id='container'>`、`<footer class='foot'>`，每页唯一 `h1`，卡片用 `h2`，表单/表格使用 `th`/`thead`/`tbody`。
- 表单控件几乎都有 `aria-label`（SSID、密码、端口、MAC 等）；导航容器 `aria-label="Sections"`；品牌链接有中文可翻译的 `aria-label`。注意：`form-table` 左侧字段名是普通 `<td>` 文本而非 `<label for>`，与控件的关联依赖输入框自身的 `aria-label`。
- 键盘焦点：输入框/下拉/文本域 `:focus` 2px 绿色描边；链接、按钮、复选框、导航块、语言按钮、退出链接用 `:focus-visible` 2px 描边（`theme.css:247-300`）。
- 错误弹窗：`role="dialog"`、`aria-modal="true"`、`aria-labelledby`/`aria-describedby`；打开后焦点移到 `OK`；按 `Esc` 关闭；关闭时用 `history.replaceState` 清理 `?error`。**不是原生 `<dialog>`，未实现焦点陷阱/背景滚动锁定**。
- 危险操作使用浏览器原生 `confirm()`（收紧 Web 访问接口、禁用 Web 界面、开启 known-only 白名单这三处），文案经 `t()` 翻译；删除规则/清空列表**没有**二次确认。
- 扫描页自动刷新可暂停（`?paused=1`），满足 WCAG 2.2.2“暂停/停止/隐藏”。
- 密码登录提供隐藏 `username=admin` 字段和 `autocomplete` 属性，兼容 iOS/Safari/密码管理器自动填充。
- 状态不只靠颜色：状态词同时给出文字（如 `Connected`/`Disconnected`），色值仅作辅助。
- 语言切换按钮 `aria-label` 双语；中文模式更新 `<html lang="zh-CN">`。
- 未发现：跳过导航链接（skip link）、`prefers-reduced-motion` 适配、暗色模式。

### 9.2 响应式与移动端

| 断点/项 | 行为 |
|---|---|
| 基础 | 单列，最大宽 700px，居中；`THEME.md` 声称 360–1200px 可用 |
| `min-width: 561px` | 数据表首/末列增加左右内边距 |
| `max-width: 560px` | 顶栏/容器内边距缩小；`h1` 27→23px；表单标签与输入框改为**上下堆叠**；数字输入固定 120px 宽；**所有文本类输入/下拉/textarea 字号强制 16px**（防 iOS 聚焦自动放大）；数据表紧凑化；隐藏 `traffic-col/col-idx/col-sport/col-dport/col-hits` 列；端口转发表改 `table-layout:fixed` 并固定 6 列百分比宽度 |
| `max-width: 380px` | 隐藏品牌名文字（保留图标），缩小退出按钮 |
| 表格 | `.table-scroll` 横向滚动，`tabindex='0'` 可键盘滚动并带焦点环；手机端长设备名/SSID 允许换行，MAC/IP 不拆行 |
| 触控 | 按钮高 36px（表格内 30px）、导航块最小高 46px、复选框/单选 16px——部分按钮低于 44px 的通用触控建议（事实陈述，非缺陷结论） |
| 其它 | `viewport` 标准元标签；无外部字体/图标请求，弱网/离线可用；样式与脚本走 ETag，扫描页反复刷新不会重复下载约 50KB 资源 |

---

## 10. 状态文案对照（说明书可直接引用）

> 文案来自 `pages/*.h`、`http_server.c` 与 `i18n/zh.json`；英文为代码原文，中文为词典/规则译文。注意：代码中**没有“连接中 / Connecting”状态**；最接近的是 VPN 的 `Handshake pending`（握手中）和 SSH 的 `Authenticating...`（认证中…）。`Disconnected` 译为“未连接”，不是“断开”。

### 10.1 连接/运行状态

| 英文原文 | 中文 | 出现位置 |
|---|---|---|
| `Connected` | 已连接 | 首页上行、PCAP Client、VPN |
| `Disconnected` | 未连接 | 首页上行、VPN |
| `WireGuard connected` | WireGuard 已连接 | 首页 VPN 行 |
| `Handshake pending` | 握手中 | 首页 VPN 行、/vpn |
| `Disabled` | 禁用 | AP 禁用、VPN 禁用、SSH 状态、天线禁用 |
| `Not connected` | 未连接 | PCAP Client |
| `Ethernet connected` / `Ethernet disconnected` | 以太网已连接 / 以太网未连接 | 以太网构建首页 |
| `N associated` | N 个客户端 | 首页 Clients 行（规则翻译） |
| `Listening` | 监听中 | SSH 状态 |
| `Authenticating...` | 认证中… | SSH 状态（有连接正在认证） |
| `Scanning...` | 扫描中… | /scan |
| `No networks found` | 未找到网络 | /scan |
| `Hidden network` | 隐藏网络 | /scan |
| `No clients connected` | 暂无客户端连接 | /mappings |
| `No DHCP reservations configured` | 尚未配置 DHCP 保留 | /mappings |
| `No port mappings configured` | 尚未配置端口转发 | /mappings |
| `No rules (all packets allowed)` | 暂无规则（允许所有数据包） | /firewall |
| `Blocked` | 已阻止 | /mappings 黑色名单行 |
| `Allowed N` / `Denied N` / `No match N` | 允许 N / 拒绝 N / 未命中 N | /firewall 统计 |
| `Pool <start> – <end>` | 地址池 … | /mappings |
| `N captured, N dropped` | 已捕获 N，已丢弃 N | 首页 Monitoring |
| `Off` / `On` | 关闭 / 开 | PCAP、Kill switch |
| `Yes (all traffic)` / `No (split tunnel)` | 是（全部流量）/ 否（分流隧道） | /vpn |
| `Active - external antenna` / `Active - on-board antenna` | 使用中 - 外置天线 / 使用中 - 板载天线 | /config 天线 |
| `N/A` | 不适用 | 首页未连接时地址 |
| `Unknown` | 未知 | SSH 异常状态 |

### 10.2 系统/操作提示（JS 与弹窗）

| 英文原文 | 中文（词典或建议写法） | 场景 |
|---|---|---|
| `Settings saved. The device returns in about 10 seconds.` | 设置已保存，设备将在约 10 秒后恢复。 | 重启屏副标题 |
| `The device is rebooting...` | 设备正在重启… | 重启屏默认文案（OTA/导入时会被 JS 覆盖） |
| `The device is rebooting with new firmware.` | 设备正在使用新固件重启。 | OTA 成功 |
| `The device is rebooting to apply the new configuration.` | 设备正在重启以应用新配置。 | 配置导入成功 |
| `Redirecting to the home page...` | 正在跳转到首页… | 重启屏 |
| `Rebooting` | 正在重启 | 重启屏标题 |
| `Firmware updated` | 固件已更新 | OTA 成功标题 |
| `Uploading... N%` | 上传中… N% | OTA 进度（规则翻译） |
| `Select a firmware file first.` / `Please select a .bin file` | 请先选择固件文件。 / 请选择 .bin 文件 | OTA 前置校验 |
| `Upload failed` / `Connection error` | 上传失败 / 连接错误 | OTA 失败 |
| `No password protection` | 未设置密码保护 | 首页警告 |
| `Please log in to access that page.` | 请登录后再访问该页面。 | 未登录跳转提示 |
| `Logged out successfully.` | 已退出登录。 | 退出后 |
| `Incorrect password.` | 密码错误。 | 登录失败 |
| `Too many failed logins. Try again in N s.` | 失败次数过多，请 N 秒后再试。 | 退避中 |
| `Passwords do not match.` | 两次输入的密码不一致。 | 改密失败 |
| `Not authorized to change password.` | 无权修改密码。 | 改密未授权 |
| `Config imported` / `Config imported. Rebooting...` | 配置已导入 / 配置已导入，正在重启… | 导入 |
| `Import failed: invalid JSON` | 导入失败：JSON 无效 | 导入失败 |
| `Encrypted config requires passphrase` | 加密配置需要口令 | 导入加密文件未填口令 |
| `Decryption failed: wrong passphrase or corrupt file` | 解密失败：口令错误或文件损坏 | 解密失败 |
| `Downloaded (plain).` / `Downloaded (encrypted).` | 已下载（明文）。 / 已下载（加密）。 | 导出成功 |
| `WireGuard config imported. Rebooting...` | WireGuard 配置已导入，正在重启… | VPN 导入成功 |
| `Import failed: need PrivateKey, PublicKey, Endpoint and Address` | 导入失败：需要 PrivateKey、PublicKey、Endpoint 和 Address | VPN 导入失败 |
| `Restricting access may lock you out. Continue?` | 限制访问可能导致你无法再进入网页界面，继续？ | 危险区确认 |
| `Interface disabled` | 网页界面已禁用 | 禁用后整页 |
| `Firmware validation failed: ...` / `Wrong chip type ...` | 固件校验失败：… / 芯片型号不匹配… | OTA 失败（规则翻译） |
| `No OTA partition found` / `Firmware too large for partition` / `Invalid firmware file (bad magic)` | 未找到 OTA 分区 / 固件超出分区容量 / 固件文件无效（magic 错误） | OTA 失败 |

---

## 11. 待确认 / 未明确清单

1. **OTA 端点注册槽位不足**（第 6.4 节）：WiFi 构建 15 个 handler vs `max_uri_handlers=14`，静态分析推断 `/api/ota-upload` 可能未注册；需实测确认。
2. **MQTT 配置入口**：Web 无入口，仓库内也未找到设置 `mqtt_*` 键的控制台命令；由何工具写入未明确。
3. **端口转发的服务端端口范围校验**缺失（只依赖 HTML min/max），是否视为预期行为未明确。
4. **端口映射表容量**：代码引用 `IP_PORTMAP_MAX`，但本仓库未定义该宏，数值未明确（应由 lwIP 配置给出）。
5. **`/firewall` 表单“top of list”与实际追加行为不一致**（第 3.6 节），说明书不应承诺置顶。
6. `/started` 路由不存在（第 1.1 节）。
7. `http_404_error_handler` 已定义但未注册（第 1.1 节）。
8. 页面 GET 表单导致密码/私钥进入 URL 与日志（第 4.6 节）——属安全设计现状，是否会在后续版本改为 POST 未明确。
9. Web 管理面无 HTTPS（第 4.4 节）。
10. 明文配置备份恢复后密钥被清空（第 5.3 节）——是设计取舍还是缺陷未明确，说明书写“注意”即可。

---

### 附：主要代码位置索引

- 路由/会话/认证：`components/http_server/http_server.c:193-443、1287-1665、3915-4090`
- 页面模板：`components/http_server/pages/page_{index,config,mappings,firewall,vpn,setup,scan}.h`、`theme.h`
- 主题与 i18n：`components/http_server/theme.css`、`THEME.md`、`i18n/i18n.js`、`i18n/zh.json`
- HTML 转义/资产：`http_server.c:82-89、1159-1285`
- 配置导出/导入：`http_server.c:444-945`
- VPN 导入：`http_server.c:949-1005`
- OTA：`http_server.c:1007-1151`、`main/esp32_nat_router.c:1290-1300`、`partitions_example.csv`、`sdkconfig.defaults:60`
- 密码/退避：`components/cmd_router/cmd_router.c:1169-1345`、`include/web_password.h`
- SSH：`components/remote_console/remote_console.c:496-643`
- PCAP：`components/pcap_capture/pcap_capture.c:26-410`
- Web 启动/绑定/强制门户：`main/esp32_nat_router.c:1663-1699`、`http_server.c:115-188、3976-4090`
