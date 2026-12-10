/* Legion G9 2026 (USB 3537:1136) per-LED lighting, over the official 0.10 firmware. Port of        */
/* patches/perled (2025, 0.48): the 2026 lighting code has the same structure (same 12 channels,   */
/* same channel state layout, same mode switches), moved around and with the strip and global      */
/* structs at other addresses. Addresses are in the decrypted image (file = address - 0x1dfc000).   */
/* Store = spare bytes +5..+7 (R,G,B) and +9 (brightness) of each channel state (0x7060 + ch*0x1c;  */
/* 2025: 0x7128). Handler (strip 0 colour branch): packet speed b[r15+9] (2025: r13) in 0xE0..0xEB  */
/* -> stash[speed-0xE0] = colour, brightness (ch 3 also to ch 5 and 6, the Legion button); then skip */
/* the stock whole-strip repaint and go to the reply. Render (steady), static mode + stored speed in */
/* range: per ch 0-11 anim mode [0x7060+ch*0x1c]=0, SETCH(ch, stash). Render (dirty): skip the      */
/* whole-strip repaint blocks in per-LED mode. See docs/perled.md.                                   */
	.set HOOK_RET,    0x1e21ca4
	.set SKIP_END,    0x1e21ce8
	.set GLOBAL,      0x5f20
	.set RIGHT_A_DISP,0x1e2353a
	.set STEADY_DISP, 0x1e23750
	.set STEADY_R0,   0x1e23756
	.set STEADY_END,  0x1e2386e
	.set SETCH,       0x1e1a91a
	.set CHBASE,      0x7060
	.set BRMAP,       0x1e18ebe
	.set SETBR,       0x1e1a988
	.set STRIPS,      0x4ed4
	.set LEFT_COLOR,  0x5493
/* dirty path: stock left block A entry and where it ends */
	.set STOCK_A,     0x1e2333e
	.set AFTER_A,     0x1e23700

	.section .p1,"ax"
/* @0x1e23338, replaces: if (r0 == 0) goto AFTER_A (6 B); r0 = dirty flag */
	goto c1
	nop

	.section .cave2,"ax"
/* @0x1e000f8 (free 0xFF padding before entry, as in 2025): skip dirty A blocks in per-LED mode */
/* (left mode b[STRIPS+1475] == 0, i.e. static, and left speed b[STRIPS+1478] >= 0xE0) */
c1:	if (r0 == 0) goto la
	r0 = STRIPS
	r1 = 1475
	r1 = b[r0+r1](u)
	if (r1 != 0) goto ls
	r1 = 1478
	r0 = b[r0+r1](u)
	if (r0 < 224) goto ls
la:	goto AFTER_A
ls:	goto STOCK_A

	.section .h1,"ax"
/* @0x1e21ca0, replaces: r4 = r11 + 1468 (right after the HSB->RGB call; r0 = colour) */
	goto hk

	.section .p2,"ax"
/* @0x1e23748 (steady path), replaces: r0 = 1484; r0 = b[r4+r0] (right strip mode, r4 = STRIPS) */
	goto c2
	nop
	nop

	.section .cave,"ax"
/* @0x1e233fc: the dirty path's left static block (left mode switch, mode 0), redundant with the  */
/* steady path, which paints a static strip on every tick anyway. Skip it, and use its bytes.     */
	goto RIGHT_A_DISP
hk:	r4 = r11 + 1468
	r1 = b[r15+9](u)
	if (r1 < 224) goto HOOK_RET
	if (r1 > 235) goto HOOK_RET
/* r1 = 0xE0 + ch, so r1 * 0x1C + (CHBASE - 0xE0 * 0x1C) = CHBASE + ch * 0x1C */
	r2 = r1 * 0x1C
	r3 = CHBASE - 0xE0 * 0x1C
	r2 = r2 + r3
	r3 = r0 >> 16
	b[r2+5] = r3
	r3 = r0 >> 8
	b[r2+6] = r3
	b[r2+7] = r0
	r3 = b[r15+7](u)
	r3 = r3 * 0x5
	r3 = r3 >> 1
/* B = 1 (B = 0 is not accepted, so this is the lowest) turns the LED off instead of a faint white */
	if (r3 >= 3) goto hb
	r3 = 0
hb:	b[r2+9] = r3
/* the reply code after SKIP_END works from r13 = GLOBAL, which the skipped stock code sets */
	r13 = GLOBAL
/* ch 3 (4th from the bottom of the right grip, next to the Legion button) also goes to the button, */
/* ch 5 (+2 * 0x1C) and ch 6 (+3 * 0x1C) */
	if (r1 != 227) goto SKIP_END
	b[r2+65] = r3
	b[r2+93] = r3
	r3 = r0 >> 16
	b[r2+61] = r3
	b[r2+89] = r3
	r3 = r0 >> 8
	b[r2+62] = r3
	b[r2+90] = r3
	b[r2+63] = r0
	b[r2+91] = r0
/* per-LED: skip the stock repaint calls; go to the branch end (reply) */
	goto SKIP_END

	.section .lbr,"ax"
/* @0x1e2348a: left breathing block (target of the left mode switch, mode 1). The stock block (176 */
/* bytes, five unrolled calls) is rewritten as a loop so that the render code below (c2) fits after */
/* it. Same calls as stock: r5 = speed scaled by BRMAP, then SETBR(ch, r5, colour) for ch 7-11.    */
lb:	r4 = LEFT_COLOR
	r0 = b[r4+7](u)
	r1 = 0
	r2 = 255
	r3 = 1
	r5 = 255
	r0 = r0 ^ 0xFF
	[sp] = r5
	call BRMAP
	r0 = r0 * 0x12
	r5 = r0.l (u)
	r6 = 7
lbl:	r1 = b[r4+3](u)
	r3 = b[r4+2](u)
	r3 <= insert(r1, p:8, l:8)
	r1 = b[r4+1](u)
	r2 = b[r4+0](u)
	r2 <= insert(r1, p:8, l:8)
	r2 <= insert(r3, p:16, l:16)
	r0 = r6
	r1 = r5
	call SETBR
	r6 += 1
	if (r6 != 12) goto lbl
	goto RIGHT_A_DISP
/* steady path: r4 = STRIPS. Not per-LED -> back to the stock right strip dispatch with r0 = mode. */
c2:	r0 = 1484
	r0 = b[r4+r0](u)
	if (r0 != 0) goto STEADY_DISP
	r0 = 1478
	r0 = b[r4+r0](u)
	if (r0 < 224) goto STEADY_R0
	r5 = 0
	r4 = CHBASE
lp:	r2 = 0
	[r4+0] = r2
	r1 = b[r4+9](u)
	b[r4+8] = r1
	r1 = b[r4+7](u)
	r2 = b[r4+6](u)
	r3 = b[r4+5](u)
	r1 <= insert(r2, p:8, l:8)
	r1 <= insert(r3, p:16, l:8)
	r0 = r5
	call SETCH
	r4 += 0x1C
	r5 += 1
	if (r5 != 12) goto lp
	goto STEADY_END
