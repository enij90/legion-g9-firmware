#!/usr/bin/env python3
"""Source of the Legion G7 patch: rebuilds edits.txt (next to this file) from the official main MCU
image (G6C_ISP.bin 130.9, or the official zip). Optional: edits.txt is committed, so building a
firmware with tools/g7fw.py does not need this script or keystone.

  python3 patches/g7/g7patch.py legion-g7_firmware_130.09-2.1.zip [--out G6C_ISP.bin]

Changes:
- report 3 descriptor: buttons 17-20 (Linux BTN_TRIGGER_HAPPY1-4) in a new 12th byte, same descriptor length
  (physical/unit items dropped, they are optional);
- report 3 (normal mode, sub-modes 1 and 3) sends that byte: L4, R4, M, Screenshot;
- Screenshot no longer sends Volume Down + Power (report 4) or, in sub-mode 3, the 0x43 report;
- no M shortcuts: M + key combos and M double tap are off;
- LED colours: GCM command 05 <led 1=Legion 2=M> 06 <rw> <colour 0-7, 0xFF = follow the mode> <sum8>,
  stored as 0xA0|colour in config bytes 0x50 (Legion) and 0x51 (M); any other stored value follows the mode.
"""
import argparse, hashlib, io, os, struct, sys, zipfile
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB

BASE = 0x0800B000
STOCK_SHA256 = "3e3e3093d24419e64a11576db0559441f5cfe5d6774ea8a1e9d67e4133ae45b3"  # official 130.9
TABLE = 0x0801B568          # scatterload region table
RAM = 0x20000000

def u32(b, a): return struct.unpack_from('<I', b, a - BASE)[0]

def decompress(d, src, size):
    o = bytearray(); i = src
    t = d[i]; i += 1
    while True:
        lit = t & 3
        if lit == 0: lit = d[i]; i += 1
        ml = t >> 4
        if ml == 0: ml = d[i]; i += 1
        for _ in range(lit - 1): o.append(d[i]); i += 1
        if ml:
            off = d[i]; i += 1
            if t & 0xc == 0xc: off += d[i] << 8; i += 1
            else: off += (t & 0xc) << 6
            p = len(o) - off
            for _ in range(ml + 2): o.append(o[p]); p += 1
        if len(o) >= size: return bytes(o[:size]), i
        t = d[i]; i += 1

def compress(data):
    """Greedy encoder for the Keil __decompress format above."""
    out = bytearray(); i = 0; n = len(data); lits = bytearray()
    def emit(lits, mlen, dist):
        v = len(lits) + 1                      # literal field: copies v-1 bytes, v in 1..255
        m = mlen - 2 if mlen else 0            # match field: copies m+2 bytes, 0 = no match
        tok = (v if v <= 3 else 0) | ((m if 0 < m <= 15 else 0) << 4)
        ext = bytearray()
        if v > 3: ext.append(v)
        if mlen and m > 15: ext.append(m)
        if not mlen and (tok >> 4) == 0: ext.append(0)
        offb = bytearray()
        if mlen:
            if dist <= 0x2ff and (dist >> 8) < 3:
                tok |= (dist >> 8) << 2; offb.append(dist & 0xff)
            else:
                tok |= 0xc; offb += bytes([dist & 0xff, dist >> 8])
        return bytes([tok]) + ext + lits + offb
    while i < n:
        best = (0, 0)
        for j in range(max(0, i - 0xffff), i):
            k = 0
            while i + k < n and k < 257 and data[j + k] == data[i + k]: k += 1
            if k > best[0] or (k == best[0] and k and i - j < best[1]): best = (k, i - j)
        if best[0] >= 3 and len(lits) <= 254:
            out += emit(lits, best[0], best[1]); lits = bytearray(); i += best[0]
        else:
            if len(lits) == 254:
                out += emit(lits, 0, 0); lits = bytearray()
            lits.append(data[i]); i += 1
    if lits: out += emit(lits, 0, 0)
    return bytes(out)

OLD_DESC = bytes.fromhex(
    "05010905a1018503750195088101"
    "0501750895011500250735004 63b016514093981426500".replace(' ', '') +
    "050925011901290f950f75018102"
    "750195018101"
    "050175089502158125 7f3581457fa1000930093181 02c0a1000932093581 02c0".replace(' ', '') +
    "050209c509c475089502150025ff350045ff8102"
    "c0")
