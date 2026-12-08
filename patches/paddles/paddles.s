/* Legion G9 independent back paddles (HID mode, report ID 1), over the official 0.48 firmware. */
/* The paddles reach the RAW button word at 0x6430 (bits 23-26) but the mapper drops them when they are */
/* not mapped. When the HID report is built (FUN_01e1d064, mode 7), copy three of them into the button */
/* bits nothing else uses (2, 5 = HID buttons 3, 6): left top 23 -> 5 (BTN_Z), right top 24 -> 2 (BTN_C). */
/* The report descriptor turns the 4 padding bits after the hat into HID buttons 17-20 */
/* (BTN_TRIGGER_HAPPY1-4 on Linux), without changing its length; the hat byte gets */
/*   left bottom 25 -> 4 (button 17), right bottom 26 -> 5 (button 18), M 30 -> 6 (button 19). */
/* M + paddle no longer starts the firmware's own remap recording. */
/* See docs/paddles.md. */
	.set BTN_RET,   0x1e1d15e
	.set HAT_RET,   0x1e1d21e
	.set RIGHT_END, 0x1e23afc
	.set RAW,       0x6430
	.set MREC_NO,   0x1e1a210
	.set BRMAP,     0x1e18d44
	.set SETBR,     0x1e1a9b4
	.set RIGHT_COLOR, 0x541c
	.set KEYS_CHANGED, 0x1e19722
	.set KEYS_SAME,    0x1e198c2
	.set BLUE_END,     0x1e23b42
	.set LGATE_END,    0x1e1df2c
	.set LCHORD_STORE, 0x1e1df6e
	.set LVOL_END,     0x1e19c2a

	.section .pb,"ax"
/* @0x1e1d15a, replaces: h[sp+6] = r0 (r0 = mapped 32-bit button word, used again for the hat after) */
	goto pd

	.section .ph,"ax"
/* @0x1e1d21a, replaces: b[sp+5] = r0 (hat, the only store of byte 5 of the report) */
	goto hk

	.section .desc,"a"
/* @0x1e32458, report descriptor of report ID 1, after the hat. Was: 4-bit constant padding, then */
/* buttons 1-16 (75 04 95 01 81 01 05 09 19 01 29 10 15 00 25 01 75 01 95 10 81 02). Now buttons */
/* 17-20 in those 4 bits, then buttons 1-16; logical minimum 0 is still set by the hat. Same 22 bytes. */
	.byte 0x05, 0x09, 0x19, 0x11, 0x29, 0x14, 0x25, 0x01, 0x75, 0x01, 0x95, 0x04, 0x81, 0x02
	.byte 0x19, 0x01, 0x29, 0x10, 0x95, 0x10, 0x81, 0x02

	.section .rnop,"ax"
/* @0x1e23960: right static dirty block -> no-op (the steady path repaints the strip in the same tick) */
	goto RIGHT_END

	.section .mrec,"ax"
/* @0x1e1a20a, replaces the 6-byte "if M (bit 30) is pressed, goto 0x1e1a412", where M + a paddle */
/* starts the remap recording (m_def_record). Now always falls through, so M is only a button. */
	goto MREC_NO

	.section .mgate,"ax"
/* @0x1e1d2fe (report glue FUN_01e1d292), replaces the 4-byte "if M (bit 6 of b[0x5ea0+0xe3], the */
/* top byte of the debounced word 0x5f80) goto 0x1e1d31c", which sets b[0x5ea0+0x27c] = 1 and a  */
/* timestamp. The flag stays set until 201 ticks after M is released, and while it is set         */
/* 0x1e1e044 skips the report builder (unless bit 15 is set): the gamepad report froze while M was */
/* held, so M reached the host stretched and short presses could be lost. Now the flag is never   */
/* set (0x1e1e044 is its only reader). Same fix as homem2026 .m9 in mizasquare's G9 2026 fork.     */
	nop
	nop

	.section .pcave,"ax"
