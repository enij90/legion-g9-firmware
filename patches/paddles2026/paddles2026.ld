SECTIONS {
  .pb     0x1e1d1ea : { *(.pb) }
  .ph     0x1e1d2aa : { *(.ph) }
  .desc   0x1e324d5 : { *(.desc) }
  .mrec   0x1e1a1ea : { *(.mrec) }
  .pcave  0x1e1a3f2 : { *(.pcave) }
  .mkeys  0x1e1987a : { *(.mkeys) }
  .mgate  0x1e1d368 : { *(.mgate) }
  .lgate  0x1e1dfd4 : { *(.lgate) }
  .lchord 0x1e1e036 : { *(.lchord) }
  .lvol   0x1e19b38 : { *(.lvol) }
}
