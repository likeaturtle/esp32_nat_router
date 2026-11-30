#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the Taobao product-detail image series for MetaMate-Router.

Type is sized for the phone: Taobao shows the detail image at roughly 750 CSS
px wide, so a 1440 px wide board needs body text around 40 px to stay legible
(the same ratio as a classic 750 px design with 21 px text).

Each page is a 1440 px wide typographic board in the manual's visual language
(warm paper, hairline rules, deep-green accent); pages are capped at 3000 px.

    python3 docs/manual/marketing/build_detail_images.py
    -> docs/manual/marketing/out/01-cover.png … 11-service.png

Copy and numbers come from 《产品说明书》 and 《快速上手指南》; regenerate
../build/assets with prep_assets.py first.
"""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
MANUAL = HERE.parent
ASSETS = MANUAL / "build" / "assets"
MEDIA = MANUAL / "media"
OUT = HERE / "out"

W = 1440
M = 110
CW = W - 2 * M          # 1220
MAX_H = 3000

ACCENT = (26, 92, 74)
ACCENT_DARK = (20, 82, 63)
INK = (23, 24, 26)
BODY = (51, 54, 59)
GRAY = (102, 106, 113)
GRAY_LIGHT = (140, 144, 150)
RULE = (227, 226, 220)
RULE_SOFT = (237, 236, 231)
PANEL = (244, 243, 238)
PAPER = (249, 248, 244)
WHITE = (255, 255, 255)
WARN_BG = (251, 240, 238)
DANGER = (179, 38, 30)

# type scale (px at 1440 board width)
T_KICKER = 34
T_H1 = 96
T_SUB = 46
T_CARD_T = 46
T_CARD_B = 37
T_BODY = 39
T_LABEL = 32
T_VALUE = 52
T_CAPTION = 32
T_TABLE = 35
T_TABLE_H = 33

FONT_CANDIDATES = [
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
]

TOK_RE = re.compile(r"[A-Za-z0-9@._:/%+\-\u2013\u2014]+|\s+|.", re.S)
CLOSERS = "，。、；：！？）》」』”’…%"


def font(size, bold=False):
    for path in FONT_CANDIDATES:
        if not Path(path).exists():
            continue
        for index in ((1, 0) if bold else (0, 1)):
            try:
                return ImageFont.truetype(path, size=size, index=index)
            except Exception:
                continue
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    raise RuntimeError("no CJK font found")


class Board:
    def __init__(self, height=3100, bg=WHITE):
        self.im = Image.new("RGB", (W, height), bg)
        self.d = ImageDraw.Draw(self.im)
        self.y = 0
        self.h = height

    # -- text ------------------------------------------------------------
    def text(self, x, y, s, size, color=INK, bold=False, anchor="la"):
        self.d.text((x, y), s, font=font(size, bold), fill=color, anchor=anchor)
        return y + size

    def measure(self, s, size, bold=False):
        return self.d.textlength(s, font=font(size, bold))

    def wrap(self, s, size, width, bold=False):
        """Break CJK anywhere, keep Latin words whole, no leading punctuation."""
        lines, cur = [], ""
        for tok in TOK_RE.findall(s):
            if tok == "\n":
                lines.append(cur.rstrip())
                cur = ""
                continue
            if tok.isspace():
                if cur and self.measure(cur + " ", size, bold) <= width:
                    cur += " "
                elif cur:
                    lines.append(cur.rstrip())
                    cur = ""
                continue
            if tok[0] in CLOSERS and cur:
                cur += tok
                continue
            probe = cur + tok
            if not cur or self.measure(probe, size, bold) <= width:
                cur = probe
            else:
                lines.append(cur.rstrip())
                cur = tok
        if cur.strip():
            lines.append(cur.rstrip())
        return lines

    def para(self, x, y, s, size, color=BODY, width=CW, line=1.55, bold=False):
        lines = self.wrap(s, size, width, bold)
        lh = int(size * line)
        for i, chunk in enumerate(lines):
            self.d.text((x, y + i * lh), chunk, font=font(size, bold),
                        fill=color)
        return y + len(lines) * lh

    # -- shapes ----------------------------------------------------------
    def rule(self, y, color=RULE, x0=M, x1=W - M, width=2):
        self.d.line([(x0, y), (x1, y)], fill=color, width=width)

    def panel(self, box, fill=PANEL, outline=None, radius=22, width=2):
        self.d.rounded_rectangle(box, radius=radius, fill=fill,
                                 outline=outline, width=width)

    def badge(self, cx, cy, text, size=30, fill=ACCENT, fg=WHITE, r=34):
        self.d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill)
        self.text(cx, cy - size * 0.62, text, size, fg, bold=True, anchor="ma")

    # -- page furniture --------------------------------------------------
    def head(self, kicker, title, sub=None, top=92):
        y = top
        self.text(M, y, kicker, T_KICKER, ACCENT, bold=True)
        y += 66
        self.text(M, y, title, T_H1, INK, bold=True)
        y += int(T_H1 * 1.18)
        if sub:
            y = self.para(M, y, sub, T_SUB, GRAY, width=CW - 40, line=1.45)
        y += 40
        self.rule(y)
        self.y = y + 52
        return self.y

    def finish(self, bottom=130):
        h = min(self.y + bottom, MAX_H)
        y = h - 100
        self.rule(y, RULE)
        self.text(M, y + 30, "MetaMate-Router  ·  产品详情", 30, GRAY_LIGHT)
        self.text(W - M, y + 30, "ESP32-S3  ·  v2.5.0", 30, GRAY_LIGHT,
                  anchor="ra")
        return self.im.crop((0, 0, W, h))

    # -- components ------------------------------------------------------
    def steps(self, items, title_size=52, body_size=T_BODY, gap=54, top=None):
        y = self.y if top is None else top
        for i, (title, body) in enumerate(items, 1):
            cx, cy = M + 36, y + 30
            self.badge(cx, cy, str(i), size=30, fill=WHITE, fg=ACCENT, r=34)
            self.d.ellipse((cx - 34, cy - 34, cx + 34, cy + 34),
                           outline=ACCENT, width=3)
            self.text(M + 104, y, title, title_size, INK, bold=True)
            used = self.para(M + 104, y + title_size + 24, body, body_size,
                             BODY, width=CW - 104, line=1.55)
            y = used + gap
        self.y = y
        return y

    def cards(self, items, cols=2, card_h=None, gap=34, top=None,
              title_size=T_CARD_T, body_size=T_CARD_B):
        """Card grid; each row grows to fit its tallest card (no clipped text)."""
        y = self.y if top is None else top
        cw = (CW - gap * (cols - 1)) // cols
        rows = (len(items) + cols - 1) // cols
        base = card_h or 340
        heights = []
        for r in range(rows):
            need = base
            for c in range(cols):
                idx = r * cols + c
                if idx >= len(items):
                    continue
                _, body = items[idx]
                lines = len(self.wrap(body, body_size, cw - 80))
                need = max(need,
                           40 + title_size + 24 + lines * int(body_size * 1.5)
                           + 44)
            heights.append(need)
        for i, (title, body) in enumerate(items):
            r, c = divmod(i, cols)
            x = M + c * (cw + gap)
            yy = y + sum(heights[:r]) + r * gap
            hh = heights[r]
            self.panel((x, yy, x + cw, yy + hh), fill=PAPER, outline=RULE)
            self.text(x + 40, yy + 40, title, title_size, INK, bold=True)
            self.para(x + 40, yy + 40 + title_size + 24, body, body_size,
                      BODY, width=cw - 80, line=1.5)
        self.y = y + sum(heights) + (rows - 1) * gap
        return self.y

    def spec_strip(self, items, top=None, size_val=T_VALUE, size_lab=T_LABEL):
        y = self.y if top is None else top
        n = len(items)
        col = CW // n
        room = col - 44
        # one size for the whole strip, so the columns stay optically equal
        vs, ls = size_val, size_lab
        while vs > 30 and any(self.measure(v, vs, True) > room
                              for v, _ in items):
            vs -= 2
        while ls > 22 and any(self.measure(l, ls) > room for _, l in items):
            ls -= 1
        self.rule(y)
        for i, (value, label) in enumerate(items):
            x = M + i * col + col // 2
            self.text(x, y + 52, value, vs, INK, bold=True, anchor="ma")
            self.text(x, y + 52 + vs + 16, label, ls, GRAY, anchor="ma")
            if i:
                self.d.line([(M + i * col, y + 34),
                             (M + i * col, y + 52 + size_val + 62)],
                            fill=RULE, width=2)
        self.y = y + 52 + size_val + 16 + size_lab + 44
        self.rule(self.y - 14)
        return self.y

    def table(self, header, rows, widths, top=None, size=T_TABLE,
              head_size=T_TABLE_H, row_h=120, line=1.42, pad=30):
        y = self.y if top is None else top
        head_h = 104
        self.panel((M, y, W - M, y + head_h), fill=ACCENT, radius=8)
        x = M + pad
        for i, hcol in enumerate(header):
            self.text(x, y + (head_h - head_size) // 2 - 6, hcol, head_size,
                      WHITE, bold=True)
            x += widths[i]
        y += head_h

        for ri, row in enumerate(rows):
            cells = [self.wrap(str(c), size, widths[i] - 2 * pad)
                     for i, c in enumerate(row)]
            h = max(row_h, max(len(c) for c in cells) * int(size * line) + 44)
            if ri % 2 == 0:
                self.d.rectangle((M, y, W - M, y + h), fill=PAPER)
            x = M + pad
            for ci, lines in enumerate(cells):
                bold = ci == 0
                for li, text in enumerate(lines):
                    self.text(x, y + 22 + li * int(size * line), text, size,
                              INK if bold else BODY, bold=bold)
                x += widths[ci]
            self.rule(y + h - 1, RULE_SOFT)
            y += h
        self.d.rectangle((M, y - 1, W - M, y), fill=RULE)
        self.y = y + 34
        return self.y

    def image(self, path, x, y, width, border=True):
        im = Image.open(path).convert("RGB")
        ratio = width / im.width
        im = im.resize((width, round(im.height * ratio)), Image.LANCZOS)
        self.im.paste(im, (x, y))
        if border:
            self.d.rectangle((x, y, x + im.width, y + im.height),
                             outline=RULE, width=2)
        return y + im.height


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
BRAND_LOGO = ASSETS / "logo.png"
PHOTO = MEDIA / "device_ports.jpg"


def page_cover() -> Board:
    b = Board()
    y = 100
    logo = Image.open(BRAND_LOGO).convert("RGBA").resize((46, 46),
                                                         Image.LANCZOS)
    b.im.paste(logo, (M, y), logo)
    b.text(M + 64, y - 2, "MetaMate-Router", 42, INK, bold=True)
    name_w = b.measure("MetaMate-Router", 42, True)
    b.text(M + 64 + name_w + 22, y + 8, "智能路由器", 30, GRAY)
    b.text(W - M, y + 6, "ESP32-S3  ·  v2.5.0", 30, GRAY_LIGHT, anchor="ra")
    b.rule(y + 74, ACCENT, width=3)

    y += 190
    b.text(M, y, "SOFTWARE + HARDWARE  ·  WIFI NAT ROUTER", 32, ACCENT,
           bold=True)
    y += 74
    b.text(M, y, "MetaMate-Router", 132, INK, bold=True)
    y += 168
    b.text(M, y, "软硬一体的 WiFi NAT 路由器", 58, BODY)
    y += 88
    b.text(M, y, "接通电源，连上热点，三步就能上网", 42, GRAY)
    y += 120

    b.y = y
    b.cards([
        ("01  开箱即用", "浏览器里完成全部设置，不装软件，也不需要账号。"),
        ("02  中英双语", "界面、字体、脚本都内置在固件里，断网也能打开。"),
        ("03  独立网段", "访客、摄像头与办公设备可以单独成网，互不打扰。"),
    ], cols=3, card_h=360, title_size=40, body_size=35)
    y = b.y + 70

    b.spec_strip([
        ("240 MHz", "双核 Xtensa LX7"),
        ("8 + 8 MB", "Flash + PSRAM"),
        ("2.4 GHz", "WPA2 / WPA3"),
        ("8 台", "最大客户端"),
        ("5–15 Mbps", "转发吞吐"),
    ], top=y)
    b.y += 30
    return b


def page_scenes() -> Board:
    b = Board()
    b.head("SUITABLE SCENARIOS", "它适合放在哪里",
           "不是替代运营商光猫的主路由，而是给“小而稳”的网络加一层独立的 Wi-Fi 出口。")
    b.cards([
        ("访客与出租屋", "给访客一个单独的热点与密码，与自己的电脑、NAS 分开；"
                        "退房或换人时改密码即可。"),
        ("IoT 设备隔离", "摄像头、插座、打印机连到这台设备，"
                        "出问题只影响这一层，不牵连主力网络。"),
        ("小办公室 / 临时办公", "8 台设备以内的小网络：出差、展会、临时工位，"
                              "插电就能搭起一个可用网络。"),
        ("企业网转普通 Wi-Fi", "上行支持 WPA2-Enterprise，把公司网络转换成"
                              "普通 WPA2 / WPA3 热点，供老设备使用。"),
    ], cols=2, card_h=370, title_size=46, body_size=36)
    y = b.y + 54
    b.panel((M, y, W - M, y + 250), fill=PANEL, outline=RULE)
    b.text(M + 44, y + 44, "不适合的场景", 40, ACCENT_DARK, bold=True)
    b.para(M + 44, y + 106,
           "全家主力路由、4K 视频与高带宽下载：本机转发约 5–15 Mbps，"
           "且仅支持 2.4 GHz。请把它当作“补充网络”而不是出口主力。",
           34, BODY, width=CW - 88, line=1.5)
    b.y = y + 300
    return b


def page_ports() -> Board:
    b = Board()
    b.head("PRODUCT OVERVIEW", "机身与接口",
           "实物照片，四个标注对应四个需要认识的位置。")
    y = b.y
    img_w = 620
    img_bottom = b.image(PHOTO, M, y, img_w)
    b.text(M, img_bottom + 20, "图 1　接口、按键与指示灯位置（实物标注）",
           T_CAPTION, GRAY_LIGHT)

    x = M + img_w + 70
    items = [
        ("①", "供电及串口 Type-C 口", "接 USB 电源（5 V / 1 A 以上），"
                                   "也是调试串口，可连接电脑查看日志。"),
        ("②", "WS2812B 全彩灯", "状态灯：红色呼吸=未连上外网，绿色=已连上，"
                              "青白闪光=有数据经过。"),
        ("③", "Reset 键", "短按重启，已保存的配置不受影响；设备无响应时用它。"),
        ("④", "BOOT 键", "按住约 5 秒恢复出厂，会清除全部配置，确认后再按。"),
    ]
    yy = y
    for mark, title, desc in items:
        b.text(x, yy, mark, 38, ACCENT, bold=True)
        b.text(x + 56, yy - 2, title, 42, INK, bold=True)
        yy = b.para(x + 56, yy + 58, desc, 33, BODY,
                    width=CW - img_w - 70 - 56, line=1.5) + 42
    b.y = max(img_bottom + 90, yy + 10)
    b.rule(b.y)
    b.y += 44
    b.spec_strip([
        ("USB-C", "供电与串口复用"),
        ("115200 8N1", "串口控制台参数"),
        ("GPIO48", "WS2812B 数据脚"),
        ("Reset / BOOT", "重启 / 恢复出厂"),
    ])
    b.y += 20
    return b


def page_three_steps() -> Board:
    b = Board()
    b.head("THREE STEPS", "三步连上网",
           "整个过程都在同一个浏览器页面里完成，不需要安装 App。")
    b.steps([
        ("连上设备热点",
         "插上电源等 3–10 秒，手机会出现名为 MetaMate_Router 的开放热点；"
         "连上后状态灯由红色呼吸变为绿色常亮。"),
        ("打开配置页",
         "浏览器输入 192.168.4.1 并回车（也可试 metamate-router.local），"
         "首次进入会自动停在“快速开始”。"),
        ("填写两个 Wi-Fi 并保存",
         "填写“接入点”（本机热点名与密码）和“上行”（要连接的上游 Wi-Fi），"
         "点“保存并重启”，10–20 秒后即可上网。"),
    ], title_size=52, body_size=38, gap=56)
    b.y += 10
    shot_w = 860
    shot_bottom = b.image(ASSETS / "ui_started.png", M + (CW - shot_w) // 2,
                          b.y, shot_w)
    b.text(M, shot_bottom + 20, "图 2　“快速开始”页面（简体中文，示例数据）",
           T_CAPTION, GRAY_LIGHT)
    b.y = shot_bottom + 90
    return b


def page_webui() -> Board:
    b = Board()
    b.head("WEB UI", "一个页面，管好整台设备",
           "状态、设置、客户端、防火墙与 VPN 都在同一个 Web 界面里，"
           "支持简体中文 / English 切换。")
    y = b.y
    shot_w = 800
    shot_bottom = b.image(ASSETS / "ui_index.png", M, y, shot_w)
    x = M + shot_w + 64
    col_w = CW - shot_w - 64
    b.text(x, y, "首页看什么", 40, ACCENT_DARK, bold=True)
    yy = y + 76
    for label, text in [
        ("上行链路", "是否已连上外网，附信号强度"),
        ("站点地址", "从上游获得的 IP"),
        ("客户端", "当前连接了几台设备"),
        ("流量 / 运行时间", "累计收发与本次运行时长"),
    ]:
        b.text(x, yy, label, 34, INK, bold=True)
        yy = b.para(x, yy + 46, text, 31, GRAY, width=col_w, line=1.45) + 26
    b.text(M, shot_bottom + 24, "图 3　系统状态页（简体中文，示例数据）",
           T_CAPTION, GRAY_LIGHT)
    b.y = max(shot_bottom + 110, yy + 10)
    b.cards([
        ("六个入口", "快速开始、Wi-Fi 扫描、配置、映射、防火墙、VPN。"),
        ("手机可用", "窄屏单列布局，宽表格横向滚动，输入框 16 px。"),
        ("无外部依赖", "样式与脚本全部内置，隔离网络里也能打开。"),
    ], cols=3, card_h=300, title_size=38, body_size=32)
    b.y += 20
    return b


def page_network() -> Board:
    b = Board()
    b.head("NETWORK FEATURES", "网络能力一览",
           "在三层完成路由、DHCP 与地址转换，常用控制都做成 Web 表单。")
    b.cards([
        ("NAT + DHCP", "AP 侧 192.168.4.1/24，地址池 192.168.4.2–101，"
                     "100 个租约，客户端经 NAT 共享上游地址。"),
        ("端口转发", "最多 32 条，TCP / UDP，可转发到内网 IP 或设备名。"),
        ("DHCP 固定地址", "最多 10 条 MAC → IP 绑定；也可把设备标记为阻止。"),
        ("ACL 防火墙", "四个方向各 16 条规则，附命中统计与监控动作。"),
        ("每客户端统计", "按 MAC 统计收发字节；也可开 PCAP 在 Wireshark 分析。"),
        ("双 OTA 分区", "A/B 双分区各 1536 KiB，升级失败可回退。"),
    ], cols=3, card_h=400, title_size=38, body_size=32)
    b.y += 46
    b.panel((M, b.y, W - M, b.y + 250), fill=PANEL, outline=RULE)
    b.text(M + 44, b.y + 40, "默认关闭，按需开启", 38, ACCENT_DARK, bold=True)
    b.para(M + 44, b.y + 104,
           "ACL、抓包、统计与 VPN 都会占用转发时间与内存；"
           "部署完成后关掉不用的功能，是最有效的提速手段。",
           32, BODY, width=CW - 88, line=1.5)
    b.y += 300
    return b


def page_vpn() -> Board:
    b = Board()
    b.head("WIREGUARD VPN", "把出口放进加密隧道",
           "内置 WireGuard 客户端：既能连公司或自建的 VPN，也能让整台设备的上行走隧道。")
    y = b.y
    shot_w = 700
    shot_bottom = b.image(ASSETS / "ui_vpn.png", M, y, shot_w)
    x = M + shot_w + 64
    col_w = CW - shot_w - 64
    items = [
        ("一键导入", "把服务端生成的 .conf 粘贴进“导入配置”，"
                   "自动解析后约 3 秒重启生效。"),
        ("MSS 钳制 / 路径 MTU", "按 MTU 自动推导（MSS = MTU - 40），"
                             "在热路径上生效。"),
        ("断网保护", "隧道断开时阻断客户端上网，避免流量绕过 VPN。"),
        ("全局或分流", "全部流量走隧道，或只把隧道网段分流。"),
    ]
    yy = y
    for title, desc in items:
        b.text(x, yy, title, 38, INK, bold=True)
        yy = b.para(x, yy + 54, desc, 31, BODY, width=col_w, line=1.5) + 30
    b.text(M, shot_bottom + 24, "图 4　WireGuard VPN 页（简体中文，示例数据）",
           T_CAPTION, GRAY_LIGHT)
    b.y = max(shot_bottom + 118, yy + 10)
    b.text(M, b.y, "单对端客户端模式  ·  支持 Keepalive  ·  MTU 1280–1420 可调",
           32, GRAY)
    b.y += 60
    return b


def page_specs() -> Board:
    b = Board()
    b.head("SPECIFICATIONS", "规格参数",
           "与使用相关的参数如下；外观、接口位置与丝印以实物为准。")
    b.table(
        ["项目", "规格"],
        [
            ["主控", "ESP32-S3，双核 Xtensa LX7，最高 240 MHz"],
            ["内存 / 存储", "512 KB SRAM + 8 MB PSRAM；8 MB Flash"],
            ["无线", "2.4 GHz，WPA2 / WPA3；上行支持 WPA2-Enterprise"],
            ["天线", "仅板载天线，不支持外接"],
            ["接口", "USB-C：供电 + 串口（115200 8N1）"],
            ["按键", "Reset 重启；BOOT 长按 5 秒恢复出厂"],
            ["指示灯", "WS2812B 全彩状态灯（GPIO48）"],
            ["供电", "USB 5 V，建议 5 V / 1 A 以上"],
            ["客户端", "最多 8 台，每台约占 5 KB 内存"],
            ["转发吞吐", "约 5–15 Mbps"],
            ["网段 / DHCP", "192.168.4.1/24，地址池 192.168.4.2–101"],
            ["固件", "双 OTA 分区，各 1536 KiB；当前 v2.5.0"],
        ],
        widths=[270, CW - 270],
        size=34, head_size=T_TABLE_H, row_h=112,
    )
    b.y += 6
    return b


def page_notice() -> Board:
    b = Board()
    b.head("BEFORE YOU BUY", "买前请先看清",
           "这是一台小盒子里的网络设备：能力边界写在这里，避免买回去才发现不合适。")
    b.cards([
        ("只有 2.4 GHz", "不支持 5 GHz，也没有外置天线；穿墙与干扰表现由现场决定。"),
        ("8 台客户端", "同时连接的客户端最多 8 台，这是固件里的硬限制。"),
        ("5–15 Mbps", "适合网页、聊天、标清视频与 IoT；不适合 4K 与大型下载。"),
        ("没有 HTTPS", "管理页面为 HTTP，请在受信任的网络里管理。"),
        ("串口无鉴权", "接触 USB 口即获得全部配置权限，请放在可控位置。"),
        ("配置影响性能", "ACL、抓包、统计与 VPN 会占用资源，不用请关闭。"),
    ], cols=3, card_h=400, title_size=38, body_size=32)
    b.y += 50
    b.panel((M, b.y, W - M, b.y + 280), fill=WARN_BG, outline=RULE)
    b.text(M + 44, b.y + 40, "恢复出厂会清空全部配置", 38, DANGER, bold=True)
    b.para(M + 44, b.y + 104,
           "按住 BOOT 约 5 秒，状态灯红蓝快闪后重启，Wi-Fi 密码、管理密码、"
           "端口转发等全部清除；只是设备卡住时，请短按 Reset。",
           32, BODY, width=CW - 88, line=1.5)
    b.y += 330
    return b


def page_faq() -> Board:
    b = Board()
    b.head("FAQ", "买家常问的六个问题",
           "大多数问题十分钟内能自己解决；解决不了时，售后会要序列号与固件版本。")
    b.table(
        ["现象", "多半是", "怎么办"],
        [
            ["搜不到热点", "设备未启动 / 改过热点名",
             "重新上电等 10 秒；或长按 BOOT 5 秒恢复出厂"],
            ["打不开 192.168.4.1", "没拿到地址 / 开了代理",
             "断开重连；关闭代理与 VPN；换浏览器"],
            ["一直“上行未连接”", "上游密码错 / 信号弱",
             "核对密码；把设备移近上游路由器"],
            ["保存后热点消失", "改了 Wi-Fi 名称或密码",
             "用新名称重连；忘记则恢复出厂"],
            ["忘记管理密码", "—", "恢复出厂后重新设置"],
            ["设备反复重启", "供电不足 / 线材过细",
             "换 5 V / 1 A 以上电源与短线"],
        ],
        widths=[380, 400, 440], size=33, head_size=T_TABLE_H, row_h=132,
    )
    b.text(M, b.y, "更多排查步骤见《快速上手指南》第 5 章与《产品说明书》第 7 章。",
           32, GRAY)
    b.y += 70
    return b


def page_service() -> Board:
    b = Board()
    b.head("PACKAGE & SERVICE", "包装、保修与支持",
           "开箱即用：设备已预装固件并完成出厂测试。")
    y = b.y
    b.text(M, y, "包装清单", 42, ACCENT_DARK, bold=True)
    yy = y + 76
    for item, note in [
        ("MetaMate-Router 整机 × 1", "已预装 v2.5.0 固件"),
        ("快速上手指南 × 1", "12 页，三步连上网"),
        ("电源与 USB 线", "需自备：5 V / 1 A 以上"),
    ]:
        b.badge(M + 16, yy + 22, "·", size=24, r=11, fill=ACCENT)
        b.text(M + 54, yy, item, 36, INK, bold=True)
        b.text(M + 700, yy + 4, note, 32, GRAY)
        b.rule(yy + 74, RULE_SOFT)
        yy += 112
    b.y = yy + 30

    b.text(M, b.y, "售后与保修", 42, ACCENT_DARK, bold=True)
    b.y += 80
    b.y = b.para(M, b.y,
                 "需要技术支持或保修，请通过购买渠道或随产品提供的售后联系方式联系。"
                 "报修前准备好：设备底部序列号、首页页脚显示的固件版本，"
                 "以及你的连接方式与问题现象。", 34, BODY, width=CW, line=1.55)
    b.y += 60
    b.cards([
        ("保修范围", "以购买时随附的说明为准；请勿自行拆机、改装或刷写非官方固件。"),
        ("使用环境", "室内使用，保持通风；勿用劣质 USB 线或集线器。"),
        ("配件说明", "仅支持 2.4 GHz 与板载天线，请勿加装外置天线。"),
    ], cols=3, card_h=330, title_size=36, body_size=30)
    b.y += 36
    b.text(M, b.y, "更多功能与参数说明，见随产品提供的《MetaMate Router 产品说明书》。",
           32, GRAY)
    b.y += 60
    return b


PAGES = [
    ("01-cover.png", page_cover),
    ("02-scenes.png", page_scenes),
    ("03-ports.png", page_ports),
    ("04-three-steps.png", page_three_steps),
    ("05-webui.png", page_webui),
    ("06-network.png", page_network),
    ("07-vpn.png", page_vpn),
    ("08-specs.png", page_specs),
    ("09-notice.png", page_notice),
    ("10-faq.png", page_faq),
    ("11-service.png", page_service),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, build in PAGES:
        im = build().finish()
        if im.width != 1440 or im.height > MAX_H:
            raise SystemExit(f"{name}: bad size {im.size}")
        im.save(OUT / name, optimize=True)
        print(f"{name}: {im.width}x{im.height}")


if __name__ == "__main__":
    main()
