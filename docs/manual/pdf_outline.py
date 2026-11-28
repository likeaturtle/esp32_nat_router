#!/usr/bin/env python3
"""Extract the PDF outline (bookmarks) with 1-based page numbers.

Only supports the PDFs written by LibreOffice (PDF 1.7, no object streams),
which is what the DSH office converter produces.  Used to resolve the static
page numbers cached in the generated Word table of contents.

Usage:  python3 pdf_outline.py input.pdf  -> prints JSON list on stdout
"""
import json
import re
import sys


class PdfObject:
    __slots__ = ("num", "raw", "start", "end")

    def __init__(self, num, raw):
        self.num = num
        self.raw = raw

    def __repr__(self):
        return f"<obj {self.num} {self.raw[:40]!r}>"


OBJ_RE = re.compile(rb"(?m)^(\d+)\s+(\d+)\s+obj\b")


def _skip_stream(data, pos):
    """Return index just past the object starting at pos."""
    idx = data.find(b"stream", pos)
    obj_end = data.find(b"endobj", pos)
    if idx == -1 or (obj_end != -1 and obj_end < idx):
        return obj_end + 6 if obj_end != -1 else len(data)
    # skip EOL after 'stream'
    j = idx + 6
    if data[j:j + 2] == b"\r\n":
        j += 2
    elif data[j:j + 1] in (b"\n", b"\r"):
        j += 1
    end = data.find(b"endstream", j)
    if end == -1:
        return len(data)
    endobj = data.find(b"endobj", end)
    return (endobj + 6) if endobj != -1 else len(data)


def load_objects(data):
    objs = {}
    for m in OBJ_RE.finditer(data):
        num = int(m.group(1))
        gen = int(m.group(2))
        if num in objs:  # revision: keep the last definition
            pass
        start = m.start()
        end = _skip_stream(data, m.end())
        objs[num] = PdfObject(num, data[start:end])
    return objs


REF_RE = re.compile(rb"(\d+)\s+\d+\s+R")


def refs(raw):
    return [int(x) for x in REF_RE.findall(raw)]


def _dict_value(raw, key):
    """Return bytes after key up to the end of its value (best effort)."""
    i = raw.find(key)
    if i == -1:
        return None
    j = i + len(key)
    while j < len(raw) and raw[j:j + 1] in b" \r\n\t":
        j += 1
    if raw[j:j + 1] == b"[":
        depth = 0
        k = j
        while k < len(raw):
            c = raw[k:k + 1]
            if c == b"[":
                depth += 1
            elif c == b"]":
                depth -= 1
                if depth == 0:
                    return raw[j:k + 1]
            k += 1
        return raw[j:]
    if raw[j:j + 1] == b"<" and raw[j:j + 2] != b"<<":
        k = raw.find(b">", j)
        return raw[j:k + 1] if k != -1 else raw[j:]
    if raw[j:j + 1] == b"(":
        depth = 0
        k = j
        while k < len(raw):
            c = raw[k:k + 1]
            if c == b"\\":
                k += 2
                continue
            if c == b"(":
                depth += 1
            elif c == b")":
                depth -= 1
                if depth == 0:
                    return raw[j:k + 1]
            k += 1
        return raw[j:]
    if raw[j:j + 2] == b"<<":
        depth = 0
        k = j
        while k < len(raw):
            if raw[k:k + 2] == b"<<":
                depth += 1
                k += 2
                continue
            if raw[k:k + 2] == b">>":
                depth -= 1
                k += 2
                if depth == 0:
                    return raw[j:k]
                continue
            k += 1
        return raw[j:]
    k = j
    while k < len(raw) and raw[k:k + 1] not in b" \r\n\t/<>[]":
        k += 1
    value = raw[j:k]
    # a bare number may be the first token of an indirect reference "N G R"
    m = re.match(rb"(\d+)\s+(\d+)\s+R\b", raw[j:j + 48])
    if m is not None:
        return m.group(0)
    return value


def pdf_string(raw):
    """Decode a PDF literal or hex string to text."""
    raw = raw.strip()
    if raw.startswith(b"<") and raw.endswith(b">"):
        hexdata = re.sub(rb"\s", b"", raw[1:-1])
        if len(hexdata) % 2:
            hexdata += b"0"
        try:
            data = bytes.fromhex(hexdata.decode())
        except ValueError:
            return ""
    elif raw.startswith(b"("):
        data = _unescape_literal(raw[1:-1])
    else:
        return ""
    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be", "replace")
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    return data.decode("utf-8", "replace")


