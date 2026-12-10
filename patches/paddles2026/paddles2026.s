/* Legion G9 2026 (USB 3537:1136): back paddles and M as independent HID buttons, no firmware      */
/* shortcuts, Legion follows the finger. Over the official 0.10 firmware. Port of patches/paddles  */
/* (2025, 0.48); same behaviour. Addresses are in the decrypted image (file = address - 0x1dfc000). */
/* The 2026 global struct sits at 0x5f20 (2025: 0x5ea0) and the RAW button word the HID report     */
/* reads at 0x64b0 (2025: 0x6430). Paddles are RAW bits 23-26, M is bit 30.                        */
/* Most sites below were found by mizasquare for the G9 2026 (legion-g9_2026-firmware, patches     */
/* paddles2026 and homem2026) and checked on a real pad there; .mkeys is ours, as in the 2025 patch. */
	.set BTN_RET,   0x1e1d1ee
	.set HAT_RET,   0x1e1d2ae
	.set RAW,       0x64b0
	.set MREC_NO,   0x1e1a1f0
	.set LGATE_END, 0x1e1dff8
	.set LVOL_END,  0x1e19c0a

	.section .pb,"ax"
/* @0x1e1d1ea (report builder), replaces: h[sp+6] = r0 (r0 = mapped 32-bit button word) */
	goto pd

	.section .ph,"ax"
/* @0x1e1d2aa, replaces: b[sp+5] = r0 (hat, the only store of byte 5 of report ID 1) */
	goto hk

	.section .desc,"a"
/* @0x1e324d5, report ID 1 after the hat. Was: 4 constant padding bits, then buttons 1-16. */
/* Now buttons 17-20 in those 4 bits, then buttons 1-16. Same 22 bytes, same as 2025.     */
	.byte 0x05, 0x09, 0x19, 0x11, 0x29, 0x14, 0x25, 0x01, 0x75, 0x01, 0x95, 0x04, 0x81, 0x02
	.byte 0x19, 0x01, 0x29, 0x10, 0x95, 0x10, 0x81, 0x02

	.section .mrec,"ax"
/* @0x1e1a1ea, replaces the 6-byte "if M is pressed, goto 0x1e1a3f2" (M + paddle remap recording). */
/* Falls through now; the 2 leftover bytes are never run. .mkeys already hides M from this test,   */
/* this makes the block below dead whatever M does.                                                 */
	goto MREC_NO

	.section .pcave,"ax"
/* @0x1e1a3f2: the M + paddle remap-record block (88 bytes). Its only entry is the branch .mrec  */
/* removes (no other branch, jump table entry or pointer targets it), so it is free space.      */
/* Button word: left top paddle (23) -> bit 5 (BTN_Z), right top (24) -> bit 2 (BTN_C). */
pd:	r1 = RAW
	r1 = [r1+0]
	r2 = uextra(r1, p:23, l:1)
	r0 <= insert(r2, p:5, l:1)
	r2 = uextra(r1, p:24, l:1)
	r0 <= insert(r2, p:2, l:1)
	h[sp+6] = r0
	goto BTN_RET

/* Hat byte, high nibble (buttons 17-20 after .desc): left bottom paddle (25) -> 17, right bottom */
/* (26) -> 18, M (30) -> 19. r0 = hat, r1 and r2 are free here.                                    */
hk:	r1 = RAW
	r1 = [r1+0]
	r2 = uextra(r1, p:25, l:1)
	r0 <= insert(r2, p:4, l:1)
	r2 = uextra(r1, p:26, l:1)
	r0 <= insert(r2, p:5, l:1)
	r2 = uextra(r1, p:30, l:1)
	r0 <= insert(r2, p:6, l:1)
	b[sp+5] = r0
	goto HAT_RET

	.section .mkeys,"ax"
/* @0x1e1987a (input task), replaces: r0 = [r15+220]; if (r0 != r6) { [r15+220] = r6 } (12 bytes). */
/* r6 is the button word, just copied to RAW (which the report reads). [0x5f20+220] is the word    */
/* every firmware button feature works from: the pressed/held/long/double words derived from it,  */
/* every M shortcut (sticks, d-pad, turbo, vibration, quick trigger, layout, M + paddle), the M   */
/* gate and the blue Legion light. Store it without M: the firmware never sees M, the host still  */
/* gets it as button 19. Storing the same value again when nothing changed is harmless.            */
	r0 = r6 & 0xBFFFFFFF
	[r15+220] = r0
/* the stock store of r6 that followed (4 bytes) must not run */
	nop
	nop

	.section .mgate,"ax"
/* @0x1e1d368: the M gate (stops every gamepad report while M is held and for ~200 ticks after). */
/* Dead with .mkeys; removed as well, as in 2025 (mizasquare's homem2026 .m9).                    */
	nop
	nop

	.section .lgate,"ax"
/* @0x1e1dfd4, replaces the 6-byte "if (button word != Legion alone) goto": the 150 ms hold-back of */
/* a lone Legion press. Always skip it (homem2026 .h2); the 2 leftover bytes are never run.         */
	goto LGATE_END

	.section .lchord,"ax"
/* @0x1e1e036, replaces "if (r5 != 0) goto 2": Legion is no longer cleared from the report when */
/* another button is held (homem2026 .h3).                                                      */
	.byte 0x04, 0x81

	.section .lvol,"ax"
/* @0x1e19b38, replaces "if (mode != 7) goto": skips the Legion + d-pad Up/Down volume keys and */
/* the gamepad report freeze they cause (homem2026 .vol).                                       */
	goto LVOL_END