NEW_DESC = bytes.fromhex(
    "05010905a1018503750195088101"
    "750895011500250709398142"                     # hat, no physical range/unit
    "050925011901290f950f75018102"
    "750195018101"
    "05017508950215812 57fa1000930093181 02c0a1000932093581 02c0".replace(' ', '') +
    "050209c509c4750895021500 25ff8102".replace(' ', '') +
    "0509191129142601009504750181029504 8101".replace(' ', '') +   # buttons 17-20 + 4 bits padding
    "c0")
DESC_AT = 0x8a4

CAVE_ASM = """
    movw r3, #0x0d84
    movt r3, #0x2000
    ldrb r2, [r3, #1]
    ubfx r1, r2, #1, #1
    ubfx r12, r2, #2, #1
    orr.w r1, r1, r12, lsl #2
    and r12, r2, #1
    orr.w r1, r1, r12, lsl #3
    ldrb r2, [r3, #9]
    ubfx r12, r2, #1, #1
    orr.w r1, r1, r12, lsl #1
    strb r1, [r0, #0xb]
    movs r1, #0xc
    b.w #0x08019a0c
"""

LED_CMD_ASM = """
    ldrb r0, [r5, #1]
    subs r6, r0, #1
    cmp r6, #1
    bhi led_out
    movw r8, #0x4554
    movt r8, #0x2000
    add r8, r8, r6
    ldrb r1, [r5, #3]
    cmp r1, #1
    bne led_read
    ldrb r1, [r5, #4]
    cmp r1, #7
    ite ls
    orrls r1, r1, #0xa0
    movhi r1, #0xff
    strb r1, [r8]
    movs r0, #0
    bl #0x08010f20
    movw r1, #0x0d28
    movt r1, #0x2000
    ldrb r1, [r1, #0x29]
    rsb r0, r6, #1
    bl #0x08013d94
led_read:
    ldrb r1, [r8]
    and r3, r1, #0xf0
    cmp r3, #0xa0
    ite eq
    andeq r1, r1, #7
    movne r1, #0xff
    movs r0, #5
    strb r0, [r4]
    ldrb r0, [r5, #1]
    strb r0, [r4, #1]
    movs r0, #6
    strb r0, [r4, #2]
    ldrb r0, [r5, #3]
    strb r0, [r4, #3]
    strb r1, [r4, #4]
    ldrb r0, [r4]
    ldrb r2, [r4, #1]
    add r0, r2
    ldrb r2, [r4, #2]
    add r0, r2
    ldrb r2, [r4, #3]
    add r0, r2
    add r0, r1
    strb r0, [r4, #5]
    movs r0, #6
    strb r0, [r7]
led_out:
    b.w #0x08012582
"""

LED_SET_ASM = """
    movw r2, #0x0d28
    movt r2, #0x2000
    ldrb r2, [r2, #0x29]
    cmp r1, r2
    bne led_store
    movw r3, #0x4555
    movt r3, #0x2000
    subs r3, r3, r0
    ldrb r3, [r3]
    and r2, r3, #0xf0
    cmp r2, #0xa0
    it eq
    andeq r1, r3, #7
led_store:
    movw r2, #0x4cfc
    movt r2, #0x2000
    movs r3, #0xc
    mla r2, r0, r3, r2
    strb r1, [r2]
    movs r3, #0
    strb r3, [r2, #1]
    strb r3, [r2, #2]
    str r3, [r2, #4]
    bx lr
"""

TBH = 0x080113F2            # tbh [pc, r0] table in the GCM dispatcher FUN_080113BC (commands 0-0x13)

def asm(ks, code, addr):
    enc, _ = ks.asm(code, addr)
    return bytes(enc)

def put(img, addr, old, new):
    o = addr - BASE
    assert img[o:o + len(old)] == old, (hex(addr), img[o:o + len(old)].hex(), old.hex())
    img[o:o + len(new)] = new

