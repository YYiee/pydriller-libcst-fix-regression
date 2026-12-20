"""Extract plain text from a legacy Word .doc (OLE composite) file.

Minimal implementation of the Word 97-2003 piece-table text extraction,
used only to read the thesis template outline. Requires: olefile.
"""
from __future__ import annotations

import re
import struct
import sys

import olefile


def extract_doc_text(path: str) -> str:
    ole = olefile.OleFileIO(path)
    wd = ole.openstream("WordDocument").read()
    flags = struct.unpack_from("<H", wd, 0x0A)[0]
    table_name = "1Table" if (flags & 0x0200) else "0Table"
    table = ole.openstream(table_name).read()
    fc_clx, lcb_clx = struct.unpack_from("<II", wd, 0x01A2)
    clx = table[fc_clx:fc_clx + lcb_clx]

    # walk Clx: skip Prc entries (0x01), find Pcdt (0x02)
    i = 0
    plc = None
    while i < len(clx):
        clxt = clx[i]
        if clxt == 1:
            cb = struct.unpack_from("<H", clx, i + 1)[0]
            i += 3 + cb
        elif clxt == 2:
            lcb = struct.unpack_from("<I", clx, i + 1)[0]
            plc = clx[i + 5:i + 5 + lcb]
            break
        else:
            break
    if plc is None:
        raise ValueError("no piece table found")

    n = (len(plc) - 4) // 12
    cps = [struct.unpack_from("<I", plc, 4 * k)[0] for k in range(n + 1)]
    base = 4 * (n + 1)
    out = []
    for k in range(n):
        pcd = plc[base + 8 * k:base + 8 * k + 8]
        fc = struct.unpack_from("<I", pcd, 2)[0]
        compressed = bool(fc & 0x40000000)
        off = (fc & 0x3FFFFFFF) // 2 if compressed else (fc & 0x3FFFFFFF)
        ln = cps[k + 1] - cps[k]
        if compressed:
            raw = wd[off:off + ln]
            out.append(raw.decode("cp1252", errors="replace"))
        else:
            raw = wd[off:off + ln * 2]
            out.append(raw.decode("utf-16le", errors="replace"))
    text = "".join(out)

    # clean Word control chars
    text = text.replace("\r", "\n").replace("\x07", "\n").replace("\x0b", "\n")
    text = text.replace("\x0c", "\n[PAGEBREAK]\n").replace("\x01", "[OBJ]")
    text = re.sub(r"[\x00-\x08\x0e-\x1f]", "", text)
    # keep interesting fields (HYPERLINK / TOC) readable
    return text


if __name__ == "__main__":
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else None
    t = extract_doc_text(src)
    if dst:
        with open(dst, "w", encoding="utf-8") as f:
            f.write(t)
        print("wrote", dst, len(t), "chars")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(t)
