#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cover page and front matter (document information, preface, TOC markers)."""
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from docx_kit import (
    ACCENT, ACCENT_DARK, INK, BODY, BODY_SOFT, GRAY, GRAY_LIGHT, RULE,
    PANEL, PANEL_SOFT, WHITE, FONT_LATIN, FONT_EA, TEXT_W_CM,
    cell_text, cell_margins, set_table_width, table_borders, shade_cell,
    set_row_height, para_border, set_run_font, rich_runs, cant_split,
)

VERSION = "v2.5.0"
DOC_VERSION = "V1.0"
DOC_DATE = "2026 年 11 月"
BRAND = "MetaMate-Router"
PRODUCT = "MetaMate Router"
PRODUCT_CN = "智能路由器"


def _banner(m):
    from docx.enum.table import WD_TABLE_ALIGNMENT as A
    t = m.doc.add_table(rows=1, cols=2)
    t.alignment = A.CENTER
    set_table_width(t, TEXT_W_CM, [11.0, 5.6])
    table_borders(t, color=RULE, sz=4, inside_h=False, inside_v=False)
    cell_margins(t, top=50, bottom=50, left=110, right=110)
    left, right = t.rows[0].cells
    left.text = ""
    p = left.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run()
    r.add_picture("build/assets/logo.png", width=Cm(0.5))
    r = p.add_run("  " + BRAND)
    set_run_font(r, size=13, bold=True, color=ACCENT, spacing_pt=0.4)
    r = p.add_run("   ·   " + PRODUCT_CN)
    set_run_font(r, size=9, color=GRAY)
    cell_text(right, "使用说明书", size=9.5, color=GRAY, align="right")
    right.paragraphs[0].paragraph_format.line_spacing = 1.0
    return t


def _rule(m, space_before=0, space_after=0):
    p = m.doc.add_paragraph()
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = Pt(6)
    para_border(p._p, bottom=(ACCENT, 18, 0))
    r = p.add_run("")
    set_run_font(r, size=1)
    return p


def _hero(m):
    t = m.doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_width(t, TEXT_W_CM, [TEXT_W_CM])
    tblPr = t._tbl.tblPr
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    borders = OxmlElement("w:tblBorders")
    for edge, val, color, sz in (
            ("top", "nil", RULE, 4), ("bottom", "nil", RULE, 4),
            ("right", "nil", RULE, 4), ("left", "single", ACCENT, 36),
            ("insideH", "nil", RULE, 4), ("insideV", "nil", RULE, 4)):
        e = OxmlElement("w:" + edge)
        e.set(qn("w:val"), val)
        e.set(qn("w:sz"), str(sz))
        e.set(qn("w:space"), "0")
        e.set(qn("w:color"), color)
        borders.append(e)
    tblPr.append(borders)
    cell_margins(t, top=260, bottom=260, left=340, right=240)
    cell = t.rows[0].cells[0]
    shade_cell(cell, PANEL)
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run("ESP32-S3  ·  WIFI NAT ROUTER")
    set_run_font(r, size=8.5, bold=True, color=ACCENT, spacing_pt=1.4)
    p = cell.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run("产品说明书")
    set_run_font(r, size=40, bold=True, color=INK)
    p = cell.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.2
    r = p.add_run("软硬一体的 WiFi NAT 路由器")
    set_run_font(r, size=14, color=BODY_SOFT)
    return t


def _doc_info_table(m):
    t = m.doc.add_table(rows=2, cols=3)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_width(t, TEXT_W_CM, [5.53, 5.53, 5.54])
    table_borders(t, color=RULE, sz=4, inside_h=True, inside_v=False)
    cell_margins(t, top=70, bottom=70, left=100, right=100)
    hdr = ["适用固件", "文档版本", "更新日期"]
    val = [VERSION, DOC_VERSION, DOC_DATE]
    set_row_height(t.rows[0], 0.55)
    set_row_height(t.rows[1], 0.62)
    for i, txt in enumerate(hdr):
        c = t.rows[0].cells[i]
        shade_cell(c, "F4F3EE")
        cell_text(c, txt, size=9, color=GRAY, align="center")
    for i, txt in enumerate(val):
        c = t.rows[1].cells[i]
        cell_text(c, txt, size=9.5, bold=True, color=INK, align="center")
    return t


def cover(m):
    m.spacer(10)
    m.spacer(10)
    _banner(m)
    _rule(m, space_before=10, space_after=0)
    m.spacer(18)
    _hero(m)
    m.spacer(14)
    m.figure("build/assets/ui_index.png", 10.6, caption=None, border=True,
             space_after=2)
    for text, size, color, after in (
            ("WiFi 上行  ·  WireGuard VPN", 10.5, GRAY, 4),
            ("开箱即用，中英双语 Web 管理界面", 10.5, GRAY, 6),
            ("界面截图与外观仅为示意，实际以产品为准。", 7.5, GRAY_LIGHT, 0)):
        p = m.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(after)
        p.paragraph_format.line_spacing = 1.25
        r = p.add_run(text)
        set_run_font(r, size=size, color=color)
    m.spacer(16)
    _doc_info_table(m)
    m.spacer(14)
    p = m.doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.35
    rich_runs(p, "本手册适用于 MetaMate Router（ESP32-S3）v2.5.0 及后续兼容版本。"
                 "首次使用前，请阅读“使用前必读”与第 7 章“使用注意事项”。",
              size=7.5, color=GRAY_LIGHT)