/* @0x1e23964: rest of the right static block (it ends at 0x1e23990, where right breathing starts) */
/* hat byte: r0 = hat (0-7, 15 = centred); r1 and r2 are free here */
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
	.section .rbr,"ax"
/* @0x1e23990: right breathing block (case 1 of the right mode table). The stock block is rewritten as a */
/* loop so that pd fits after it; earlier builds put the end of the cave in its first 24 bytes, and */
/* breathing then ran into it and the pad rebooted. Same calls as stock, channels 0-4. */
rb:	r5 = RIGHT_COLOR
	r0 = b[r5+7](u)
	r1 = 0
	r2 = 255
	r3 = 1
	r4 = 255
	r0 = r0 ^ 0xFF
	[sp] = r4
	call BRMAP
	r0 = r0 * 0x12
	r4 = r0.l (u)
	r6 = 0
rbl:	r2 = [r5+0]
	r0 = r6
	r1 = r4
	call SETBR
	r6 += 1
	if (r6 != 5) goto rbl
	goto RIGHT_END

pd:	r1 = RAW
	r1 = [r1+0]
	r2 = uextra(r1, p:23, l:1)
	r0 <= insert(r2, p:5, l:1)
	r2 = uextra(r1, p:24, l:1)
	r0 <= insert(r2, p:2, l:1)
	h[sp+6] = r0
	goto BTN_RET

	.section .mkeys,"ax"
/* @0x1e19716 (input task), replaces "r0 = [r15+220]": the button word r4 was just copied to RAW (0x6430, */
/* which the report reads) and is about to be stored at 0x5ea0+220, the word every firmware button */
/* feature works from (pressed 0x5f80, held, long press, the M shortcuts, the M gate, the blue Legion */
/* light, M + paddle remap). Store it without M (bit 30): M still reaches the system through RAW, and the */
/* firmware no longer sees it, so no M shortcut runs. */
	goto mk

	.section .blue,"ax"
/* @0x1e23b26: "if only M is held, paint the Legion button with the shortcut colour (blue)". Dead now */
/* that the firmware never sees M: skip it, and use its bytes for mk. */
	goto BLUE_END
mk:	r0 = r4 & 0xBFFFFFFF
	r1 = [r15+220]
	if (r0 == r1) goto mks
	[r15+220] = r0
	goto KEYS_CHANGED
mks:	goto KEYS_SAME

	.section .lgate,"ax"
/* @0x1e1df08 (report glue), replaces the 6-byte "if the button word is not Legion alone, goto 0x1e1df2c". */
/* Legion pressed alone was dropped from the report until it had been held 150 ms (time kept at */
/* [r14+580]), so that Legion + another button could be a firmware combo: short presses never reached */
/* the system and long ones arrived late and shortened. Now always take the "not Legion alone" path, */
/* which only refreshes that time, so Legion follows the finger like the other buttons. */
	goto LGATE_END
	nop

	.section .lchord,"ax"
/* @0x1e1df5c (report glue), replaces "if ([r14+380] == 2) goto 0x1e1df6a". The code after it drops */
/* Legion from the button word while another button is held with it (so that Legion + d-pad could be */
/* the firmware's own volume and brightness keys, sent on the Consumer Control interface). Go straight */
/* to the store of the word: Legion stays in the report as long as it is held, with or without other */
/* buttons. In mode 2 ([r14+380] == 2) the word was already taken without Legion, as in stock. */
	goto LCHORD_STORE

	.section .lvol,"ax"
/* @0x1e19b58 (input task), replaces "if (mode != 7) goto 0x1e19c2a": in HID mode, Legion + d-pad down / up */
/* sent volume down / up on the Consumer Control interface and set b[0x5ea0+576], which also froze the */
/* gamepad report while it stayed set (the d-pad could go missing). Skip that block in every mode, as the */
/* other modes already did: Legion + d-pad now only reaches the system as Legion and the d-pad. */
	goto LVOL_END
