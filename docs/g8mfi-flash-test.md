# GameSir G8+ MFi: first flash test (stock 8900)

Goal: check `tools/g8flash.py` on a real pad with the official firmware only, before any patched
image. Same bootloader protocol as the G9; what is not known yet is where the bootloader puts the
update zone in flash (G9: 0x1000), so the first steps only read.

Needs: Python 3, `pip install hidapi` (Windows/macOS) or root on Linux, the pad on USB in
**Xbox mode** (3537:1125, the one to play in; Android mode 3537:0112 only as a fallback), `G8-Plus-MFi-firmware-8900.zip` next to the script. Nothing else on
USB from GameSir.

Known from the tester (2026-12-18): the pad keeps its mode across a replug, shows the `0xff7a`
interface in both modes, and has no rumble in Android mode. The reason (stock 8900): the Android
gamepad report descriptor has inputs only, so Linux creates no force feedback. The motors answer to
GCM `04 <left> <time> <right> <time>` (0-255, 250 ms units) on the vendor interface: a small uinput
bridge could carry game rumble there, but in Xbox mode the
kernel's Xbox driver already does it (confirmed by the tester, 2026-12-20).

The tester's pad runs **9011** (2026-12-20). The first `info` got the version and "no reply" to every
setting: a bug of the tool, not of the pad. The firmware wants a frame's sum in the last byte it
received, and the tool filled reports to 64 bytes with zeros after the sum (the version command skips
that check). In the emulator 8900 and 9011 both stay silent to those reports and answer all the reads
when the frame is sent short, or with the sum repeated in byte 63: `info` now tries both.

`03 01` (restart into the bootloader) does not look at the mode in the firmware. If the settings
channel answers in Xbox mode, flashing should not need Android mode at all.

1. `python3 g8flash.py info` — firmware version and
   settings, only reads. All its frames were run on stock 8900 and 9011 in an emulator:
   each is answered, none hangs. It also tells whether the settings
   channel answers in Xbox mode, which the plugin needs. If it does not
   answer, repeat in Android mode. `rumble` runs the motors for half a second. `probe` lists the interfaces, sends nothing.
2. `python3 g8flash.py check FW.zip --switch`, with the official zip of the version `info` shows (8900
   or 9011) — restarts the pad into its
   bootloader (3537:2001), reads the zone and the block CRCs, erases and writes nothing, leaves.
   From Xbox mode first; if the bootloader does not show up, again from Android mode.
   - Expect `58 blocks, 58 equal`. That confirms the zone and the CRCs before anything is
     written.
   - On another version some blocks differ; that is fine, but send the output before step 3.
   - Run `info` again afterwards: the settings should be the same as before.
   - `unexpected update zone`: stop and send the output, nothing was touched.
   - 2026-12-25, a pad on 9011 in Xbox mode: the switch works, zone at flash `0x1000`, 57 of 58 blocks
     equal, block 57 (the last one) differs. The image ends at `0x740` in that block, the rest is `ff`.
     The full flash dump of a G9 has the image there, so it is not normal for the family. Do not flash
     before knowing what the pad keeps there: `check ... --read-diff` reads it (CRC command only).
   - 2026-12-30, `--read-diff` on the same pad: CRC `0xa89d` (image `0x3e9e`), "not readable". A mistake of
     the tool: the bootloader (loader zone decrypted and disassembled, the same in 8900 and 9011) works out
     each CRC over a whole 4 KiB flash block, the block size in the request only sets how many it returns.
     It takes any start address though, so the tool now moves that 4 KiB window on by 2 bytes at a time from
     block 56, which is known, and gets 2 bytes from each CRC; a second window checks each step. 4096 reads,
     still nothing erased or written. Simulated only, so far.
   - The flash tables of the stock image put no pad data in block 57 (flash `0x3a000`): `VM` (settings) is at
     `0x40000`, `BTIF` `0x79000`, `EXIF` `0x7a000`, `USERIF` `0x7b000`, `key_mac` `0x7f000`. All are past
     the image, so a flash does not reach them. What differs in block 57 is still to be read.

3. `python3 g8flash.py flash G8-Plus-MFi-firmware-8900.zip --switch --force` — rewrites all 58 blocks
   with the stock image (asks for YES). Checks the write path end to end; the pad should come back
   in the mode it was in. Note whether its settings (mappings, sensitivity) survived: on the G7 the
   bootloader wipes them, on this pad it is not known.

If the pad stays in the bootloader (3537:2001, no input), run step 3 again without `--switch`, or
`python3 g8flash.py reboot`. The bootloader is never written, so this is recoverable as long as it
enumerates.

Checked here without a pad: `selftest`, and `dryrun` on 8900 and 9011 (power
cut after any packet leaves the old firmware or the bootloader, never a broken app); a damaged
image is refused (app area CRC).
