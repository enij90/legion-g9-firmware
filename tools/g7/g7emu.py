#!/usr/bin/env python3
"""Emulate pieces of the G7 main image: firmware decompressor and the report builder FUN_08018B44.
  g7emu.py IMAGE.bin"""
import sys, struct
from unicorn import *
from unicorn.arm_const import *

BASE = 0x0800B000
img = open(sys.argv[1], 'rb').read()

def machine():
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(0x08000000, 0x40000)
    mu.mem_write(BASE, img)
    mu.mem_map(0x20000000, 0x10000)
    mu.mem_map(0x40000000, 0x30000)
    mu.mem_map(0xE0000000, 0x100000)
    mu.mem_map(0xF0000000, 0x1000)       # return sentinel
    return mu

def call(mu, addr, regs, stops=None, limit=3_000_000):
    stops = stops or {}
    mu.reg_write(UC_ARM_REG_SP, 0x2000F000)
    mu.reg_write(UC_ARM_REG_LR, 0xF0000001)
    for r, v in regs.items(): mu.reg_write(r, v)
    def hook(uc, a, size, _):
        if a in stops:
            stops[a](uc)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    h = mu.hook_add(UC_HOOK_CODE, hook, begin=min(stops) if stops else 1, end=max(stops) if stops else 0)
    mu.emu_start(addr | 1, 0xF0000000, count=limit)
    mu.hook_del(h)

# 1. firmware decompressor (0x0800B1AC: r0 src, r1 dst, r2 size)
mu = machine()
src, dst, size, fn = struct.unpack_from('<4I', img, 0x0801B568 - BASE)
call(mu, 0x0800B1AC, {UC_ARM_REG_R0: src, UC_ARM_REG_R1: dst, UC_ARM_REG_R2: size})
ram = bytes(mu.mem_read(dst, size))
open('/tmp/g7_ram_emu.bin', 'wb').write(ram)
print('decompressor: %d bytes, desc 0x8a4: %s' % (len(ram), ram[0x8a4:0x8a4 + 0x6e].hex()))

# 2. report builder
def run(mode, sub, raw, prev=None):
    mu = machine()
    mu.mem_write(0x20000000, ram)
    st = 0x20000D28
    mu.mem_write(st + 2, bytes([mode])); mu.mem_write(st + 3, bytes([mode]))
    mu.mem_write(st + 0x39, bytes([sub]))
    mu.mem_write(0x20000D64, raw)
    mu.mem_write(0x20000D84, prev or raw_idle)
    sent = []
    def send(uc):
        b = uc.reg_read(UC_ARM_REG_R0); n = uc.reg_read(UC_ARM_REG_R1)
        sent.append(bytes(uc.mem_read(b, n)))
    call(mu, 0x08018B44, {}, {0x08019A0C: send, 0x0801992C: send})
    return sent

def raw_state(b0=0, b1=0, b8=0, b9=0):
    r = bytearray(16)
    r[0] = b0; r[1] = b1; r[8] = b8; r[9] = b9
    for o in (4, 6, 0xc, 0xe): struct.pack_into('<H', r, o, 0x80)
    return bytes(r)
raw_idle = raw_state()

cases = [('idle', raw_state()), ('A', raw_state(b8=1)), ('Home', raw_state(b8=0x80)),
         ('L4', raw_state(b1=2)), ('R4', raw_state(b9=2)), ('M', raw_state(b1=4)),
         ('Screenshot', raw_state(b1=1)), ('L4+R4+M+Shot', raw_state(b1=7, b9=2))]
for sub in (1, 3):
    print('-- normal mode, sub-mode', sub)
    for name, raw in cases:
        prev = raw_state(b8=0x10) if name == 'idle' else None   # force a change for idle
        out = run(0, sub, raw, prev)
        print('  %-14s %s' % (name, ' | '.join(o.hex(' ') for o in out) or '(nothing sent)'))
