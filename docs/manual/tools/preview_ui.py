#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render the Web UI pages to static HTML/PNG for the manual.

The pages are streamed from C string macros in ``components/http_server``:
the static markup lives in ``pages/page_*.h`` + ``theme.h``, and the table
rows are built by ``snprintf`` in ``http_server.c``.  This tool expands the
macros, replays the string-building part of the handlers with the sample data
used in the manual, inlines ``theme.css`` and ``i18n.js``, and screenshots the
result with headless Chrome.

Everything visual (markup, classes, CSS, the English→Chinese dictionary)
therefore comes from the firmware; only the example values are fixed here.
Open the pages with ``?lang=zh`` to get the Chinese rendering.

Usage:
    python3 docs/manual/tools/preview_ui.py            # html + png
    python3 docs/manual/tools/preview_ui.py --html     # html only
    python3 docs/manual/tools/preview_ui.py --report   # print card bounds

Output: docs/manual/build/preview/*.html and docs/manual/media/*.png
(the PNGs are the source screenshots that prep_assets.py crops).
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANUAL = HERE.parent
ROOT = MANUAL.parents[1]
HTTP = ROOT / "components" / "http_server"
HTML_OUT = MANUAL / "build" / "preview"
PNG_OUT = MANUAL / "media"

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
VIEWPORT_W = 1200

# Build-time switches of the S3 (WiFi uplink) firmware variant.
DEFINES_ENV = {"CONFIG_ETH_UPLINK": 0, "WIFI_HAS_5GHZ": 1}

HEADERS = [
    HTTP / "theme.h",
    HTTP / "pages" / "page_setup.h",
    HTTP / "pages" / "page_mappings.h",
    HTTP / "pages" / "page_firewall.h",
    HTTP / "pages" / "page_vpn.h",
]


# --------------------------------------------------------------------------
# C macro expansion (just enough for the page templates)
# --------------------------------------------------------------------------
TOKEN_RE = re.compile(r'"(?:\\.|[^"\\])*"|[A-Za-z_]\w*|\(|\)|,|[^\s]')


def _cond(expr: str) -> bool:
    expr = expr.strip()
    negate = expr.startswith("!")
    name = expr.lstrip("!").strip()
    value = bool(DEFINES_ENV.get(name, 0))
    return (not value) if negate else value


def c_unescape(text: str) -> str:
    out = []
    i = 0
    simple = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"',
              "'": "'", "0": "\0"}
    while i < len(text):
        ch = text[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        nxt = text[i + 1:i + 2]
        if nxt in simple:
            out.append(simple[nxt])
            i += 2
        elif nxt == "x":
            m = re.match(r"[0-9A-Fa-f]{1,2}", text[i + 2:])
            if m:
                out.append(chr(int(m.group(0), 16)))
                i += 2 + len(m.group(0))
            else:
                i += 2
        else:
            i += 2
    return "".join(out)


class Macros:
    def __init__(self) -> None:
        self.defs: dict[str, tuple[list[str] | None, str]] = {}

    def load(self, path: Path) -> None:
        lines = path.read_text(encoding="utf-8").splitlines()
        # (active, branch_already_taken)
        stack: list[tuple[bool, bool]] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            active = all(a for a, _ in stack)
            stripped = line.strip()

            if stripped.startswith("#if"):
                if stripped.startswith("#ifdef"):
                    cond = stripped.split()[1] in DEFINES_ENV
                elif stripped.startswith("#ifndef"):
                    cond = stripped.split()[1] not in DEFINES_ENV
                else:
                    cond = _cond(stripped[3:])
                stack.append((cond, cond))
                i += 1
                continue
            if stripped.startswith("#else"):
                cond, taken = stack.pop()
                stack.append((not taken, True))
                i += 1
                continue
            if stripped.startswith("#endif"):
                stack.pop()
                i += 1
                continue

            m = re.match(r"#define\s+(\w+)(\([^)]*\))?\s*(.*)$", line)
            if m and active:
                name, params, rest = m.group(1), m.group(2), m.group(3)
                body_lines = [rest]
                while body_lines[-1].rstrip().endswith("\\"):
                    body_lines[-1] = body_lines[-1].rstrip()[:-1]
                    i += 1
                    body_lines.append(lines[i])
                body = "\n".join(body_lines)
                plist = None
                if params:
                    plist = [p.strip() for p in params.strip("()").split(",")]
                self.defs[name] = (plist, body)
            i += 1

    def expand(self, name: str, args: list[list[str]] | None = None,
               depth: int = 0) -> str:
        if depth > 20 or name not in self.defs:
            return ""
        params, body = self.defs[name]
        tokens = TOKEN_RE.findall(body)
        mapping: dict[str, list[str]] = {}
        if params and args:
            for key, value in zip(params, args):
                mapping[key] = value

        out: list[str] = []
        i = 0
        while i < len(tokens):
            tok = tokens[i]
            if tok.startswith('"'):
                out.append(c_unescape(tok[1:-1]))
                i += 1
                continue
            if tok in mapping:
                for text in mapping[tok]:
                    if text.startswith('"'):
                        out.append(c_unescape(text[1:-1]))
                    elif text in self.defs:
                        out.append(self.expand(text, None, depth + 1))
                i += 1
                continue
            if re.fullmatch(r"[A-Za-z_]\w*", tok) and tok in self.defs:
                # function-like call: NAME( "..." [, "..."] )
                call_args: list[list[str]] = []
                j = i + 1
                if j < len(tokens) and tokens[j] == "(" and self.defs[tok][0]:
                    depth_paren = 0
                    current: list[str] = []
                    j += 1
                    while j < len(tokens):
                        t = tokens[j]
                        if t == "(":
                            depth_paren += 1
                        elif t == ")":
                            if depth_paren == 0:
                                break
                            depth_paren -= 1
                        elif t == "," and depth_paren == 0:
                            call_args.append(current)
                            current = []
                            j += 1
                            continue
                        current.append(t)
                        j += 1
                    call_args.append(current)
                    j += 1
                out.append(self.expand(tok, call_args, depth + 1))
                i = j
                continue
            i += 1
        return "".join(out)


# --------------------------------------------------------------------------
# Sample data (same values as the figures in the manual)
# --------------------------------------------------------------------------
AP_SSID = "HomeNetwork-5G-Extended-Band1"
STA_SSID = "Uplink-Network-Long-Name-32chars"
CLIENT_STATS = True
AP_KNOWN_ONLY = True
DHCP_POOL = ("192.168.4.100", "192.168.4.200")

CLIENTS = [
    ("24:6F:28:7A:1B:CC", "192.168.4.100", "MacBook-Pro-Work-Floor-3", "12.4 MB / 148.7 MB"),
    ("AC:67:B2:30:9E:10", "192.168.4.101", "DESKTOP-8FJ2K9-LONGNAME", "640.2 KB / 3.1 MB"),
    ("B4:E6:20:11:22:33", "192.168.4.102", "raspberrypi-lab-node-02", "0 B / 18.9 KB"),
    ("DC:4F:22:AB:CD:EF", "192.168.4.103", "iPhone-von-Maximilian-13", "2.1 MB / 44.8 MB"),
    ("F0:9F:C2:98:76:54", "-", "ESP32-CAM-Garden", "0 B / 0 B"),
    ("00:1A:7D:DA:71:13", "192.168.4.104", "-", "812 B / 1.4 KB"),
]

RESERVATIONS = [
    ("24:6F:28:7A:1B:CC", "192.168.4.100", "MacBook-Pro-Work-Floor-3"),
    ("AC:67:B2:30:9E:10", "192.168.4.101", "DESKTOP-8FJ2K9-LONGNAME"),
    ("B4:E6:20:11:22:33", "192.168.4.102", "raspberrypi-lab-node-02"),
    ("00:1A:7D:DA:71:13", None, "unknown-tablet"),
]

PORT_FORWARDS = [
    ("STA", "TCP", 8080, "192.168.4.100", 80),
    ("STA", "TCP", 443, "raspberrypi-lab-node-02", 443),
    ("VPN", "UDP", 51820, "192.168.4.102", 51820),
    ("STA", "UDP", 53, "192.168.4.101", 53),
]

# (description, allowed, denied, no-match, rules)
# rule = (proto, src, sport, dst, dport, action, hits)
ACL_LISTS = [
    ("Internet to ESP (to_esp)", 1420, 87, 0, [
        ("TCP", "192.168.4.0/24", "*", "192.168.4.1", "*", "Deny", 87),
        ("ICMP", "any", "*", "any", "*", "Allow", 1420),
        ("TCP", "192.168.4.23", "*", "192.168.4.1", "22", "Allow + monitor", 64),
    ]),
    ("ESP to Internet (from_esp)", 93537, 0, 2, [
        ("UDP", "192.168.4.0/24", "*", "192.168.4.1", "53", "Allow", 3126),
        ("IP", "any", "*", "any", "*", "Allow", 90411),
    ]),
    ("Clients to ESP (to_ap)", 0, 0, 0, []),
    ("ESP to clients (from_ap)", 568, 12, 1, [
        ("TCP", "192.168.4.0/24", "*", "192.168.4.0/24", "80", "Deny + monitor", 12),
        ("UDP", "any", "*", "192.168.4.0/24", "*", "Allow", 556),
    ]),
]

VPN = {
    "state": "Connected", "state_cls": "ok-text",
    "address": "172.31.255.254",
    # ap_pmtu = vpn_mtu, ap_mss_clamp = vpn_mtu - 40
    "mtu": 1400, "mss": 1360, "pmtu": 1400,
    "killswitch": True, "route_all": False,
    "pubkey": "xTIBA5rboUvnH4htodjb6e697QjLERt1NAB4mZqp8Dg=",
    "endpoint": "vpn.enterprise-example.net",
    "port": 51820,
    "netmask": "255.255.255.255",
    "dns": "10.124.255.253",
    "keepalive": 25,
}


# --------------------------------------------------------------------------
# Page builders (mirror the chunk order of the handlers)
# --------------------------------------------------------------------------
def build_setup(m: Macros) -> str:
    form = m.expand("SETUP_CHUNK_FORM")
    # %s: ap ssid, sta ssid, sta_open checked
    form = form % (AP_SSID, STA_SSID, "")
    return m.expand("SETUP_CHUNK_HEAD") + form


def build_mappings(m: Macros) -> str:
    parts = [m.expand("MAPPINGS_CHUNK_HEAD"), m.expand("MAPPINGS_CHUNK_MID1")]
    parts.append(m.expand("MAPPINGS_CHUNK_MID2" if CLIENT_STATS else
                          "MAPPINGS_CHUNK_MID2_NOSTATS"))
    for mac, ip, name, traffic in CLIENTS:
        if CLIENT_STATS:
            parts.append(
                "<tr>"
                f"<td class='mono'>{mac}</td><td class='mono'>{ip}</td><td>{name}</td>"
                f"<td class='mono traffic-col'>{traffic}</td>"
                f"<td><button type='button' class='select-button' "
                f"onclick=\"fillDhcpForm('{mac}','{'' if ip == '-' else ip}','{name}')\">"
                "Reserve</button></td>"
                "</tr>")
        else:
            parts.append(
                "<tr>"
                f"<td class='mono'>{mac}</td><td class='mono'>{ip}</td><td>{name}</td>"
                f"<td><button type='button' class='select-button' "
                f"onclick=\"fillDhcpForm('{mac}','{'' if ip == '-' else ip}','{name}')\">"
                "Reserve</button></td>"
                "</tr>")

    parts.append(m.expand("MAPPINGS_CHUNK_MID3"))
    parts.append(
        "<p class='hint' style='font-family:var(--mono);font-size:10.5px;'>"
        f"Pool {DHCP_POOL[0]} &#8211; {DHCP_POOL[1]}</p>")
    parts.append(m.expand("MAPPINGS_CHUNK_KNOWN_PRE"))
    parts.append("checked" if AP_KNOWN_ONLY else "")
    parts.append(m.expand("MAPPINGS_CHUNK_KNOWN_POST"))
    parts.append(m.expand("MAPPINGS_CHUNK_MID3B"))

    for mac, ip, name in RESERVATIONS:
        if ip is None:
            ip_cell = "<strong class='bad-text'>Blocked</strong>"
            ip_class = ""
        else:
            ip_cell = ip
            ip_class = "mono"
        parts.append(
            "<tr>"
            f"<td class='mono'>{mac}</td>"
            f"<td class='{ip_class}'>{ip_cell}</td>"
            f"<td>{name}</td>"
            f"<td><a href='/mappings?del_dhcp_mac={mac}' class='red-button'>Delete</a></td>"
            "</tr>")

    parts.append(m.expand("MAPPINGS_CHUNK_MID4"))
    parts.append(m.expand("MAPPINGS_CHUNK_PORTFWD_HEAD"))
    for iface, proto, mport, target, dport in PORT_FORWARDS:
        parts.append(
            "<tr>"
            f"<td>{iface}</td><td>{proto}</td><td class='mono'>{mport}</td>"
            f"<td class='mono'>{target}</td><td class='mono'>{dport}</td>"
            f"<td><a href='/mappings?del_proto={proto}&del_port={mport}' class='red-button'>Delete</a></td>"
            "</tr>")
    parts.append(m.expand("MAPPINGS_CHUNK_PORTFWD_TAIL"))
    parts.append(m.expand("MAPPINGS_CHUNK_PAGE_FOOTER"))
    return "".join(parts)


def build_firewall(m: Macros) -> str:
    parts = [m.expand("FIREWALL_CHUNK_HEAD"), m.expand("FIREWALL_CHUNK_MID1"),
             m.expand("FIREWALL_CHUNK_MID2")]
    for list_no, (desc, allowed, denied, nomatch, rules) in enumerate(ACL_LISTS):
        clear = (f"<a href='/firewall?clear_acl={list_no}' class='orange-button'>Clear</a>"
                 if rules else "")
        parts.append(
            "<div class='card'>"
            f"<div class='card-head'><h2>{desc}</h2>{clear}</div>"
            "<div class='card-body fw-stats'><div class='stats'>"
            f"<span class='allowed'>Allowed {allowed}</span>"
            f"<span class='denied'>Denied {denied}</span>"
            f"<span>No match {nomatch}</span>"
            "</div></div>")
        parts.append(
            "<div class='table-scroll' tabindex='0'><table class='data-table'>"
            "<thead><tr>"
            "<th class='col-idx'>#</th><th>Proto</th><th>Source</th>"
            "<th class='col-sport'>Sport</th><th>Dest</th><th class='col-dport'>Dport</th>"
            "<th>Action</th><th class='col-hits'>Hits</th><th></th>"
            "</tr></thead><tbody>")
        for idx, rule in enumerate(rules):
            proto, src, sport, dst, dport, action, hits = rule
            action_cls = "ok-text" if action.startswith("Allow") else "bad-text"
            parts.append(
                "<tr>"
                f"<td class='mono col-idx'>{idx}</td><td>{proto}</td><td>{src}</td>"
                f"<td class='mono col-sport'>{sport}</td><td>{dst}</td>"
                f"<td class='mono col-dport'>{dport}</td>"
                f"<td><span class='{action_cls}'>{action}</span></td>"
                f"<td class='mono col-hits'>{hits}</td>"
                f"<td><a href='/firewall?del_acl={list_no}&del_idx={idx}' class='red-button'>Delete</a></td>"
                "</tr>")
        if not rules:
            parts.append("<tr><td colspan='9' class='empty'>No rules (all packets allowed)</td></tr>")
        parts.append("</tbody></table></div></div>")
    parts.append(m.expand("FIREWALL_CHUNK_TAIL"))
    return "".join(parts)


def build_vpn(m: Macros) -> str:
    v = VPN
    sel = lambda flag: ("selected" if flag else "", "" if flag else "selected")
    parts = [m.expand("VPN_CHUNK_HEAD"), m.expand("VPN_CHUNK_MID")]

    parts.append("<div class='card'><div class='card-head'><h2>Status</h2></div>"
                 "<table class='status-table'>")
    parts.append(f"<tr><td>Tunnel</td><td><span class='{v['state_cls']}'>{v['state']}</span></td></tr>")
    parts.append(f"<tr><td>Tunnel address</td><td class='mono'>{v['address']}</td></tr>")
    parts.append(f"<tr><td>MSS clamp</td><td class='mono'>{v['mss']}</td></tr>"
                 f"<tr><td>Path MTU</td><td class='mono'>{v['pmtu']}</td></tr>")
    parts.append("<tr><td>Kill switch</td><td>"
                 f"<span class='{'ok-text' if v['killswitch'] else 'muted-text'}'>"
                 f"{'On' if v['killswitch'] else 'Off'}</span></td></tr>")
    parts.append("<tr><td>Route all</td><td>"
                 f"<span class='{'ok-text' if v['route_all'] else 'muted-text'}'>"
                 f"{'Yes' if v['route_all'] else 'No (split tunnel)'}</span></td></tr>")
    parts.append("</table></div>")

    parts.append(m.expand("VPN_CHUNK_FORM_OPEN"))
    on_sel, off_sel = sel(True)
    parts.append(
        "<tr><td>Enabled</td><td><select name='vpn_enabled' aria-label='Enabled'>"
        f"<option value='1' {on_sel}>On</option><option value='0' {off_sel}>Off</option>"
        "</select></td></tr>")
    parts.append(
        "<tr><td>Private Key</td><td><input type='password' name='vpn_privkey' "
        "placeholder='unchanged' aria-label='Private Key'/></td></tr>")
    parts.append(
        "<tr><td>Public Key</td><td><input type='text' name='vpn_pubkey' "
        f"value='{v['pubkey']}' placeholder='Peer base64 public key' aria-label='Public Key'/></td></tr>")
    parts.append(
        "<tr><td>Preshared Key</td><td><input type='password' name='vpn_psk' "
        "placeholder='unchanged' aria-label='Preshared Key'/></td></tr>")
    parts.append(
        "<tr><td>Endpoint</td><td><input type='text' name='vpn_endpoint' "
        f"value='{v['endpoint']}' placeholder='Host or IP' aria-label='Endpoint'/></td></tr>"
        "<tr><td>Port</td><td><input type='number' name='vpn_port' "
        f"value='{v['port']}' min='1' max='65535' aria-label='Port'/></td></tr>"
        "<tr><td>Tunnel IP</td><td><input type='text' name='vpn_ip' "
        f"value='{v['address']}' placeholder='e.g. 10.0.0.2' aria-label='Tunnel IP'/></td></tr>"
        "<tr><td>Netmask</td><td><input type='text' name='vpn_mask' "
        f"value='{v['netmask']}' placeholder='255.255.255.0' aria-label='Netmask'/></td></tr>")
    parts.append(
        "<tr><td>DNS</td><td><input type='text' name='vpn_dns' "
        f"value='{v['dns']}' placeholder='Optional, e.g. 10.2.0.1' aria-label='DNS'/></td></tr>")
    parts.append(
        "<tr><td>Keepalive (sec)</td><td><input type='number' name='vpn_ka' "
        f"value='{v['keepalive']}' min='0' max='65535' aria-label='Keepalive (sec)'/></td></tr>")
    parts.append(
        "<tr><td>MTU</td><td><input type='number' name='vpn_mtu' "
        f"value='{v['mtu']}' min='1280' max='1420' aria-label='MTU'/>"
        "<p class='hint-block'>Lower (e.g. 1280-1320) if the tunnel is up but "
        "traffic stalls (CGNAT, PPPoE, LTE).</p></td></tr>")
    ks_on, ks_off = sel(True)
    parts.append(
        "<tr><td>Kill Switch</td><td><select name='vpn_ks' aria-label='Kill Switch'>"
        f"<option value='1' {ks_on}>On</option><option value='0' {ks_off}>Off</option>"
        "</select></td></tr>")
    ra_yes, ra_no = sel(False)
    parts.append(
        "<tr><td>Route All</td><td><select name='vpn_rall' aria-label='Route All'>"
        f"<option value='1' {ra_yes}>Yes (all traffic)</option>"
        f"<option value='0' {ra_no}>No (split tunnel)</option>"
        "</select></td></tr>")
    parts.append(m.expand("VPN_CHUNK_FORM_CLOSE"))
    parts.append(m.expand("VPN_CHUNK_IMPORT"))
    parts.append(m.expand("VPN_CHUNK_PAGE_END"))
    return "".join(parts)


# --------------------------------------------------------------------------
# Assets
# --------------------------------------------------------------------------
def inline_assets(html: str) -> str:
    css = (HTTP / "theme.css").read_text(encoding="utf-8")
    i18n_h = (HTTP / "i18n_js.h").read_text(encoding="utf-8")
    js_body = i18n_h.split("static const char i18n_js[] =", 1)[1]
    js = "".join(c_unescape(m) for m in re.findall(r'"((?:\\.|[^"\\])*)"', js_body))
    html = re.sub(r"<link rel='stylesheet' href='/style\.css'>",
                  lambda _: f"<style>\n{css}\n</style>", html)
    html = re.sub(r"<script src='/i18n\.js'></script>",
                  lambda _: f"<script>\n{js}\n</script>", html)
    return html


PAGES = {
    "setup": ("ui_setup_zh.png", build_setup),
    "mappings": ("ui_mappings_zh.png", build_mappings),
    "firewall": ("ui_firewall_zh.png", build_firewall),
    "vpn": ("ui_vpn_zh.png", build_vpn),
}


def trim_bottom(png: Path, margin: int = 24) -> None:
    """Cut the empty page background below the footer (window height ≠ content)."""
    from PIL import Image

    im = Image.open(png).convert("RGB")
    px = im.load()
    w, h = im.size
    bg = (242, 241, 236)
    last = 0
    for y in range(h):
        row_bg = all(px[x, y] == bg for x in range(0, w, 7))
        if not row_bg:
            last = y
    bottom = min(h, last + margin)
    if bottom < h:
        im.crop((0, 0, w, bottom)).save(png, optimize=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", action="store_true", help="do not run Chrome")
    ap.add_argument("--report", action="store_true",
                    help="print y positions of card boundaries in the PNGs")
    args = ap.parse_args()

    macros = Macros()
    for path in HEADERS:
        macros.load(path)

    HTML_OUT.mkdir(parents=True, exist_ok=True)
    PNG_OUT.mkdir(parents=True, exist_ok=True)
    html_files = {}
    for name, (_, builder) in PAGES.items():
        html = inline_assets(builder(macros))
        path = HTML_OUT / f"{name}.html"
        path.write_text(html, encoding="utf-8")
        html_files[name] = path
        print(f"html  {path.relative_to(ROOT)}  ({len(html)} bytes)")

    if args.html:
        return 0

    if not Path(CHROME).exists():
        print(f"Chrome not found at {CHROME}", file=sys.stderr)
        return 1
    profile = MANUAL / "build" / "chrome-profile"
    for name, (png_name, _) in PAGES.items():
        png = PNG_OUT / png_name
        cmd = [
            CHROME, "--headless", "--no-sandbox", "--disable-gpu",
            "--disable-crash-reporter", f"--crash-dumps-dir={MANUAL/'build'}",
            "--no-first-run", "--no-default-browser-check",
            f"--user-data-dir={profile}", "--hide-scrollbars",
            "--force-device-scale-factor=1", f"--window-size={VIEWPORT_W},3000",
            f"--screenshot={png}",
            f"file://{html_files[name]}?lang=zh",
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        trim_bottom(png)
        print(f"png   {png.relative_to(ROOT)}")

    if args.report:
        try:
            from PIL import Image
        except ImportError:
            print("Pillow is required for --report", file=sys.stderr)
            return 1
        for name, (png_name, _) in PAGES.items():
            im = Image.open(PNG_OUT / png_name).convert("RGB")
            px = im.load()
            w, h = im.size
            x = min(280, w - 1)
            runs, start = [], None
            for y in range(h):
                c = px[x, y]
                bg = abs(c[0] - 242) < 3 and abs(c[1] - 241) < 3 and abs(c[2] - 236) < 3
                if bg and start is None:
                    start = y
                elif not bg and start is not None:
                    if y - start >= 6:
                        runs.append((start, y - 1))
                    start = None
            print(f"{png_name}: bg gaps at x={x}: {runs}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
