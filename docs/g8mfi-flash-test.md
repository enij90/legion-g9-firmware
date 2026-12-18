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
kernel's Xbox driver should already do it (asked to the tester, not confirmed yet).

`03 01` (restart into the bootloader) does not look at the mode in the firmware. If the settings
channel answers in Xbox mode, flashing should not need Android mode at all.

1. `python3 g8flash.py info` — firmware version and
   settings, only reads. All its frames were run on stock 8900 in an emulator:
   each returns, none hangs. It also tells whether the settings
   channel answers in Xbox mode, which the plugin needs. If it does not
   answer, repeat in Android mode. `rumble` runs the motors for half a second. `probe` lists the interfaces, sends nothing.
2. `python3 g8flash.py check G8-Plus-MFi-firmware-8900.zip --switch` — restarts the pad into its
   bootloader (3537:2001), reads the zone and the block CRCs, erases and writes nothing, leaves.
   From Xbox mode first; if the bootloader does not show up, again from Android mode.
   - On 8900: expect `58 blocks, 58 equal`. That confirms the zone and the CRCs before anything is
     written.
   - On another version some blocks differ; that is fine, but send the output before step 3.
   - Run `info` again afterwards: the settings should be the same as before.
   - `unexpected update zone`: stop and send the output, nothing was touched.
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