# --------------------------------------------------------------------------
# Front matter
# --------------------------------------------------------------------------
def _front_heading(m, cn, en):
    p = m.doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(10)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run(cn)
    set_run_font(r, size=19, bold=True, color=INK)
    r = p.add_run("  " + en)
    set_run_font(r, size=8.5, color=GRAY_LIGHT, spacing_pt=1.0)
    return p


def _sub_heading(m, text):
    p = m.doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, size=14, bold=True, color=INK)
    return p


def _info_table(m, rows):
    t = m.doc.add_table(rows=len(rows), cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_width(t, TEXT_W_CM, [4.4, 12.2])
    table_borders(t, color=RULE, sz=4, inside_h=True, inside_v=False)
    cell_margins(t, top=70, bottom=70, left=110, right=110)
    for i, (k, v) in enumerate(rows):
        cant_split(t.rows[i])
        c0, c1 = t.rows[i].cells
        shade_cell(c0, "F4F3EE")
        cell_text(c0, k, size=9, bold=True, color=GRAY)
        cell_text(c1, v, size=9, color=BODY)
    return t


def front_matter(m):
    _rule(m, space_before=0, space_after=8)
    _front_heading(m, "文档信息", "DOCUMENT INFORMATION")
    _info_table(m, [
        ("产品名称", "MetaMate Router（ESP32-S3 智能路由器整机）"),
        ("产品类型", "软硬件一体的 WiFi NAT 路由器（整机）"),
        ("核心硬件", "ESP32-S3 双核 240 MHz · 8 MB Flash · 8 MB PSRAM"),
        ("适用固件", f"{VERSION}"),
        ("文档版本", DOC_VERSION),
        ("发布日期", DOC_DATE),
        ("适用读者", "MetaMate Router 用户、家庭与小型办公网络管理员、"
                     "IoT 与研发调试人员"),
    ])

    _sub_heading(m, "前言")
    m.p("MetaMate Router 是一台面向小型网络的 WiFi NAT 路由器。设备出厂预装"
        "经过验证的固件与界面，接通电源、连上热点即可通过浏览器完成全部配置，"
        "不需要服务器、不需要安装任何软件。")
    m.p("设备一侧作为 AP 提供 Wi-Fi 接入，另一侧通过 WiFi 或 WireGuard 隧道连接"
        "上级网络，在三层完成 IP 路由、DHCP 与地址转换。客户端拿到的是独立的 "
        "192.168.4.0/24 网段，与上级网络彼此隔离，因此可以给访客或 IoT 设备单独"
        "开一个网络，也可以把企业级 WPA2-Enterprise 无线网络转换成普通 WPA-PSK "
        "网络给简单设备使用。")
    m.p("本手册按照“认识产品 → 首次上手 → Web 界面 → 命令行 → 功能详解 → "
        "固件升级 → 注意事项 → 参数附录”的顺序编写。第一次使用时，建议先读第 1、2 章"
        "并完成一次可用性验证；日常维护时可直接查阅第 3 章（Web 界面）、第 4 章"
        "（命令行）与第 7 章（注意事项）。")

    _sub_heading(m, "阅读约定")
    m.bullets([
        "**产品名称**：文中“路由器”“设备”“本机”“本产品”均指 MetaMate Router；"
        "`AP` 指设备提供的接入点接口，`STA` 指设备作为客户端连接上级 WiFi 的接口。",
        "**默认网段**：AP 侧默认 `192.168.4.1/24`，DHCP 地址池为 "
        "`192.168.4.2 – 192.168.4.101`（最多 100 个租约），出厂热点名为 "
        "`MetaMate_Router`（可在配置页改为自定义名称）。文中提到的 IP 地址如无"
        "特别说明，均指这些默认值。",
        "**命令与字段**：以等宽字体显示的内容（如 `show status`、`/api/status`、"
        "`NVS` 键名）表示控制台命令、接口路径或代码标识，可直接输入或检索。",
        "**界面截图**：文中的界面截图均为 v2.5.0 的简体中文界面，页面里的 SSID、"
        "MAC、流量等为示例数据，仅用于说明字段含义；Web 界面也支持 English，"
        "两种语言的布局完全一致。界面与外观仅作说明，实际以产品为准。",
    ])

    m.callout("note", "使用前必读", [
        "• 本产品是**路由器**，不是无线扩展器：AP 与上行处于不同网段，"
        "客户端经过 NAT 访问上级网络。",
        "• 一台设备同时连接的 WiFi 客户端默认最多 **8 个**，每个客户端约占 5 KB RAM，"
        "请据此规划网络规模。",
        "• 首次上电后设备会开启**开放热点** `MetaMate_Router`，任何人在附近都能连入并"
        "打开配置页；请在现场部署前为 AP 设置密码，并为 Web 界面设置访问密码。",
        "• Web 界面、抓包、WireGuard、SSH 控制台、WPA2-Enterprise 与 MQTT 都会额外占用"
        "数 KB RAM，全部同时开启很可能耗尽设备的可用内存。",
    ])

    m.p("本手册使用三种提示块：**注意**表示可能影响使用体验或导致配置丢失，"
        "**警告**表示可能造成设备损坏或数据风险，**提示**表示推荐做法或可选优化。")

    _sub_heading(m, "技术支持与售后")
    m.p("如需技术支持或售后服务，请联系购买渠道或随产品提供的售后联系方式。"
        "提交问题时请附上设备底部标签上的序列号、固件版本与构建日期"
        "（Web 界面页脚或 `show ota`）、`show status` 的输出以及复现步骤。")
    m.p("保修范围与售后条款以购买时随附的说明为准。请勿自行拆机、改装或刷写"
        "非官方渠道提供的固件，由此导致的故障不在保修范围内。")
