#!/usr/bin/env python3
"""Check the LED patch: disassemble the added code, then emulate the 05 command and the steady-colour setter.
  g7ledemu.py IMAGE.bin RAM_INIT.bin"""
import sys, struct
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import *
from unicorn.arm_const import *

BASE = 0x0800B000
img = open(sys.argv[1], 'rb').read()
ram = open(sys.argv[2], 'rb').read()
cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

cave = 0x0801BA18
print('-- added code')
for i in cs.disasm(img[cave - BASE:], cave):
    print('  %08x  %-8s %s' % (i.address, i.mnemonic, i.op_str))
print('-- patched entry 0x08013d94:', [f'{i.mnemonic} {i.op_str}' for i in cs.disasm(img[0x08013D94 - BASE:0x08013D98 - BASE], 0x08013D94)])
e5 = struct.unpack_from('<H', img, 0x080113F2 + 10 - BASE)[0]
print('-- tbh entry for command 5 ->', hex(0x080113F2 + 2 * e5))

def machine():
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(0x08000000, 0x40000); mu.mem_write(BASE, img)
    mu.mem_map(0x20000000, 0x10000); mu.mem_write(0x20000000, ram)
    mu.mem_map(0x40000000, 0x30000); mu.mem_map(0xE0000000, 0x100000); mu.mem_map(0xF0000000, 0x1000)
    mu.mem_write(0x20000D28 + 0x29, bytes([2]))          # mode colour (normal mode)
    return mu

saves = []
def call(mu, addr, regs):
    mu.reg_write(UC_ARM_REG_SP, 0x2000F000); mu.reg_write(UC_ARM_REG_LR, 0xF0000001)
    for r, v in regs.items(): mu.reg_write(r, v)
    def hook(uc, a, size, _):
        if a == 0x08010F20:                               # flash save: record, skip
            saves.append(bytes(uc.mem_read(0x20004504 + 0x50, 2)))
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    h = mu.hook_add(UC_HOOK_CODE, hook, begin=0x08010F20, end=0x08010F20)
    mu.emu_start(addr | 1, 0xF0000000, count=2_000_000)
    mu.hook_del(h)

def gcm(mu, frame):
    rx, tx, ln = 0x2000E000, 0x2000E100, 0x2000E200
    mu.mem_write(rx, bytes(frame) + bytes(64 - len(frame))); mu.mem_write(tx, bytes(64)); mu.mem_write(ln, b'\0')
    call(mu, 0x080113BC, {UC_ARM_REG_R0: rx, UC_ARM_REG_R1: 64, UC_ARM_REG_R2: tx, UC_ARM_REG_R3: ln})
    n = mu.mem_read(ln, 1)[0]
    return bytes(mu.mem_read(tx, n))

def frame(*b): return list(b) + [sum(b) & 0xff]
def slots(mu):
    s = mu.mem_read(0x20004CFC, 24); return 'M(slot0)=%d Legion(slot1)=%d' % (s[0], s[12])
def cfg(mu): return mu.mem_read(0x20004504 + 0x50, 2).hex(' ')

mu = machine()
print('-- read Legion, fresh config      ->', gcm(mu, frame(5, 1, 6, 0, 0)).hex(' '), '| cfg', cfg(mu))
print('-- write Legion = 4 (bit 2)       ->', gcm(mu, frame(5, 1, 6, 1, 4)).hex(' '), '| cfg', cfg(mu), '|', slots(mu))
print('-- write M = 1                    ->', gcm(mu, frame(5, 2, 6, 1, 1)).hex(' '), '| cfg', cfg(mu), '|', slots(mu))
print('-- read M                         ->', gcm(mu, frame(5, 2, 6, 0, 0)).hex(' '))
print('-- write M = 0 (off)              ->', gcm(mu, frame(5, 2, 6, 1, 0)).hex(' '), '| cfg', cfg(mu), '|', slots(mu))
print('-- write Legion = 0xFF (follow)   ->', gcm(mu, frame(5, 1, 6, 1, 0xff)).hex(' '), '| cfg', cfg(mu), '|', slots(mu))
print('-- bad led 3                      ->', gcm(mu, frame(5, 3, 6, 1, 1)).hex(' ') or '(no reply)', '| cfg', cfg(mu))
print('-- flash saves', [s.hex(' ') for s in saves])

def setter(mu, slot, colour):
    call(mu, 0x08013D94, {UC_ARM_REG_R0: slot, UC_ARM_REG_R1: colour})
mu = machine()
mu.mem_write(0x20004504 + 0x50, bytes([0xA5, 0xA3]))     # Legion 5, M 3
setter(mu, 1, 2); setter(mu, 0, 2); print('-- custom set, mode colour 2 asked ->', slots(mu))
setter(mu, 0, 1); print('-- M asked colour 1 (quick trigger) ->', slots(mu))
mu.mem_write(0x20004504 + 0x50, bytes([0x00, 0xFF]))
setter(mu, 1, 2); setter(mu, 0, 2); print('-- stored 00/FF (follow), mode 2   ->', slots(mu))
s = mu.mem_read(0x20004CFC, 24); print('-- slot bytes after setter', s.hex(' '))