def build(stock):
    img = bytearray(stock)
    ks = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    src, dst, size, _ = struct.unpack_from('<4I', img, TABLE - BASE)
    assert (src, dst, size) == (0x0801B588, RAM, 0xD28)
    ram, end = decompress(img, src - BASE, size)
    assert end == len(img) - 3 or end <= len(img)
    assert len(OLD_DESC) == len(NEW_DESC) == 0x6e, (len(OLD_DESC), len(NEW_DESC))
    assert ram[DESC_AT:DESC_AT + len(OLD_DESC)] == OLD_DESC
    ram = bytearray(ram); ram[DESC_AT:DESC_AT + len(NEW_DESC)] = NEW_DESC
    comp = compress(bytes(ram))
    assert decompress(comp, 0, size)[0] == bytes(ram)
    img = img[:src - BASE] + bytearray(comp)
    while len(img) % 4: img.append(0)
    cave = BASE + len(img)
    img += asm(ks, CAVE_ASM, cave)
    while len(img) % 4: img.append(0)
    bl = lambda at: asm(ks, f"bl #{cave:#x}", at)
    put(img, 0x080192FA, asm(ks, "bl #0x08019a0c", 0x080192FA), bl(0x080192FA))   # sub-mode 1
    put(img, 0x08019710, asm(ks, "bl #0x08019a0c", 0x08019710), bl(0x08019710))   # sub-mode 3
    put(img, 0x08018D72, bytes.fromhex("2bd0"), bytes.fromhex("2be0"))             # beq -> b: no Vol-/Power
    put(img, 0x080194C8, bytes.fromhex("07d1"), bytes.fromhex("00bf"))             # sub-mode 3: Screenshot no 0x43 report
    put(img, 0x08014AF4, bytes.fromhex("70b5"), bytes.fromhex("7047"))             # M + key combos: bx lr
    put(img, 0x08014FC8, bytes.fromhex("08b5"), bytes.fromhex("7047"))             # M double tap: bx lr
    led_cmd = BASE + len(img)
    img += asm(ks, LED_CMD_ASM, led_cmd)
    while len(img) % 4: img.append(0)
    led_set = BASE + len(img)
    img += asm(ks, LED_SET_ASM, led_set)
    while len(img) % 4: img.append(0)
    put(img, TBH + 2 * 5, struct.pack('<H', (0x0801257E - TBH) // 2), struct.pack('<H', (led_cmd - TBH) // 2))
    put(img, 0x08013D94, bytes.fromhex("10b500eb"), asm(ks, f"b.w #{led_set:#x}", 0x08013D94))   # LED steady colour
    for at in (0x0800FA9A, 0x08010F3A):                                            # config copy of the version
        put(img, at, asm(ks, "movw r1, #0x8209" if at == 0x0800FA9A else "movw r0, #0x8209", at),
            asm(ks, "movw r1, #0x8232" if at == 0x0800FA9A else "movw r0, #0x8232", at))
    put(img, 0x08011470, asm(ks, "movs r0, #9", 0x08011470), asm(ks, "movs r0, #50", 0x08011470))   # 01 01 reply: 130.50
    return bytes(img), cave, len(comp)

def edits_text(stock, out, gap=4):
    """`offset:bytes` runs where out differs from stock; runs closer than `gap` bytes are joined."""
    lines, i = [], 0
    differs = lambda k: k >= len(stock) or stock[k] != out[k]
    while i < len(out):
        if not differs(i):
            i += 1
            continue
        j = i
        while j < len(out) and any(differs(k) for k in range(j, min(j + gap, len(out)))):
            j += 1
        while not differs(j - 1):
            j -= 1
        lines.append(f"{i:x}:{out[i:j].hex()}")
        i = j
    return "\n".join(lines) + "\n"

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('stock', help='official zip or G6C_ISP.bin')
    ap.add_argument('--out', help='also write the patched G6C_ISP.bin here')
    a = ap.parse_args()
    raw = open(a.stock, 'rb').read()
    stock = zipfile.ZipFile(io.BytesIO(raw)).read('G6C_ISP.bin') if zipfile.is_zipfile(a.stock) else raw
    assert hashlib.sha256(stock).hexdigest() == STOCK_SHA256, 'not the official 130.9 G6C_ISP.bin'
    out, cave, clen = build(stock)
    print('compressed ram %d bytes (stock 0x%x), cave at %#x, image %d bytes, sha256 %s'
          % (clen, len(stock) - (0x0801B588 - BASE), cave, len(out), hashlib.sha256(out).hexdigest()))
    if a.out:
        open(a.out, 'wb').write(out)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'edits.txt')
    text = edits_text(stock, out)
    if os.path.exists(path) and open(path).read() == text:
        print('g7: edits.txt unchanged')
    else:
        open(path, 'w', newline='\n').write(text)
        print('g7: edits.txt updated')
