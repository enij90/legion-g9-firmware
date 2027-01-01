#!/usr/bin/env python3
"""Flash a GameSir G8+ MFi firmware image from a computer, without the GameSir app.

Same Jieli USB bootloader protocol as the Legion G9 (see g9flash.py), as the GameSir app does it
(gsw 5.8.20, ota/zhiwan/i.java + libJieLiUsbOta.so):

  1. The running controller gets `03 01` on its vendor HID interface (usage page 0xFF7A) and
     restarts into its bootloader, USB 3537:2001. The app only does it in Android mode (3537:0112);
     in the firmware that command does not look at the mode, so Xbox mode (3537:1125) is taken too
     (not tried on a pad yet: if nothing happens, switch to Android mode).
  2. The bootloader (usage page 0xFF00) takes 64-byte packets: C0 init -> update zone, C4 block
     CRCs, C2 erase, C3 write (41 bytes a packet), CA leave.

The G8+ MFi ota.bin has the G9 layout with the app zone at file offset 0x5000 (G9: 0x4000). Where
the zone sits in flash is only known from the bootloader's answer (G9: 0x1000), so:
  - `check` is read-only: it reads the zone and the block CRCs, compares them with the image and
    leaves the bootloader. Run it first.
  - the zone must start at file 0x5000 (the loader table's app_dir_head), its flash offset must be
    0x1000..0x5000 on a block boundary, and it must hold the whole image, or nothing is erased
  - only images with the official loader zone (8900 and 9011 share it), a G8MF header and valid
    app area CRCs are taken
  - block 0 (the app header the bootloader checks) is erased first and written last: a cut at any
    point leaves the old firmware or the bootloader, where this tool can flash again

  python3 g8flash.py probe                        list GameSir HID interfaces (sends nothing)
  python3 g8flash.py info                         firmware version and settings of the running
                                                  controller, Android or Xbox mode (only reads)
  python3 g8flash.py rumble                       half a second on both motors (GCM 04)
  python3 g8flash.py check FW [--switch] [--read-diff]   compare the controller with FW, change
                                                  nothing; --read-diff saves the blocks that differ
  python3 g8flash.py flash FW [--switch] [--force]   flash (asks before erasing); --force rewrites
                                                  every block, even those already equal
  python3 g8flash.py reboot                       leave the bootloader without flashing
  python3 g8flash.py dryrun FW                    simulate a flash, power cuts included
  python3 g8flash.py selftest

FW is the official G8-Plus-MFi-firmware-8900.zip, its ota.bin, or an ota.bin built on it.
On Linux it talks to /dev/hidraw* directly (needs root, or write access to the node); elsewhere it
needs the `hidapi` Python package (pip install hidapi).
"""
import argparse
import binascii
import glob
import hashlib
import os
import random
import select
import struct
import sys
import time
import zipfile

VID = 0x3537
APP_PID, DFU_PID, XBOX_PID = 0x0112, 0x2001, 0x1125
MODES = {APP_PID: "Android mode", XBOX_PID: "Xbox mode"}
PAGE_APP, PAGE_DFU = 0xFF7A, 0xFF00
SIZE = 0x3F000
APP_ZONE = 0x5000                       # file offset of the update zone (app_dir_head)
LOADER_8900 = "f59666e46345fdc378764985795b39110657eb48db13bf1e07dd0a77faf2c6df"
STOCK = {"3c35f03453e97eedcc0e47bc59423f8c4c27d242e651918114737a98c0774fc5": "stock 8900",
         "ff1bbc176c348eeb08f54bf3af76a7d4c92c2bb8c68877694b1fdb99818bd9b3": "stock 9011"}
ALIGNS = (0x1000, 0x100)
KEY = bytes.fromhex("4e61bc00")         # XOR key over cmd .. payload
INIT, CHECK, ERASE, WRITE, CRC, LEAVE = 0xC0, 0xC1, 0xC2, 0xC3, 0xC4, 0xCA
CHUNK = 41                              # data bytes per write packet, as the app


def crc16(data, crc=0):
    """CRC-16/XMODEM."""
    return binascii.crc_hqx(bytes(data), crc)


PAIRS = {crc16(bytes((a, b))): bytes((a, b)) for a in range(256) for b in range(256)}


def xor(buf, start, count):
    for i in range(count):
        buf[start + i] ^= KEY[i % 4]


