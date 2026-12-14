#!/usr/bin/env python3
"""Unpack the initialised RAM (Keil __decompress format) of a G7 main image.
  keil.py IMAGE.bin RAM.bin"""
import sys,struct
B=0x0800B000
d=open(sys.argv[1],'rb').read()
def decomp(src,size):
    o=bytearray(); i=src
    t=d[i]; i+=1
    while True:
        lit=t&3
        if lit==0: lit=d[i]; i+=1
        ml=t>>4
        if ml==0: ml=d[i]; i+=1
        for _ in range(lit-1): o.append(d[i]); i+=1
        if ml:
            off=d[i]; i+=1
            if t&0xc==0xc: off+=d[i]<<8; i+=1
            else: off+=(t&0xc)<<6
            p=len(o)-off
            for _ in range(ml+2): o.append(o[p]); p+=1
        if len(o)>=size: return bytes(o[:size]),i
        t=d[i]; i+=1
src,dst,size,fn=struct.unpack('<4I',d[0x10568:0x10578])
ram,end=decomp(src-B,size)
print(hex(src),hex(dst),hex(size),'consumed to',hex(end),'of',hex(len(d)),'out',len(ram))
open(sys.argv[2],'wb').write(ram)
