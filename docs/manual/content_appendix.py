#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Appendix — 持久化参数、术语表、修订记录"""
from docx_kit import TEXT_W_CM


def build(m):
    m.h1("", "附录 A　持久化配置参数")
    m.p("全部配置保存在 NVS 命名空间 `esp32_nat` 中，键名不超过 15 个字符。"
        "下表按功能分组列出 78 个参数的类型、出厂默认值与含义，"
        "可作为配置备份内容与命令行参数的对照表。")
    m.note("提示：抓包的模式与快照长度不在 NVS 中（重启恢复默认）；"
           "MSS 钳制与 Path MTU 由 VPN 的 MTU 派生，没有独立参数；"
           "`eap_method` 只被保存与显示，实际 EAP 方法由 ESP-IDF 协商。")

    m.h2("A.1", "系统、身份与显示")
    m.table(
        "表 A-1　系统与身份",
        ["键名", "类型", "出厂默认", "说明"],
        [
            ["`hostname`", "str", "`esp32-nat-router`", "主机名，同时用于 mDNS 名"],
            ["`tz`", "str", "UTC", "时区（POSIX TZ 字符串）"],
            ["`log_level`", "u8", "2（warn）", "全局日志级别 0–5"],
            ["`mac`", "blob 6B", "芯片默认", "覆写 STA 的 MAC"],
            ["`ap_mac`", "blob 6B", "芯片默认", "覆写 AP 的 MAC"],
            ["`wifi_cc`", "str", "`01`", "WiFi 国家码"],
            ["`tx_power`", "i32", "0（最大）", "最大发射功率 2–20 dBm"],
            ["`ant_gpio` / `ant_en`", "i32", "−1", "天线选择 GPIO / 使能 GPIO"],
            ["`ant_sel`", "i32", "0", "0 = 板载，1 = 外置"],
            ["`rf_switch`", "i32", "0", "C6 旧键，映射到 GPIO14 + GPIO3"],
            ["`cstats_en`", "i32", "0", "每客户端流量统计开关"],
            ["`wd_s`", "i32", "0", "上行断线看门狗秒数，0 关闭"],
            ["`led_gpio` / `led_low` / `ls_gpio`", "i32", "−1 / 0 / −1",
             "状态 LED GPIO、低有效标志、灯带数据脚"],
            ["`oled_en` / `oled_sda` / `oled_scl`", "i32", "0 / 17 或 5 / 18 或 6",
             "OLED 开关与 I2C 引脚（仅 C3/S3）"],
        ],
        widths=[4.6, 1.8, 3.6, 6.6], size=8.5,
    )

    m.h2("A.2", "上行 WiFi 与企业级认证")
    m.table(
        "表 A-2　上行 WiFi",
        ["键名", "类型", "出厂默认", "说明"],
        [
            ["`ssid`", "str", "空", "上行 WiFi 名称，空表示未配置"],
            ["`passwd`", "str", "空", "上行密码；企业级时作为 EAP 密码（敏感）"],
            ["`ent_username` / `ent_identity`", "str", "空", "EAP 用户名与身份"],
            ["`eap_method`", "i32", "0（Auto）", "0 Auto / 1 PEAP / 2 TTLS / 3 TLS"],
            ["`ttls_phase2`", "i32", "0（MSCHAPv2）", "0 MSCHAPv2 / 1 MSCHAP / 2 PAP / 3 CHAP"],
            ["`cert_bundle` / `no_time_chk`", "i32", "0 / 0", "使用 CA 证书包 / 跳过时间校验"],
            ["`static_ip` / `subnet_mask` / `gateway_addr`", "str", "空",
             "静态地址三件套，全部非空才启用"],
            ["`sta_band`", "i32", "0（自动）", "仅 C5：0 自动 / 1 2.4G / 2 5G"],
        ],
        widths=[5.4, 1.6, 3.0, 6.6], size=8.5,
    )

    m.h2("A.3", "AP、DHCP 与防火墙")
    m.table(
        "表 A-3　AP 与转发控制",
        ["键名", "类型", "出厂默认", "说明"],
        [
            ["`ap_ssid` / `ap_passwd`", "str", "`ESP32_NAT_Router` / 空",
             "热点名称与密码（密码为空或 <8 位即开放网络）"],
            ["`ap_ip`", "str", "`192.168.4.1`", "AP 地址，网段固定 /24"],
            ["`ap_disabled`", "i32", "0", "1 = 关闭 AP 接口"],
            ["`ap_nat`", "i32", "1", "1 = NAT，0 = 纯路由模式"],
            ["`ap_hidden`", "i32", "0", "隐藏 SSID"],
            ["`ap_authmode`", "i32", "0", "0 WPA2/WPA3，1 仅 WPA2，2 仅 WPA3"],
            ["`ap_channel`", "i32", "0（自动）", "仅以太网变体：固定信道 1–13"],
            ["`ap_known_only`", "i32", "0", "仅允许有固定地址的客户端连接"],
            ["`dhcp_res`", "blob", "空表", "DHCP 保留与黑名单表（10 条 / C3、C5 为 7 条）"],
            ["`portmap_tab`", "blob", "空表", "端口转发表（32 条）"],
            ["`acl_0` … `acl_3`", "blob", "空表", "四个方向的 ACL 规则，各 16 条"],
            ["`sta_ttl`", "i32", "0（不改写）", "固定 TTL，0–255"],
            ["`ap_dns`", "str", "空（跟随上游）", "下发给客户端的 DNS"],
        ],
        widths=[5.4, 1.6, 3.2, 6.4], size=8.5,
    )

    m.h2("A.4", "WireGuard VPN")
    m.table(
        "表 A-4　VPN 参数",
        ["键名", "类型", "出厂默认", "说明"],
        [
            ["`vpn_enabled`", "i32", "0", "VPN 总开关"],
            ["`vpn_privkey` / `vpn_psk`", "str", "空", "私钥与预共享密钥（敏感）"],
            ["`vpn_pubkey` / `vpn_endpoint`", "str", "空", "对端公钥与地址"],
            ["`vpn_port`", "i32", "51820", "对端 UDP 端口"],
            ["`vpn_ip` / `vpn_mask`", "str", "空 / `255.255.255.0`", "隧道地址与掩码"],
            ["`vpn_dns`", "str", "空", "隧道 DNS，启用时优先于 AP DNS"],
            ["`vpn_ka`", "i32", "0（关闭）", "保活间隔（秒）"],
            ["`vpn_mtu`", "i32", "1420", "隧道 MTU，1280–1420；派生 MSS 与 Path MTU"],
            ["`vpn_ks`", "i32", "1（开）", "kill switch"],
            ["`vpn_rall`", "i32", "1（全流量）", "0 = 分流隧道"],
        ],
        widths=[4.6, 1.6, 3.6, 6.8], size=8.5,
    )

    m.h2("A.5", "Web、SSH、MQTT 与日志")
    m.table(
        "表 A-5　管理与服务参数",
        ["键名", "类型", "出厂默认", "说明"],
        [
            ["`web_disabled`", "str", "`0`", "`1` = 禁用 Web 界面"],
            ["`web_port`", "i32", "80", "Web 监听端口"],
            ["`web_bind`", "i32", "AP + 上行 + VPN", "允许访问 Web 的接口位掩码"],
            ["`web_password`", "str", "空（无密码）", "Web 与 SSH 共用的密码哈希（敏感）"],
            ["`rc_enabled` / `rc_port`", "u8 / u16", "0 / 22", "SSH 开关与端口"],
            ["`rc_bind`", "u8", "0x01（仅 AP）", "允许连接 SSH 的接口"],
            ["`rc_timeout`", "u32", "300", "空闲超时（秒），0 = 不限"],
            ["`rc_hostkey`", "blob 32B", "自动生成", "SSH 主机私钥（敏感）"],
            ["`mqtt_en` / `mqtt_uri`", "i32 / str", "0 / 空", "MQTT 开关与 Broker 地址"],
            ["`mqtt_user` / `mqtt_pass`", "str", "空", "Broker 凭据（密码敏感）"],
            ["`mqtt_intv`", "i32", "30", "状态发布间隔 5–3600 秒"],
            ["`syslog_en` / `syslog_srv` / `syslog_port`", "u8 / str / u16", "0 / 空 / 514",
             "远程日志开关、服务器与端口"],
        ],
        widths=[5.6, 1.8, 2.8, 6.4], size=8.5,
    )
    m.p("标记为“敏感”的 7 个键（`passwd`、`ap_passwd`、`web_password`、`vpn_privkey`、"
        "`vpn_psk`、`mqtt_pass`、`rc_hostkey`）在明文配置备份中会被排除；"
        "使用加密备份才能完整迁移。")

    # ------------------------------------------------------------------
    m.h1("", "附录 B　术语表")
    m.table(
        "表 B-1　术语与缩写",
        ["术语", "含义"],
        [
            ["AP（Access Point）", "接入点。本固件中指设备对外发出的热点接口"],
            ["STA（Station）", "客户端。本固件中指设备连接上游 WiFi 时扮演的角色"],
            ["上行 / 下游", "上行指通往互联网的一侧（WiFi STA、以太网或 VPN）；"
                            "下游指接入设备的客户端一侧"],
            ["NAT / NAPT", "网络地址转换 / 网络地址端口转换。把内网地址改写为上行地址"],
            ["DHCP 保留", "按 MAC 固定分配 IP，或把某台设备加入黑名单"],
            ["ACL", "访问控制列表，本手册中即防火墙规则"],
            ["PCAP", "抓包文件格式，可被 Wireshark 直接打开"],
            ["MSS", "TCP 最大报文段长度，钳制后避免隧道场景的分片问题"],
            ["PMTU / Path MTU", "路径最大传输单元，通过 ICMP Frag Needed 通告对端"],
            ["Kill switch", " VPN 断开时阻断客户端流量，防止流量绕过隧道"],
            ["mDNS", "多播 DNS，用于 `xxx.local` 形式的主机名解析"],
            ["OTA", "在线固件升级，本固件通过 Web 界面完成"],
            ["NVS", "ESP-IDF 的非易失存储，保存全部配置"],
            ["MCP", "Model Context Protocol，本项目中用于让 AI 助手操作路由器"],
            ["变体 / 目标", "同一份源码针对不同芯片或上行方式编译出的固件"],
        ],
        widths=[4.2, 12.4], first_bold=True, size=9,
    )

    # ------------------------------------------------------------------
    m.h1("", "附录 C　文档修订记录")
    m.table(
        "表 C-1　修订记录",
        ["文档版本", "日期", "对应固件", "说明"],
        [
            ["V1.0", "2026 年 11 月", "v2.5.0", "首版。依据 master 分支代码、README 与 Wiki 目录编写，"
                                          "覆盖全部七种变体与 Web/CLI/OTA 功能"],
        ],
        widths=[2.6, 3.4, 3.0, 7.6], first_bold=True, size=9,
    )
    m.p("本手册中的截图、默认值与命令输出基于 v2.5.0 的实际代码与界面整理。"
        "固件规格、默认配置与命令行为可能随版本变化，请以所使用固件的实际表现"
        "与项目最新发布说明为准。")