def packet(cmd, payload=b""):
    """AA 55, length (payload + 2), then cmd, status 0, payload (XORed), CRC16, zero padding."""
    length = len(payload) + 2
    if length + 6 > 64:
        raise ValueError("payload too long")
    buf = bytearray(64)
    buf[0:4] = b"\xaa\x55" + struct.pack("<H", length)
    buf[4] = cmd
    buf[6:6 + len(payload)] = payload
    xor(buf, 4, length)
    buf[4 + length:6 + length] = struct.pack("<H", crc16(buf[:4 + length]))
    return bytes(buf)


def unpack(raw):
    """Reply -> (cmd, status, 58 payload bytes)."""
    if raw is None or len(raw) < 64:
        raise IOError("no or short reply from the bootloader")
    buf = bytearray(raw[:64])
    xor(buf, 4, 60)
    if buf[:2] != b"\xaa\x55":
        raise IOError(f"bad reply {bytes(buf[:8]).hex()}")
    return buf[4], buf[5], bytes(buf[6:])


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def area_crc_ok(data):
    """Decrypt the app area's first entry (app_area_head) and check its header and data CRCs."""
    def plain(o, n):    # SFC key 0x3496, seed = key ^ (area offset >> 2), 32-byte blocks
        out = bytearray(data[APP_ZONE + o:APP_ZONE + o + n])
        for b in range(0, n, 32):
            s = (0x3496 ^ ((o + b) >> 2)) & 0xFFFF
            for i in range(b, min(b + 32, n)):
                out[i] ^= s & 0xFF
                s = ((s << 1) & 0xFFFF) ^ (0x1021 if s & 0x8000 else 0)
        return bytes(out)
    head = plain(0, 32)
    hc, dc, _, length = struct.unpack_from("<HHII", head)
    if head[16:29] != b"app_area_head" or crc16(head[2:]) != hc or not 0x20 < length <= SIZE - APP_ZONE:
        return False
    return crc16(plain(0x20, length - 0x20)) == dc


def read_image(path):
    """An official-8900-based G8+ MFi ota.bin (or a zip holding one) -> bytes. Refuses anything else."""
    if zipfile.is_zipfile(path):
        z = zipfile.ZipFile(path)
        name = next((n for n in z.namelist() if n.endswith("ota.bin")), None)
        if name is None:
            sys.exit(f"{path}: no ota.bin in the zip")
        data = z.read(name)
    else:
        data = open(path, "rb").read()
    if data[4:8] != b"G8MF" or data[0x10:0x1C] != b"AC695X_TRANS" or len(data) != SIZE:
        sys.exit(f"{path}: not a G8+ MFi ota.bin")
    if sha256(data[:APP_ZONE]) != LOADER_8900:
        sys.exit(f"{path}: the loader zone is not the one of the official 8900 firmware: refusing")
    if not area_crc_ok(data):
        sys.exit(f"{path}: the app area does not decrypt to a valid app_area_head (CRC): refusing")
    return data


