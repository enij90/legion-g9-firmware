# Buttons: back paddles, M and Legion

## What it does

With the stock firmware, the four back paddles can only copy another button (you map them in the
Legion app, or with M + paddle + button), and the M button is not reported at all. The patch makes the
four paddles and M buttons of their own:

| button | report bit | HID button | Linux key code | Steam Deck (InputPlumber) |
|---|---|---|---|---|
| left top paddle | byte 6, bit 5 | 6 | `BTN_Z` | L4 |
| right top paddle | byte 6, bit 2 | 3 | `BTN_C` | R4 |
| left bottom paddle | byte 5, bit 4 | 17 | `BTN_TRIGGER_HAPPY1` | L5 |
| right bottom paddle | byte 5, bit 5 | 18 | `BTN_TRIGGER_HAPPY2` | R5 |
| M | byte 5, bit 6 | 19 | `BTN_TRIGGER_HAPPY3` | Quick Access menu (…) |

The Legion button stays `BTN_MODE` (HID button 13), the Steam button in Armada.

Leave the paddles **unmapped** in the Legion app: a mapped paddle also sends the button it is mapped
to. Paddle mappings can only be changed from the Legion app.

The patch also takes away the controller's own shortcuts and the delays around M and Legion:

- **The firmware no longer sees M.** M reaches the system through the report, but the button word the
  firmware's own features work from is stored without it. So none of the M combinations does
  anything (right stick as a mouse, left stick for the light effect and brightness, Start/Select for
  the vibration, face buttons and triggers for turbo, M + paddle for the remap recording), the Legion
  button no longer turns blue while M is held, and the gate that froze the gamepad report while M was
  down never closes. Before, only about 7–8 M presses out of 10 arrived and each was held for about
  0.6–0.7 s in the report, however short it was.
- **Legion follows the finger.** The stock firmware dropped Legion from the report for its first
  150 ms when it was pressed alone, and while another button was held with it, so that Legion + a
  button could be a firmware combo. Short presses never arrived and long ones arrived late. Both are
  gone: measured on the raw report, quick taps last 0.12–0.17 s and Legion stays down through A, B, X,
  Y and the d-pad.
- **Legion + d-pad no longer changes the volume.** It sent volume keys on the Consumer Control
  interface and froze the gamepad report while it was active, so the d-pad could go missing.
