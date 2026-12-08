# Legion G9 firmware patches

[![Discord: Armada LegionTab3](https://img.shields.io/badge/Discord-Armada%20LegionTab3-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/vdGuWa6sUK)

Patches for the firmware of the **Lenovo Legion G9** controller (2025), the one that docks to the
Legion Tab Gen 3 (Legion Y700 2025). There are two patches, and you can build an image with either
one or with both:

- **Per-LED lighting**: each of the 10 LEDs on the grips can be set on its own, with its own color and
  brightness, instead of one color per side.
- **Buttons**: the four back paddles and the M button become buttons of their own, the controller's
  own shortcuts are gone, and M and the Legion button reach the system exactly as you press them.

Per-LED lighting with Colores, each grip LED following its own piece of the screen edge:

https://github.com/user-attachments/assets/490ddd0e-5a0a-4dd6-ab39-dcf86cef98fa

I run them on my [Armada port for the Legion Tab Gen 3](https://github.com/enij90/armada-tb321fu).

**Experimental**: so far tested only on my own controller. Read [Recovery](docs/recovery.md) before
flashing.

**Only for the original G9 (2025)**: USB `3537:1134`, product name "Legion Gaming Controller G9",
firmware line `legion-g9`. The **G9 2026** and the **G9 Wuji** run different firmware
(`legion-g9-2026`, `legion-g9-wuji`): do not flash this on them.

This repository has no firmware in it. The tool downloads the official Lenovo firmware from the same
update server the Legion app uses, checks its hash, and applies only my patch bytes on top of it.

## What changes

**Per-LED lighting** ([docs/perled.md](docs/perled.md))

- Each grip LED takes its own color and brightness. The Legion button follows the LED next to it.
- Effects, single colors and the Legion app work as with the stock firmware, Breathing included.

**Buttons** ([docs/paddles.md](docs/paddles.md))

- The four paddles and M send buttons of their own (L4, R4, L5, R5 and M on Linux) instead of copies
  of other buttons.
- The controller no longer has shortcuts of its own. The firmware does not see M any more, so none of
  the M combinations does anything: right stick as a mouse, left stick for the light effect and
  brightness, Start/Select for the vibration, the face buttons and triggers for turbo, M + paddle for
  the remap recording, and the blue Legion light while M is held. Legion + d-pad no longer changes
  the volume either.
- M and the Legion button follow the finger. The stock firmware held back the gamepad report while M
  was down, dropped the Legion button for its first 150 ms when pressed alone, and dropped it while
  another button was held with it: short presses got lost and long ones arrived late. All three are
  gone, and the sticks and the d-pad keep working while either button is held.

What the shortcuts used to change (vibration, lights, the paddle mappings) is set from the Legion app.

## Which image

| you want | patches | zip version | tested |
|---|---|---|---|
| per-LED lighting and the buttons | `perled` + `paddles` | 0.50 | yes |
| only the buttons | `paddles` | 0.51 | built, not flashed |
| only per-LED lighting | `perled` | 0.52 | built, not flashed |
| the stock firmware back | none | 0.49 | yes |

Either patch works on its own: with only the buttons patch the lights work as with the stock firmware,
and with only the per-LED patch the buttons do.

**Images built before December 2026 restart the controller as soon as Breathing is chosen**, from the
Legion app, M + stick or any lighting tool: rebuild and flash again.

When I update a patch, its image keeps the same version number (0.50, 0.51 or 0.52). To tell one
build from another, compare the sha256 of its `ota.bin` with the table in [Build](#build).

## Build

Needs Python 3 (standard library only).

1. Download the official firmware:

   ```sh
   cd tools
   python3 g9fw.py fetch    # official legion-g9_firmware_0.48.zip, hash checked
   ```

2. Build the image you chose. `build` applies only the patches listed at the end of the command:

   ```sh
   # per-LED lighting + buttons
   python3 g9fw.py build legion-g9_firmware_0.48.zip 0.50 ../patches/perled/edits.txt ../patches/paddles/edits.txt
   # buttons only
   python3 g9fw.py build legion-g9_firmware_0.48.zip 0.51 ../patches/paddles/edits.txt
   # per-LED lighting only
   python3 g9fw.py build legion-g9_firmware_0.48.zip 0.52 ../patches/perled/edits.txt
   ```

   Each command writes `legion-g9_firmware_<version>.zip`. The version is only a number for the
   Legion app (see [Flash](#flash)), and it must be a plain number: the app does not accept letters
   in it. Do not rename the zip, since the app reads the version from the file name.

To go back to the stock firmware:

```sh
python3 g9fw.py recovery legion-g9_firmware_0.48.zip    # stock image as legion-g9_firmware_0.49.zip
```

The current images. The version only changes the zip name, so `ota.bin` is the same whatever number
you build it with:

| patches | `ota.bin` sha256 |
|---|---|
| per-LED + buttons | `26fec09042162c09aa80fe9878034ba1ef2ec521ed29c667ef0fa3aede014e60` |
| buttons only | `febd916da1073947b5a11518e6f09a0065b9ecc1dab7987de89b980b2071fe40` |
| per-LED only | `59ee06e1d90fbe6ee29bf74e6aea2138479a4570598d1f58241a80ee9e8839de` |

Older builds, all of which restart the controller in Breathing:

| patches | `ota.bin` sha256 |
|---|---|
| per-LED + paddles and M (M follows the finger) | `01455eddda2d8ba696d922228c093684818ed940aa76a82ddb4e142438dbf4aa` |
| per-LED + paddles and M (M + paddle no longer remaps) | `52b0f1dff6e5923037d205535a93c86304436325eda9dfd6b1676121e8ce22ee` |
| per-LED (Legion button follows the right grip) + paddles and M | `9c8e280f1de747de77e03496d4a18f4ce9a48a58931ac8ae7b7a8e0d7d21bff4` |
| paddles and M only | `4f0a5345d75a050248e76d2fe92921c8ddb8e552f0014ad102be0e46c01e4b74` |
| per-LED (off on black) + paddles and M | `10ca54870a83c2b8ba403e664c803b5403ee370c89adf0f8027611ecb797b5cd` |
| per-LED + paddles and M | `eae7b77f90ec4738fed115eb278d0d9dd1597a450b72eaa46bdfbd9ec6261097` |

## Flash

You need the official Legion controller app for Android (package `com.legion.xtouch`). It is not on the
Play Store; Lenovo's download page is <https://lenovoshare.vgabc.com/download.html> (in Chinese: the
**下载G9安装包** button, "download the G9 package"). I flashed with version 2.0.51 of the app; the page
currently offers 2.0.31.

1. Copy the zip to the `Download/legion` folder of the phone with the Legion app.
2. Connect the G9 to the phone, open the app, go to the firmware update and choose **Local file**, then
   pick the zip.

The app takes the version from the file name and only flashes a version above the one the controller
reports. The controller reports 0.48 with the patches too, so the fixed numbers above keep working:
you can flash 0.50 again over 0.50, or switch to 0.51 and back, and the stock recovery zip named 0.49
always goes in.

## Using per-LED

Per-LED needs a lighting tool that drives each LED. I use my build of Colores, which samples 5 points
per side of the screen:

1. Download `Colores.zip` from the
   [release on my fork](https://github.com/enij90/decky-colores/releases/latest) and install it in Decky
   (developer mode, install from file). The source is the
   [`g9-perled`](https://github.com/enij90/decky-colores/tree/g9-perled) branch.
2. Per-LED is off by default: create an empty file named `g9-perled` in the plugin settings folder
   (`~/homebrew/settings/Colores/`) and restart Decky.

Only enable it with an image that has the per-LED patch. On any other firmware, including the
buttons-only image, each per-LED command paints the whole grip, and the grips jump between colors.

To drive the LEDs from your own program, the protocol is in [docs/perled.md](docs/perled.md).

## Using the buttons

Leave the paddles **unmapped** in the Legion app: a mapped paddle also sends the button it is mapped
to. The four paddles and M then send buttons of their own (`BTN_Z`, `BTN_C` and
`BTN_TRIGGER_HAPPY1`–`3`); for the last three the patch turns 4 unused padding bits of the report into
new HID buttons. On Linux they need InputPlumber map entries to show up as L5, R5 and the Quick Access
button: see [docs/paddles.md](docs/paddles.md).

My Armada port maps all five. Other distributions using InputPlumber need the G9 profile from
Armada, adapted as described in
[docs/paddles.md](docs/paddles.md#other-distributions-with-inputplumber).

## How it was made

The patches are written in pi32v2 assembly ([patches/perled/perled.s](patches/perled/perled.s),
[patches/paddles/paddles.s](patches/paddles/paddles.s)) and assembled with the Jieli toolchain. The
assembled bytes are committed in each `edits.txt`, so building the firmware does not need the toolchain;
`tools/assemble.sh <name>` regenerates them.

Along the way I found that half of the firmware image is encrypted with a shifted key, which every
earlier tool decrypted wrong: see [docs/sfc-key.md](docs/sfc-key.md). `tools/g9fw.py decrypt` writes
the correct plain image for disassembly.

## Credits

- [Colores](https://github.com/Hooandee/decky-colores) by Hooandee, and the Armada OS fork by
  [jl-casella](https://github.com/jl-casella/decky-colores) that my branch builds on: the lighting
  plugin the per-LED mode was made for.
- [kagaimiq/jl-uboot-tool](https://github.com/kagaimiq/jl-uboot-tool): flash access through the Jieli
  download mode, my last-resort recovery.
- [dank0i/cyclone2](https://github.com/dank0i/cyclone2): reverse engineering of a twin GameSir controller,
  a great map of this firmware family.
- [mizasquare/legion-g9_2026-firmware](https://github.com/mizasquare/legion-g9_2026-firmware): the
  G9 2026 port of these patches, where the M gate was found; the same code is in the 2025 firmware.
- [Armada](https://github.com/armada-os/armada), the OS I run the G9 with, and
  [my port of it to the Legion Tab Gen 3](https://github.com/enij90/armada-tb321fu).

Lenovo, Legion and GameSir are trademarks of their owners. Not affiliated with them.