class Bootloader:
    """Host side of the protocol over a transport with xfer(packet, reply) -> 64 bytes or None."""

    def __init__(self, link, log=print):
        self.link, self.log = link, log

    def call(self, cmd, payload=b"", reply=True):
        raw = self.link.xfer(packet(cmd, payload), reply)
        if not reply:
            return None
        rcmd, status, data = unpack(raw)
        if rcmd != cmd:
            raise IOError(f"reply to {cmd:#x} is for {rcmd:#x}")
        if status:
            raise IOError(f"command {cmd:#x} failed with status {status}")
        return data

    def init(self):
        name = b"app_dir_head".ljust(16, b"\0") + b"\0"
        for attempt in range(5):
            try:
                data = self.call(INIT, name)
                addr, length, offset, align = struct.unpack_from("<4I", data)
                if attempt:
                    self.drain()    # a late first reply would be taken as the next command's answer
                return dict(addr=addr, length=length, offset=offset, align=align)
            except IOError as e:
                self.log(f"init: {e}, retrying")
                time.sleep(0.2)
        raise IOError("the bootloader does not answer init")

    def drain(self):
        drain = getattr(self.link, "drain", None)
        if drain:
            n = drain()
            if n:
                self.log(f"init: dropped {n} late repl{'y' if n == 1 else 'ies'}")

    def crcs(self, addr, count, block):
        out = []
        while count:
            n = min(count, 16)
            data = self.call(CRC, struct.pack("<III", addr, n * block, block))
            out += struct.unpack_from(f"<{n}H", data)
            addr, count = addr + n * block, count - n
        return out

    def crc_at(self, addr, block):
        """One block CRC, asked again if a reply is lost: a reply does not say which address it is for."""
        for attempt in range(3):
            try:
                return self.crcs(addr, 1, block)[0]
            except (IOError, struct.error) as e:
                error = e
                self.drain()
        raise IOError(f"CRC at {addr:#x}: {error}")

    def read(self, addr, before, crc):
        """The block at addr (its CRC is known) through the CRC command alone, from the contents of the
        block before it.

        The bootloader (disassembled, the same in 8900 and 9011) works out every CRC over one whole flash
        block, whatever block size is asked, but takes any start address. Moving that window on by 2 bytes
        brings in 2 unknown bytes at its end, and the CRC16 gives them back. That always gives some bytes,
        and one wrong reply spoils 4 of them unseen: a window ending between the two checks each step."""
        size = len(before)
        known = bytearray(before)
        for k in range(2, size + 1, 2):
            got = self.crc_at(addr - size + k, size)
            state, pair = crc16(known[k:]), PAIRS[got]
            known += bytes((pair[0] ^ state >> 8, pair[1] ^ state & 0xFF))
            if self.crc_at(addr - size + k - 1, size) != crc16(known[k - 1:k - 1 + size]):
                raise IOError(f"read of {addr:#x} does not match its CRC at {k - 2:#x}")
        if got != crc:
            raise IOError(f"read of {addr:#x} does not match its CRC")
        return bytes(known[size:])

    def erase(self, addr, size):
        step, kind = (0x100, 1) if size == 0x100 else (0x1000, 2)
        for a in range(addr, addr + size, step):
            self.call(ERASE, struct.pack("<II", a, kind))

    def write(self, addr, data):
        for o in range(0, len(data), CHUNK):
            part = data[o:o + CHUNK]
            self.call(WRITE, struct.pack("<II", addr + o, len(part)) + part)

    def leave(self):
        self.call(LEAVE, reply=False)

    @staticmethod
    def zone_problems(zone, size):
        bad = []
        if zone["addr"] != APP_ZONE:
            bad.append(f"zone starts at file {zone['addr']:#x}, expected {APP_ZONE:#x}")
        if zone["align"] not in ALIGNS:
            bad.append(f"block size {zone['align']:#x}")
        else:
            if zone["length"] < size - APP_ZONE:
                bad.append(f"zone length {zone['length']:#x} is shorter than the image")
            if not 0x1000 <= zone["offset"] <= APP_ZONE or zone["offset"] % 0x1000:
                bad.append(f"zone is at flash {zone['offset']:#x}, outside 0x1000..0x5000 or off a 4 KiB boundary")
        return bad

    def plan(self, image):
        """init + CRC read: (zone, block, base, data, want, have). Raises IOError on a bad zone."""
        zone = self.init()
        self.log("update zone: " + ", ".join(f"{k} {v:#x}" for k, v in zone.items()))
        bad = self.zone_problems(zone, len(image))
        if bad:
            raise IOError("unexpected update zone (" + "; ".join(bad) + "), nothing erased")
        block, base = zone["align"], zone["offset"]
        data = bytearray(image[APP_ZONE:])
        n = -(-len(data) // block)
        data += b"\xff" * (n * block - len(data))
        want = [crc16(data[i * block:(i + 1) * block]) for i in range(n)]
        return zone, block, base, data, want, self.crcs(base, n, block)

    def check(self, image, found=None):
        """Read-only: returns (zone, blocks, blocks that differ); always leaves the bootloader.
        found(block number, controller's bytes, image's bytes) is called for the first 4 that differ."""
        try:
            zone, block, base, data, want, have = self.plan(image)
            diff = [i for i in range(len(want)) if want[i] != have[i]]
            before = None                               # (number, contents) of the last block read
            for i in diff[:4] if found else ():
                self.log(f"block {i}: CRC here {have[i]:#06x}, image {want[i]:#06x}; reading it "
                         f"({block} short reads, do not unplug) ...")
                if i == 0:
                    self.log("block 0: not readable, there is no known block before it")
                    continue
                if before is None or before[0] != i - 1:
                    if i - 1 in diff:
                        self.log(f"block {i}: not readable, the block before it is not known")
                        continue
                    before = i - 1, bytes(data[(i - 1) * block:i * block])
                try:
                    before = i, self.read(base + i * block, before[1], have[i])
                except (IOError, struct.error) as e:
                    self.log(f"block {i}: not readable: {e}")
                    break
                found(i, before[1], bytes(data[i * block:(i + 1) * block]))
            return zone, len(want), diff
        finally:
            try:
                self.leave()
            except Exception:
                pass

    def update(self, image, confirm=lambda plan: True, progress=lambda f: None, force=False):
        erased = False
        try:
            zone, block, base, data, want, have = self.plan(image)
            n = len(want)
            diff = [i for i in range(n) if want[i] != have[i] or force]
            self.log(f"{n} blocks of {block:#x}, {sum(want[i] != have[i] for i in range(n))} differ"
                     + (", rewriting all (--force)" if force else ""))
            if not diff:
                self.log("the controller already has this image; leaving the bootloader")
                self.leave()
                return True
            if not confirm(dict(zone, blocks=n, differ=len(diff))):
                raise IOError("cancelled, nothing erased")
            erased = True
            self.erase(base, block)                     # block 0 first: app header gone
            for i in range(1, n):
                if i in diff:
                    self.erase(base + i * block, block)
                    self.write(base + i * block, data[i * block:(i + 1) * block])
                progress(i / n)
            self.write(base + CHUNK, data[CHUNK:block])  # block 0, header chunk last
            self.write(base, data[:CHUNK])
            if self.crcs(base, n, block) != want:
                raise IOError("verify failed: the controller stays in the bootloader, flash again")
            progress(1.0)
            self.log("update ok, restarting the controller")
            self.leave()
            return True
        except (IOError, struct.error) as e:
            if not erased:
                try:
                    self.leave()
                except Exception:
                    pass
            raise IOError(str(e)) from e


class Simulator:
    """Bootloader model for dry runs: flash indexed by file offset, zone at APP_ZONE."""

    def __init__(self, flash, zone=None, check=None):
        self.flash = bytearray(flash) + b"\xff" * 0x10000
        self.zone = zone or dict(addr=APP_ZONE, length=0xFFFFFFFF, offset=0x1000, align=0x1000)
        self.check, self.count, self.left = check, {}, False

    def at(self, addr, size):
        if addr < self.zone["offset"]:
            raise AssertionError(f"address {addr:#x} below the zone")
        o = self.zone["addr"] + addr - self.zone["offset"]
        if o + size > len(self.flash):
            raise AssertionError(f"address {addr:#x} past the flash")
        return o

    def xfer(self, pkt, reply=True):
        assert len(pkt) == 64 and pkt[:2] == b"\xaa\x55"
        length = struct.unpack_from("<H", pkt, 2)[0]
        assert crc16(pkt[:4 + length]) == struct.unpack_from("<H", pkt, 4 + length)[0], "bad CRC"
        buf = bytearray(pkt)
        xor(buf, 4, length)
        cmd, data = buf[4], bytes(buf[6:4 + length])
        self.count[cmd] = self.count.get(cmd, 0) + 1
        out = b""
        if cmd == INIT:
            z = self.zone
            out = struct.pack("<4I", z["addr"], z["length"], z["offset"], z["align"])
        elif cmd == CRC:
            addr, size, block = struct.unpack("<III", data)
            # as the real one: the block asked only sets how many CRCs, each is over a whole flash block
            count, real = size // block, self.zone["align"]
            o = self.at(addr, count * real)
            out = b"".join(struct.pack("<H", crc16(self.flash[o + i * real:o + (i + 1) * real])) for i in range(count))
        elif cmd == ERASE:
            addr, kind = struct.unpack("<II", data)
            size = {1: 0x100, 2: 0x1000}[kind]
            o = self.at(addr, size)
            self.flash[o:o + size] = b"\xff" * size
        elif cmd == WRITE:
            addr, size = struct.unpack_from("<II", data)
            o = self.at(addr, size)
            assert all(b == 0xFF for b in self.flash[o:o + size]), f"write over unerased {addr:#x}"
            self.flash[o:o + size] = data[8:8 + size]
        elif cmd == LEAVE:
            self.left = True
            return None
        if self.check:
            self.check(self.flash)
        rep = bytearray(64)
        rep[0:4] = b"\xaa\x55" + struct.pack("<H", len(out) + 2)
        rep[4] = cmd
        rep[6:6 + len(out)] = out
        xor(rep, 4, len(out) + 2)
        return bytes(rep)


def power_cut_check(old, new):
    """After every packet: a valid app header must sit over the whole old or the whole new image."""
    states = dict(old=0, new=0, bootloader=0)
    heads = {old[APP_ZONE:APP_ZONE + 32], new[APP_ZONE:APP_ZONE + 32]} - {b"\xff" * 32}

    def check(flash):
        if bytes(flash[APP_ZONE:APP_ZONE + 32]) not in heads:
            states["bootloader"] += 1
        elif flash[APP_ZONE:len(new)] == old[APP_ZONE:]:
            states["old"] += 1
        elif flash[APP_ZONE:len(new)] == new[APP_ZONE:]:
            states["new"] += 1
        else:
            raise AssertionError("valid app header over a half-written app")
    return check, states


# --- USB access -------------------------------------------------------------------------------

class Device:
    """One HID interface: Linux hidraw node, or hidapi elsewhere."""

    def __init__(self, info):
        self.info = info
        if info["path"].startswith("/dev/hidraw"):
            self.fd = os.open(info["path"], os.O_RDWR)
            self.dev = None
        else:
            import hid
            self.dev = hid.device()
            self.dev.open_path(info["path"])

    def send(self, data):
        report = b"\x00" + data              # no report ID
        n = os.write(self.fd, report) if self.dev is None else self.dev.write(report)
        if n < 0:
            raise IOError("HID write failed")

    def receive(self, timeout=1.0):
        if self.dev is not None:
            r = self.dev.read(64, int(timeout * 1000))
            return bytes(r) if len(r) >= 64 else None
        if select.select([self.fd], [], [], timeout)[0]:
            r = os.read(self.fd, 64)
            return r if len(r) >= 64 else None
        return None

    def xfer(self, pkt, reply=True):
        self.send(pkt)
        return self.receive() if reply else None

    def drain(self, quiet=0.5):
        n = 0
        while n < 16 and self.receive(quiet) is not None:
            n += 1
        return n

    def close(self):
        os.close(self.fd) if self.dev is None else self.dev.close()


def usage_page(descriptor):
    if descriptor[:1] == b"\x06" and len(descriptor) >= 3:
        return descriptor[1] | descriptor[2] << 8
    if descriptor[:1] == b"\x05" and len(descriptor) >= 2:
        return descriptor[1]
    return None


def all_interfaces():
    """Every HID interface with VID 3537: dicts with pid, page, path, name."""
    found = []
    if sys.platform.startswith("linux"):
        for node in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
            try:
                uevent = open(f"{node}/device/uevent").read()
                desc = open(f"{node}/device/report_descriptor", "rb").read()
            except OSError:
                continue
            fields = dict(line.split("=", 1) for line in uevent.splitlines() if "=" in line)
            _, vid, pid = (int(x, 16) for x in fields.get("HID_ID", "0:0:0").split(":"))
            if vid == VID:
                found.append(dict(pid=pid, page=usage_page(desc), name=fields.get("HID_NAME", ""),
                                  path="/dev/" + os.path.basename(node)))
    else:
        import hid
        for d in hid.enumerate(VID, 0):
            found.append(dict(pid=d["product_id"], page=d["usage_page"], name=d["product_string"],
                              path=d["path"].decode() if isinstance(d["path"], bytes) else d["path"]))
    return found


def find(pid, page):
    hits = [d for d in all_interfaces() if d["pid"] == pid and d["page"] == page]
    if len({d["path"] for d in hits}) > 1:
        sys.exit("more than one G8+ MFi found: connect only one (see probe)")
    return hits[0] if hits else None


def running():
    """The pad's vendor interface in whichever mode it is, or None."""
    return find(APP_PID, PAGE_APP) or find(XBOX_PID, PAGE_APP)


def wait(get, seconds):
    end = time.time() + seconds
    while time.time() < end:
        hit = get()
        if hit:
            return hit
        time.sleep(0.5)
    return None


# --- commands ---------------------------------------------------------------------------------

def cmd_probe(_):
    found = all_interfaces()
    if not found:
        print("no GameSir (3537) HID interface found")
    for d in found:
        role = {**MODES, DFU_PID: "bootloader"}.get(d["pid"], "other")
        page = f"{d['page']:#06x}" if d["page"] is not None else "?"
        print(f"{role:12} {VID:04x}:{d['pid']:04x} usage page {page} {d['path']} {d['name']}")


def settings_reads():
    """Read-only GCM frames of `info`: (name, frame, reply header, reply -> value). All run on
    stock 8900 and 9011 in an emulator, in both report sizes: each is answered, none hangs."""
    def add_sum(*b):
        return bytes(b) + bytes([sum(b) & 0xFF])
    zones = ("left stick inner", "right stick inner", "left stick outer", "right stick outer",
             "left trigger start", "right trigger start", "left trigger end", "right trigger end")
    reads = [("firmware", bytes([0x01, 0x01]), b"\xc9", lambda p: {0x89: "8900", 0x90: "9011"}.get(p[11], f"? ({p[11]:#04x})"))]
    reads += [(f"dead zone, {n}", add_sum(0x07, z, 6, 0, 0), bytes([0x07, z]), lambda p: p[4])
              for z, n in enumerate(zones, 1)]
    reads += [("quick trigger L/R (1 on, 2 off)", add_sum(0x21, 0, 1, 1), b"\x21\x00", lambda p: f"{p[2]}/{p[3]}")]
    reads += [(f"function {f}", add_sum(0x23, f, 6, 0, 0), bytes([0x23, f]), lambda p: p[4]) for f in (1, 4)]
    reads += [("vibration L/R", add_sum(0x25, 1, 13, *[0] * 9), b"\x25\x01", lambda p: f"{p[4]}/{p[8]}"),
              ("layout", add_sum(0x1E, 0), b"\x1e", lambda p: f"{p[1]:#04x}")]
    reads += [(f"paddle {n}", add_sum(0x1F, 0, i, 0, 0), bytes([0x1F, 0, i]), lambda p: p[3:5].hex(" "))
              for i, n in ((1, "left"), (2, "right"))]
    return reads


def full_report(data):
    """The frame as a whole 64-byte report. The firmware wants the sum of the frame in the last byte it
    received, not after the data (only 01, 03, 04 and 0D skip that check)."""
    data = data + bytes(63 - len(data))
    return data + bytes([sum(data) & 0xFF])


def read_settings(dev):
    for name, data, head, value in settings_reads():
        reply = None
        for report in (data, full_report(data)):     # as the GameSir app sends it, then full size
            dev.send(report)
            end = time.time() + 0.5
            while reply is None and (left := end - time.time()) > 0:
                p = dev.receive(left)
                if p and p[:len(head)] == head:
                    reply = p
            if reply:
                break
        yield name, value(reply) if reply else "no reply", reply


def cmd_info(_):
    d = running()
    if d is None:
        sys.exit("no running G8+ MFi with its vendor interface found (see probe)")
    print(f"{VID:04x}:{d['pid']:04x} ({MODES[d['pid']]})")
    dev = Device(d)
    try:
        for name, value, reply in read_settings(dev):
            # bytes 1-6 of the firmware reply are the pad's address and 13-16 its id: not shown, the
            # output gets posted in public
            raw = "" if not reply else (reply[7:13] if name == "firmware" else reply[:16]).hex(" ")
            print(f"{name:33}{value!s:10}" + (f"[{raw}]" if raw else ""))
    finally:
        dev.close()


def cmd_rumble(_):
    """04 <left strength> <time> <right strength> <time>: strength 0-255, time in 250 ms units."""
    d = running()
    if d is None:
        sys.exit("no running G8+ MFi with its vendor interface found (see probe)")
    dev = Device(d)
    try:
        dev.send(bytes([0x04, 0x80, 2, 0x80, 2]) + bytes(59))
    finally:
        dev.close()
    print(f"{MODES[d['pid']]}: sent, both grips should have vibrated for half a second")


def switch():
    d = running()
    if d is None:
        sys.exit("no running G8+ MFi with its vendor interface found (see probe)")
    dev = Device(d)
    try:
        dev.send(bytes([0x03, 0x01]) + bytes(62))
    finally:
        dev.close()
    print("sent the switch, waiting for the bootloader ...")
    hit = wait(lambda: find(DFU_PID, PAGE_DFU), 20)
    if not hit:
        sys.exit("the bootloader did not show up within 20 s (see probe)"
                 + ("; try again in Android mode" if d["pid"] == XBOX_PID else ""))
    print("bootloader ready")
    return hit


def bootloader(a):
    d = switch() if a.switch else find(DFU_PID, PAGE_DFU)
    if d is None:
        sys.exit("no G8+ MFi in its bootloader: add --switch")
    return d


def show_diff(number, have, want):
    """Where a block differs, without its contents: they may be the pad's own id, the output is public."""
    diff = [i for i in range(len(have)) if have[i] != want[i]]
    end = len(want.rstrip(b"\xff"))
    runs = []
    for i in diff:                              # bytes that differ, joined when less than 16 apart
        if runs and i - runs[-1][1] < 16:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    name = f"g8-block{number}.bin"
    with open(name, "wb") as f:
        f.write(have)
    print(f"block {number}: read and checked, {len(diff)} bytes differ, {sum(i >= end for i in diff)} of them after "
          f"the image's last byte ({end:#x})")
    print("  where: " + ", ".join(f"{a:#x}..{b:#x}" for a, b in runs[:12]) + (" ..." if len(runs) > 12 else ""))
    print(f"  of these, erased here (ff): {sum(have[i] == 0xFF for i in diff)}, zero here: "
          f"{sum(have[i] == 0 for i in diff)}, written over the image without erasing: "
          f"{'possible' if all(have[i] & want[i] == have[i] for i in diff) else 'no'}")
    print(f"  saved as {name} (keep it, do not post it)")


def cmd_check(a):
    image = read_image(a.firmware)
    print(f"image: ota.bin sha256 {sha256(image)}" + f" ({STOCK.get(sha256(image), 'not a stock image')})")
    dev = Device(bootloader(a))
    try:
        zone, n, diff = Bootloader(dev).check(image, show_diff if a.read_diff else None)
    except IOError as e:
        sys.exit(f"FAILED: {e}")
    finally:
        dev.close()
    print(f"{n} blocks, {n - len(diff)} equal to the image, {len(diff)} differ"
          + (f": {', '.join(map(str, diff[:20]))}{' ...' if len(diff) > 20 else ''}" if diff else ""))
    print("nothing was erased or written; left the bootloader"
          + ("" if wait(running, 10) else " (not back yet: replug it)"))


def cmd_flash(a):
    image = read_image(a.firmware)
    print(f"image: ota.bin sha256 {sha256(image)}" + f" ({STOCK.get(sha256(image), 'not a stock image')})")
    d = bootloader(a)

    def confirm(plan):
        print(f"will rewrite {plan['differ']} of {plan['blocks']} blocks ({plan['align']:#x} bytes each)"
              f" at flash {plan['offset']:#x}")
        return a.yes or input("type YES to flash: ").strip() == "YES"

    dev = Device(d)
    try:
        Bootloader(dev).update(image, confirm, lambda f: print(f"\r{f * 100:5.1f}%", end="", flush=True), a.force)
    except IOError as e:
        print()
        sys.exit(f"FAILED: {e}")
    finally:
        dev.close()
    print()
    if wait(running, 10):
        print("the controller is running again")
    else:
        print("the controller did not come back within 10 s: unplug it and plug it in again")


def cmd_reboot(_):
    d = find(DFU_PID, PAGE_DFU)
    if d is None:
        sys.exit("no G8+ MFi in its bootloader")
    dev = Device(d)
    try:
        Bootloader(dev).leave()
    finally:
        dev.close()
    print("left the bootloader" + ("" if wait(running, 10) else "; not back yet: replug it"))


def simulate(old, new, zone=None, force=False):
    check, states = power_cut_check(old, new)
    sim = Simulator(old, zone, check)
    assert Bootloader(sim, log=lambda *x: None).update(new, force=force)
    assert bytes(sim.flash[:len(new)]) == new and sim.left
    return sim, states


def cmd_dryrun(a):
    image = read_image(a.firmware)
    for name, old, force in (("over an erased app zone", image[:APP_ZONE] + b"\xff" * (SIZE - APP_ZONE), False),
                             ("over itself, --force", image, True)):
        sim, states = simulate(old, image, force=force)
        names = {INIT: "init", CRC: "crc", ERASE: "erase", WRITE: "write", LEAVE: "leave"}
        print(f"{name}: " + ", ".join(f"{names[k]} {v}" for k, v in sorted(sim.count.items())))
        print(f"  a power cut after any packet leaves: old firmware {states['old']} times, bootloader "
              f"{states['bootloader']} times, new firmware {states['new']} times, never a broken app")


def cmd_selftest(_):
    assert crc16(b"123456789") == 0x31C3
    rnd = random.Random(1)
    size = APP_ZONE + 0x9100
    new = bytes(rnd.randrange(256) for _ in range(size))
    cases = [new[:APP_ZONE] + b"\xff" * (size - APP_ZONE), new[:0x9000] + bytes(size - 0x9000),
             new[:0xB000] + bytes(0x1000) + new[0xC000:], new]
    for old in cases:
        simulate(old, new)
    sim, states = simulate(new, new, force=True)
    assert sim.count[ERASE] == -(-(size - APP_ZONE) // 0x1000) and states["bootloader"]
    sim = Simulator(new)
    Bootloader(sim, log=lambda *x: None).update(new)
    assert ERASE not in sim.count and sim.left
    for off in (0x2000, 0x5000):
        simulate(cases[0], new, dict(addr=APP_ZONE, length=0xFFFFFFFF, offset=off, align=0x1000))
    good = dict(addr=APP_ZONE, length=0xFFFFFFFF, offset=0x1000, align=0x1000)
    for zone in (dict(addr=0x4000), dict(offset=0), dict(offset=0x6000), dict(offset=0x1800),
                 dict(align=0x10000), dict(length=0x1000)):
        sim = Simulator(new, dict(good, **zone))
        for run in (lambda b: b.update(cases[1]), lambda b: b.check(cases[1])):
            try:
                run(Bootloader(sim, log=lambda *x: None))
                raise AssertionError(f"zone {zone} accepted")
            except IOError:
                pass
        assert ERASE not in sim.count and WRITE not in sim.count and sim.left
    sim = Simulator(cases[1])
    zone, n, diff = Bootloader(sim, log=lambda *x: None).check(new)
    assert n == 10 and diff and ERASE not in sim.count and WRITE not in sim.count and sim.left
    assert len(PAIRS) == 0x10000
    tail = bytearray(new)
    tail[0xDF00:0xDF10] = b"pad's own number"
    sim, got = Simulator(tail), []
    _, _, diff = Bootloader(sim, log=lambda *x: None).check(new, lambda *x: got.append(x))
    assert diff == [8] and got == [(8, bytes(tail[0xD000:0xE000]), new[0xD000:0xE000])]
    assert set(sim.count) == {INIT, CRC, LEAVE} and sim.left
    two = bytearray(tail)                       # two blocks in a row, and block 0, which cannot be read
    two[0xE010:0xE012] = b"ab"
    two[APP_ZONE] ^= 1
    sim, got = Simulator(two), []
    assert Bootloader(sim, log=lambda *x: None).check(new, lambda *x: got.append(x))[2] == [0, 8, 9]
    assert [(i, have) for i, have, _ in got] == [(8, bytes(two[0xD000:0xE000])),
                                                 (9, bytes(two[0xE000:0xE100]) + b"\xff" * 0xF00)]

    class Flaky(Simulator):
        """Loses some replies, or answers call number `wrong` with another block's CRC."""
        wrong, calls = 0, 0

        def xfer(self, pkt, reply=True):
            self.calls += 1
            if self.calls == self.wrong:
                return super().xfer(packet(CRC, struct.pack("<III", self.zone["offset"], 0x1000, 0x1000)))
            raw = super().xfer(pkt, reply)
            return None if self.calls % 300 == 0 and not self.wrong else raw
    sim, got = Flaky(tail), []
    Bootloader(sim, log=lambda *x: None).check(new, lambda *x: got.append(x))
    assert got == [(8, bytes(tail[0xD000:0xE000]), new[0xD000:0xE000])]
    for wrong in (3, 4, 501, 502, 4097, 4098):  # the first, a middle and the last pair, and their checks
        sim, got = Flaky(tail), []
        sim.wrong = wrong
        assert Bootloader(sim, log=lambda *x: None).check(new, lambda *x: got.append(x))[2] == [8]
        assert not got and set(sim.count) == {INIT, CRC, LEAVE} and sim.left
    sim = Simulator(new)
    try:
        Bootloader(sim, log=lambda *x: None).update(cases[1], confirm=lambda plan: False)
        raise AssertionError("cancel ignored")
    except IOError:
        pass
    assert ERASE not in sim.count and sim.left
    class Pad:
        """Answers each read after a stray input packet, and never the layout one. Like the firmware it
        drops a frame whose last received byte is not its sum. pads: the host fills reports to 64."""
        def __init__(self, pads):
            self.pads = pads

        def send(self, data):
            if self.pads:
                data = data.ljust(64, b"\0")
            ok = data[0] == 1 or data[-1] == sum(data[:-1]) & 0xFF
            self.queue = [b"\x55" + bytes(63)]
            if ok and data[0] != 0x1E:
                self.queue.append(((b"\xc9" + data[1:]) if data[0] == 1 else data).ljust(64, b"\0"))

        def receive(self, timeout):
            return self.queue.pop(0) if self.queue else time.sleep(timeout)
    for pads in (False, True):
        got = {name: value for name, value, _ in read_settings(Pad(pads))}
        assert got.pop("layout") == "no reply" and "no reply" not in got.values(), got
    print("selftest OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("probe").set_defaults(fn=cmd_probe)
    sub.add_parser("info").set_defaults(fn=cmd_info)
    sub.add_parser("rumble").set_defaults(fn=cmd_rumble)
    p = sub.add_parser("check")
    p.add_argument("firmware")
    p.add_argument("--switch", action="store_true", help="restart a running controller into the bootloader first")
    p.add_argument("--read-diff", action="store_true", help="read the blocks that differ (4 at most) into files")
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("flash")
    p.add_argument("firmware", help="official 8900 zip or ota.bin, or an ota.bin built on it")
    p.add_argument("--switch", action="store_true", help="restart a running controller into the bootloader first")
    p.add_argument("--force", action="store_true", help="rewrite every block, even those already equal")
    p.add_argument("--yes", action="store_true", help="do not ask before erasing")
    p.set_defaults(fn=cmd_flash)
    sub.add_parser("reboot").set_defaults(fn=cmd_reboot)
    p = sub.add_parser("dryrun")
    p.add_argument("firmware")
    p.set_defaults(fn=cmd_dryrun)
    sub.add_parser("selftest").set_defaults(fn=cmd_selftest)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
