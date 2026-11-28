#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prepare image assets for the manual: crop screenshots, re-encode on white,
and draw the simple vector-ish diagrams with Pillow."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "build" / "assets"
OUT.mkdir(parents=True, exist_ok=True)

ACCENT = (26, 92, 74)
ACCENT_DARK = (20, 82, 63)
INK = (23, 24, 26)
BODY = (51, 54, 59)
GRAY = (102, 106, 113)
GRAY_LIGHT = (140, 144, 150)
RULE = (227, 226, 220)
PANEL = (244, 243, 238)
PAPER = (249, 248, 244)
WHITE = (255, 255, 255)

FONT_CANDIDATES = [
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
]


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


def load_rgb(path):
    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, WHITE)
        bg.paste(im, mask=im.split()[-1])
        return bg
    return im.convert("RGB")


def save(im, name):
    p = OUT / name
    im.save(p, optimize=True)
    print(f"{name}: {im.size[0]}x{im.size[1]}")
    return p


# --------------------------------------------------------------------------
# Screenshots
# --------------------------------------------------------------------------
def screenshots():
    specs = {
        "ui_index.png": ("UI_Index_zh.png", None),
        "ui_config.png": ("UI_Config_zh.png", None),
        "ui_scan.png": ("UI_Scan_zh.png", None),
        "ui_started.png": ("UI_Started.png", None),
        "ui_mappings.png": ("UI_Mappings.png", (0, 0, 1200, 1150)),
        "ui_firewall.png": ("UI_Firewall.png", (0, 0, 1200, 1330)),
        "ui_vpn.png": ("UI_VPN.png", (0, 0, 1200, 1400)),
        "hardware.png": ("ESP32-C3-OLED.png", None),
    }
    for out_name, (src, box) in specs.items():
        im = load_rgb(ROOT / src)
        if box:
            im = im.crop(box)
        save(im, out_name)


def favicon():
    im = Image.open(ROOT / "favicon.png").convert("RGBA")
    save(im, "logo.png")


# --------------------------------------------------------------------------
# Diagrams
# --------------------------------------------------------------------------
def rounded(draw, box, fill, outline, width=2, radius=16):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline,
                           width=width)


def label(draw, xy, text, f, fill, anchor="mm"):
    draw.text(xy, text, font=f, fill=fill, anchor=anchor)


def arrow(draw, p1, p2, color=ACCENT, width=4, head=12, both=False):
    import math
    x1, y1 = p1
    x2, y2 = p2
    ang = math.atan2(y2 - y1, x2 - x1)
    # shorten the shaft so it meets the head base
    bx = x2 - head * math.cos(ang)
    by = y2 - head * math.sin(ang)
    draw.line([p1, (bx, by)], fill=color, width=width)
    for (tx, ty, a) in ([(x2, y2, ang)] + ([(x1, y1, ang + math.pi)] if both else [])):
        left = (tx - head * math.cos(a) + head * 0.5 * math.sin(a),
                ty - head * math.sin(a) - head * 0.5 * math.cos(a))
        right = (tx - head * math.cos(a) - head * 0.5 * math.sin(a),
                 ty - head * math.sin(a) + head * 0.5 * math.cos(a))
        draw.polygon([(tx, ty), left, right], fill=color)


def topology():
    W, H = 1600, 760
    im = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(im)
    f_small = font(20)
    f_body = font(23)
    f_body_b = font(23, bold=True)
    f_title = font(38, bold=True)
    f_mid = font(26, bold=True)

    # left: LAN clients
    rounded(d, (30, 150, 400, 700), PAPER, (227, 226, 220), 2, 18)
    label(d, (60, 180), "AP 局域网", f_mid, INK, "lm")
    label(d, (60, 215), "192.168.4.0/24", f_small, GRAY_LIGHT, "lm")
    clients = [("笔记本", "192.168.4.10"),
               ("手机", "192.168.4.11"),
               ("IoT 设备", "192.168.4.12")]
    for i, (name, ip) in enumerate(clients):
        y = 275 + i * 130
        rounded(d, (60, y, 370, y + 100), WHITE, RULE, 2, 12)
        label(d, (86, y + 34), name, f_body_b, INK, "lm")
        label(d, (86, y + 70), ip, f_small, GRAY, "lm")

    # arrows LAN <-> router
    arrow(d, (400, 430), (610, 430), both=True)
    label(d, (505, 405), "WiFi", f_small, GRAY_LIGHT)

    # router
    rounded(d, (615, 105, 1015, 680), PANEL, ACCENT, 3, 20)
    label(d, (815, 160), "ESP32 NAT Router", f_title, INK)
    label(d, (815, 200), "固件 v2.5.0", f_small, GRAY_LIGHT)
    d.line([(675, 235), (955, 235)], fill=(227, 226, 220), width=2)
    label(d, (815, 275), "AP  192.168.4.1/24", f_body_b, INK)
    label(d, (815, 322), "DHCP · NAT · ACL · 统计", f_body, BODY)
    label(d, (815, 369), "上行：WiFi STA / 以太网", f_body, BODY)
    label(d, (815, 412), "或 WireGuard 隧道", f_body, BODY)
    label(d, (815, 500), "Web UI · SSH CLI · MCP", f_small, GRAY)
    label(d, (815, 545), "默认热点 ESP32_NAT_Router", f_small, GRAY)
    label(d, (815, 580), "http://esp32-nat-router.local", f_small, GRAY)

    # arrows router <-> upstream
    arrow(d, (1015, 430), (1215, 430), both=True)
    label(d, (1115, 400), "上行链路", f_small, GRAY_LIGHT)

    # right: upstream network
    rounded(d, (1220, 265, 1570, 600), PAPER, RULE, 2, 18)
    label(d, (1395, 330), "上级网络 / Internet", f_mid, INK)
    label(d, (1395, 385), "ISP · 公司网络 · 光猫", f_body, BODY)
    label(d, (1395, 435), "由上级提供 DHCP 与 DNS", f_small, GRAY)
    label(d, (1395, 480), "NAT 后客户端共享一个地址", f_small, GRAY)
    label(d, (1395, 525), "（STA / ETH / VPN 三种上行）", f_small, GRAY_LIGHT)

    im = im.crop((0, 40, W, 700))
    save(im, "diagram_topology.png")


def pipeline():
    W, H = 1600, 300
    im = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(im)
    f_body = font(21, bold=True)
    f_small = font(18)
    steps = [
        ("上行网卡\n接收", 210),
        ("netif_hooks\n计数 / ACL / PCAP", 560),
        ("lwIP\nNAT 转发", 910),
        ("AP 网卡\n发送给客户端", 1260),
    ]
    for text, cx in steps:
        rounded(d, (cx - 160, 60, cx + 160, 180), PAPER, RULE, 2, 14)
        lines = text.split("\n")
        for i, line in enumerate(lines):
            f = f_body if i == 0 else f_small
            label(d, (cx, 98 + i * 35), line, f, INK if i == 0 else GRAY)
    for x1, x2 in ((370, 400), (720, 750), (1070, 1100)):
        arrow(d, (x1, 120), (x2, 120), width=3, head=10)
    label(d, (800, 235),
          "TTL 改写 · MSS 钳制 · Path MTU · 每客户端统计 · VPN 杀开关 均在热路径中完成",
          f_small, GRAY_LIGHT)
    save(im, "diagram_pipeline.png")


if __name__ == "__main__":
    screenshots()
    favicon()
    topology()
    pipeline()