- **Breathing works.** See the last point of [How it works](#how-it-works).

The settings those shortcuts used to change (vibration, lights) are set from the Legion app.

This is for the controller's HID mode (report ID 1, 10 bytes), the one it uses with Linux and PCs.

## Report descriptor

Only two bits of the 16 HID buttons were free (buttons 3 and 6). The 4 bits after the hat were
constant padding; the patch rewrites that part of the report descriptor so they become HID buttons
17–20, with the same descriptor length (22 bytes replaced by 22 bytes) and the same report size:

```
was: 75 04 95 01 81 01                     4-bit padding
     05 09 19 01 29 10 15 00 25 01 75 01 95 10 81 02    buttons 1-16
now: 05 09 19 11 29 14 25 01 75 01 95 04 81 02          buttons 17-20
     19 01 29 10 95 10 81 02                            buttons 1-16
```

The logical minimum 0 is still set by the hat item before. On Linux, buttons above 16 of a gamepad
become `BTN_TRIGGER_HAPPY1` and up, so no udev rule is needed. Firmware updates go through the vendor
interface (the second HID interface), which the patch does not touch.

## Linux side

The InputPlumber capability map of the G9 in my Armada port maps all five: `BTN_Z` and `BTN_C` to
`LeftPaddle1` and `RightPaddle1`, and the three new buttons with these entries:

```yaml
  - name: Left Paddle 2
    source_events:
      - evdev:
          event_type: KEY
          event_code: BTN_TRIGGER_HAPPY1
          value_type: button
    target_event:
      gamepad:
        button: LeftPaddle2
  - name: Right Paddle 2
    source_events:
      - evdev:
          event_type: KEY
          event_code: BTN_TRIGGER_HAPPY2
          value_type: button
    target_event:
      gamepad:
        button: RightPaddle2
  - name: M button
    source_events:
      - evdev:
          event_type: KEY
          event_code: BTN_TRIGGER_HAPPY3
          value_type: button
    target_event:
      gamepad:
        button: QuickAccess
```

If you added them by hand in `/etc/inputplumber/capability_maps.d/zz-lenovo_legion_g9.yaml` before
the Armada update, remove that file.

### Other distributions with InputPlumber

The firmware side is the same on any system; what turns the new buttons into L4, R4, L5, R5 and the
Quick Access button is the G9 profile for InputPlumber, which ships with my Armada port. On another
distribution that uses InputPlumber, take the two files from Armada and adapt the device profile:

- copy [`05-lenovo-legion-g9.yaml`](https://github.com/enij90/armada-tb321fu/blob/main/system_files/usr/share/inputplumber/devices/05-lenovo-legion-g9.yaml)
  to `/etc/inputplumber/devices.d/` and
  [`lenovo_legion_g9.yaml`](https://github.com/enij90/armada-tb321fu/blob/main/system_files/usr/share/inputplumber/capability_maps/lenovo_legion_g9.yaml)
  to `/etc/inputplumber/capability_maps.d/`;
- in the device profile, change the devicetree `model` under `matches` to yours
  (`cat /sys/firmware/devicetree/base/model`), remove the `TB321FU IMU` source (Armada's IMU bridge),
  and fix or remove the two `aw86937-haptics` sources if your kernel names the vibration motors
  differently.

I have not tested this outside Armada.

## How it works

Addresses are in the decrypted image (`file offset = address - 0x1dfc000`).

- The button scan writes a 32-bit raw button word at RAM `0x6430`; the paddles are bits 23 (left
  top), 24 (right top), 25 (left bottom) and 26 (right bottom), M is bit 30.
- `FUN_01e1d292` copies it, runs the button mapper `FUN_01e1bb9a` and then the report builder
  `FUN_01e1d064`. The mapper drops unmapped paddles and M, and the HID report (mode 7, `0x1e1d148`)
  takes only the low 16 bits of the mapped word (`0x1e1d158 r0 = [r4+0]`, `0x1e1d15a h[sp+6] = r0`)
  and the hat, stored in byte 5 at `0x1e1d21a` (`b[sp+5] = r0`, the only store of that byte).
- The patch replaces both stores with jumps to new code that reads the raw word again: bits 23 and 24
  go into bits 5 and 2 of the button word, bits 25, 26 and 30 into bits 4, 5 and 6 of the hat byte.
  Then it does the original store and jumps back. The hat value (low 4 bits) is untouched.
- The new code lives in the right strip's static repaint block of the lighting task (`0x1e23960`),
  which is redundant with the steady repaint that runs in the same tick; its first instruction now
  skips to the end of the block. The per-LED patch uses the left one the same way, so both patches can
  be built together. The block is only 48 bytes, so the right strip's breathing block right after it
  (`0x1e23990`, case 1 of the mode table at `0x1e23956`) is rewritten as a loop (88 bytes down to 52,
  same calls: speed scaled by `0x1e18d44`, then `0x1e1a9b4` for channels 0–4) and the rest of the new
  code goes after it. Earlier builds simply ran 24 bytes into the breathing block: choosing Breathing
  then jumped into the middle of the patch code and the controller restarted.
- The report descriptor is at `0x1e32423`; the patched part starts at `0x1e32458`.
- The remap recording starts in the button scan `FUN_01e194dc` at `0x1e1a20a`: if M (bit 30 of the
  debounced word at `0x5f80`) is pressed, it jumps to `0x1e1a412`, which starts `m_def_record` when a
  paddle (mask `0x7800000`) is pressed too. The patch turns that jump into a goto to the next instruction.
- The M gate is in `FUN_01e1d292` at `0x1e1d2fa`: if M is set in the debounced word (top byte
  `b[0x5ea0+0xe3]`), it sets the flag `b[0x5ea0+0x27c]` and a timestamp; the flag is cleared 201 ticks
  after the last time M was seen. The flag's only reader, `0x1e1e044`, skips the report builder while it
  is set (unless bit 15 is), so the report froze with M pressed, since the patch reads M from the raw
  word, which sees it before the debounced one. The patch turns the 4-byte branch at `0x1e1d2fe` into
  two `nop`s, so the flag is never set. The same gate was found in the G9 2026 firmware by
  [mizasquare](https://github.com/mizasquare/legion-g9_2026-firmware) (`homem2026` `.m9`).
- **M hidden from the firmware** (`0x1e19716`, in the input task): the new button word `r4` has just
  been copied to `0x6430` (the raw word the report reads) and is about to be stored at `0x5ea0+220`,
  the word every other button state derives from (pressed at `0x5f80`, held for 2 s, held for 5 s and
  the rest), and with it every M shortcut, the M gate above, the remap recording and the blue light.
  The patch jumps to code that stores it without bit 30 and compares the masked words, as the stock
  code compared the plain ones. That code sits in the blue light block (`0x1e23b26`, "if the pressed
  word is exactly M, paint the Legion button with the shortcut color"), dead once M is hidden; its
  first instruction now skips it. With M hidden, the patches for the remap recording and the M gate
  above have nothing left to do, but they stay.
- **Legion gate** (`0x1e1df08`, report glue before the report builder): when the word is Legion alone
  and less than 150 ms have passed since it was last something else (time at `[r14+580]`), Legion is
  taken out. The patch always takes the "something else" path, which only refreshes that time.
- **Legion in chords** (`0x1e1df5c`): the code after it took Legion out of the word while another
  button was held with it (except in mode `[r14+380] == 2`, where the word was already taken without
  Legion). The patch jumps straight to the store of the word at `0x1e1df6e`.
- **Legion + d-pad volume** (`0x1e19b58`, input task): `if (mode != 7) goto 0x1e19c2a` skipped, in every
  mode but HID, a block that sends volume down / up (report ID 3 on the Consumer Control interface) for
  Legion + d-pad down / up (`0x11000` / `0x21000` in the pressed word) and sets `b[0x5ea0+576]`, which
  also makes the report glue skip the report builder. The patch makes it an unconditional goto.
- M, like the left paddles, is not one of the GPIO pins the scan reads: it comes from the word at
  `0x5fa4`, whose only store (`0x1e22742`) copies the button field of the type 2 packet
  (`A5 0E 02 …`) from the second chip.

I found the bits with two diagnostic builds that put bits 16–31 of the mapped word and of the raw word
into the report, read on the tablet while pressing each paddle.