def _unescape_literal(data):
    out = bytearray()
    i = 0
    while i < len(data):
        c = data[i:i + 1]
        if c == b"\\":
            n = data[i + 1:i + 2]
            if n in (b"n", b"r", b"t", b"b", b"f", b"(", b")", b"\\"):
                out += {b"n": b"\n", b"r": b"\r", b"t": b"\t",
                        b"b": b"\b", b"f": b"\f"}.get(n, n)
                i += 2
                continue
            if n.isdigit():
                m = re.match(rb"[0-7]{1,3}", data[i + 1:i + 4])
                out.append(int(m.group(0), 8))
                i += 1 + len(m.group(0))
                continue
            if n in (b"\r", b"\n"):
                i += 2
                continue
            i += 2
            continue
        out += c
        i += 1
    return bytes(out)


def page_index(objs):
    """Map page object number -> 1-based page number, following /Pages tree."""
    catalog = None
    for o in objs.values():
        if b"/Catalog" in o.raw:
            catalog = o
            break
    order = []

    def walk(num, depth=0):
        if depth > 32 or num not in objs:
            return
        raw = objs[num].raw
        if b"/Type/Page" in raw.replace(b" ", b"") or \
                re.search(rb"/Type\s*/Page(?![s])", raw):
            order.append(num)
            return
        kids = _dict_value(raw, b"/Kids")
        if kids is None:
            return
        for r in refs(kids):
            walk(r, depth + 1)

    def walk_pages(num):
        if num not in objs:
            return
        raw = objs[num].raw
        kids = _dict_value(raw, b"/Kids")
        if kids is not None:
            for r in refs(kids):
                walk_pages(r)
        else:
            order.append(num)

    if catalog is not None:
        pages_ref = refs(_dict_value(catalog.raw, b"/Pages") or b"")
        if pages_ref:
            walk_pages(pages_ref[0])
    if not order:  # fallback: object order
        for o in objs.values():
            if re.search(rb"/Type\s*/Page(?![s])", o.raw):
                order.append(o.num)
    return {num: i + 1 for i, num in enumerate(order)}


def outline(objs):
    catalog = None
    for o in objs.values():
        if b"/Type/Catalog" in o.raw.replace(b" ", b"") or \
                re.search(rb"/Type\s*/Catalog", o.raw):
            catalog = o
            break
    root = None
    if catalog is not None:
        r = refs(_dict_value(catalog.raw, b"/Outlines") or b"")
        if r and r[0] in objs:
            root = objs[r[0]]
    if root is None:
        for o in objs.values():
            if b"/Outlines" in o.raw and b"/First" in o.raw:
                root = o
                break
    entries = []
    if root is None:
        return entries
    first = refs(_dict_value(root.raw, b"/First") or b"")
    if not first:
        return entries

    def item_dest(raw):
        d = _dict_value(raw, b"/Dest")
        if d is None:
            a = _dict_value(raw, b"/A")
            if a is not None:
                d = _dict_value(a, b"/D")
        if d is None:
            return None
        r = refs(d)
        return r[0] if r else None

    def walk(num, depth):
        seen = set()
        while num and num not in seen and depth < 64:
            seen.add(num)
            o = objs.get(num)
            if o is None:
                return
            raw = o.raw
            title = _dict_value(raw, b"/Title")
            if title is not None:
                entries.append((depth, pdf_string(title), item_dest(raw)))
            child = refs(_dict_value(raw, b"/First") or b"")
            if child:
                walk(child[0], depth + 1)
            nxt = refs(_dict_value(raw, b"/Next") or b"")
            num = nxt[0] if nxt else None

    walk(first[0], 0)
    return entries


def main():
    path = sys.argv[1]
    data = open(path, "rb").read()
    objs = load_objects(data)
    pages = page_index(objs)
    entries = outline(objs)
    result = [{"level": d, "title": t, "page": pages.get(p) if p else None}
              for d, t, p in entries]
    json.dump(result, sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()
