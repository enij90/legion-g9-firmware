SECTIONS {
  .pb    0x1e1d15a : { *(.pb) }
  .ph    0x1e1d21a : { *(.ph) }
  .desc  0x1e32458 : { *(.desc) }
  .rnop  0x1e23960 : { *(.rnop) }
  .pcave 0x1e23964 : { *(.pcave) }
  .rbr   0x1e23990 : { *(.rbr) }
  .mrec  0x1e1a20a : { *(.mrec) }
  .mgate 0x1e1d2fe : { *(.mgate) }
  .mkeys 0x1e19716 : { *(.mkeys) }
  .blue  0x1e23b26 : { *(.blue) }
  .lgate 0x1e1df08 : { *(.lgate) }
  .lchord 0x1e1df5c : { *(.lchord) }
  .lvol  0x1e19b58 : { *(.lvol) }
}
