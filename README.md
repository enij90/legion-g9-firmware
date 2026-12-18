# Legion G9 firmware patches

[![Discord: Armada LegionTab3](https://img.shields.io/badge/Discord-Armada%20LegionTab3-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/vdGuWa6sUK)

Patches for the firmware of the **Lenovo Legion G9** controller (2025), the one that docks to the
Legion Tab Gen 3 (Legion Y700 2025). One image with two patches:

- **Per-LED lighting**: each of the 10 LEDs on the grips can be set on its own, with its own color and
  brightness, instead of one color per side.
- **Buttons**: the four back paddles and the M button become buttons of their own, the controller's
  own shortcuts are gone, and M and the Legion button reach the system exactly as you press them.

Per-LED Ambilight, each grip LED following its own piece of the screen edge:

https://github.com/user-attachments/assets/490ddd0e-5a0a-4dd6-ab39-dcf86cef98fa

I run them on my [Armada port for the Legion Tab Gen 3](https://github.com/enij90/armada-tb321fu).

**Experimental**: so far tested only on my own controller. Read [Recovery](docs/recovery.md) before
flashing.

> [!WARNING]
> **Flashing firmware is risky and you do it at your own risk.** These images are unofficial and not
> made or supported by Lenovo. Installing any firmware, patched or stock, can leave the controller
> unusable, and it may void your warranty. I take no responsibility for damaged controllers or any
> other consequence of using this repository.

**Made for the original G9 (2025)**: USB `3537:1134`, product name "Legion Gaming Controller G9",
firmware line `legion-g9`. The **G9 2026** (`3537:1136`, `legion-g9-2026`) has its own build of the
same patches, **not tested on a controller yet**: see [G9 2026](#g9-2026). The **G9 Wuji**
(`legion-g9-wuji`) is not supported: do not flash any of these images on it. The **Legion G7** has a
patch of its own, tested on a controller: see [Legion G7](#legion-g7).

This repository has no firmware in it. The tool downloads the official Lenovo firmware from the same
update server the Legion app uses, checks its hash, and applies only my patch bytes on top of it.

The easiest way to install it is my Decky plugin [UltraDeck G9](https://github.com/enij90/decky-ultradeck-g9):
see [Flash](#flash).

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

What the shortcuts used to change is set from my Decky plugin
[UltraDeck G9](https://github.com/enij90/decky-ultradeck-g9) (vibration, lights, triggers, sticks) or
from the Legion app (also the paddle mappings).

## Which image

| image | zip version |
|---|---|
| per-LED lighting and the buttons | 0.50 |
| the stock firmware back | 0.49 |

Earlier there were also builds with only one of the two patches (0.51, 0.52). They are gone: build
0.50.

**Images built before December 2026 restart the controller as soon as Breathing is chosen**, from the
Legion app, M + stick or any lighting tool: rebuild and flash again.

When I update a patch, the image keeps the version number 0.50. To tell one build from another,
compare the sha256 of its `ota.bin` with the table in [Build](#build).

## Build

Needs Python 3 (standard library only).

1. Download the official firmware:

   ```sh
   cd tools
   python3 g9fw.py fetch    # official legion-g9_firmware_0.48.zip, hash checked
   ```

2. Build the image:

   ```sh
   python3 g9fw.py build legion-g9_firmware_0.48.zip    # -> legion-g9_firmware_0.50.zip
   ```

   The version is only a number for the Legion app (see [Flash](#flash)). Do not rename the zip,
   since the app reads the version from the file name.

To go back to the stock firmware:

```sh
python3 g9fw.py recovery legion-g9_firmware_0.48.zip    # stock image as legion-g9_firmware_0.49.zip
```

The current image has `ota.bin` sha256
`26fec09042162c09aa80fe9878034ba1ef2ec521ed29c667ef0fa3aede014e60`.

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

### With UltraDeck G9 (recommended)

On a tablet with Steam's Game Mode and Decky Loader, [UltraDeck G9](https://github.com/enij90/decky-ultradeck-g9)
installs the image from the Quick Access menu: **General → Firmware → Install Patched Firmware**, and
**Back to Stock Firmware** to go back. It downloads the official firmware, applies the patches, checks
the result against the hashes above and flashes it over USB, with no phone and no terminal. It works
with the G9 2025 and, untested, with the G9 2026.

### From a computer

[`tools/g9flash.py`](tools/g9flash.py) flashes a zip built here over USB, without the Legion app
(on Linux through `/dev/hidraw*`, as root or with write access to it; elsewhere with the `hidapi` Python package). The controller must be in
its Legion/Android mode (blue light). Only the blocks that differ are rewritten, and an interrupted
update can be run again from the bootloader:

```sh
cd tools
python3 g9flash.py flash legion-g9_firmware_0.50.zip --switch
```

`python3 g9flash.py --help` lists the other commands (`probe`, `reboot`, `dryrun`).

### With the Legion app

You need the official Legion controller app for Android (package `com.legion.xtouch`). It is not on the
Play Store; Lenovo's download page is <https://lenovoshare.vgabc.com/download.html> (in Chinese: the
**下载G9安装包** button, "download the G9 package"). I flashed with version 2.0.51 of the app; the page
currently offers 2.0.31.

1. Copy the zip to the `Download/legion` folder of the phone with the Legion app.
2. Connect the G9 to the phone, open the app, go to the firmware update and choose **Local file**, then
   pick the zip.

The app takes the version from the file name and only flashes a version above the one the controller
reports. The controller reports 0.48 with the patches too, so the fixed numbers above keep working:
you can flash 0.50 again over 0.50, and the stock recovery zip named 0.49 always goes in.

## G9 2026

The same image, ported to the G9 2026 firmware (official 0.10): same behaviour and same per-LED
protocol. UltraDeck G9 recognises the 2026 and installs its image, behind an **I Understand the
Risk** toggle; on Linux the new buttons also need an InputPlumber map for the 2026. The 2026 code has
the same structure as the 2025 one, moved around, so the port changes the same places; the details are in [docs/g9-2026-port.md](docs/g9-2026-port.md).

**Untested**: the images are checked by re-disassembling every patched spot, but I have no G9 2026, so
none of them has run on a controller yet. If you try one, have the stock image (0.11 below) ready and
say how it went on the Discord.

Build with `--model 2026` (it uses the patches in the folders ending in `2026`):

```sh
cd tools
python3 g9fw.py --model 2026 fetch      # official legion-g9-2026_firmware_0.10.zip, hash checked
python3 g9fw.py --model 2026 build legion-g9-2026_firmware_0.10.zip      # -> legion-g9-2026_firmware_0.50.zip
python3 g9fw.py --model 2026 recovery legion-g9-2026_firmware_0.10.zip   # stock image back, as 0.11
```

Flash as in [Flash](#flash) (UltraDeck G9 builds it by itself); the zips are named `legion-g9-2026_firmware_<version>.zip`, and the
controller keeps reporting 0.10. The image has `ota.bin` sha256
`b2eecd8d58fcf4184d6e99cd73dc120f7d4e0c755fb1fa0ba534e44bfaccf3bf`.

## Legion G7

A patch for the G7's main chip (official 130.9 → 130.50): L4, R4, M and Screenshot become buttons of
their own (`BTN_TRIGGER_HAPPY1`–`4`), Screenshot stops sending Volume Down + Power, the M shortcuts are
gone, and the Legion and M LEDs take a colour of their own. Tested on a G7: flashing both ways, the new
buttons and the LED colours.

```sh
cd tools
python3 g7fw.py fetch                                     # official legion-g7_firmware_130.09-2.1.zip
python3 g7fw.py build legion-g7_firmware_130.09-2.1.zip   # -> legion-g7_firmware_130.50-2.1.zip
python3 g7flash.py flash legion-g7_firmware_130.50-2.1.zip --switch
```

The flasher is for Linux and needs root. It keeps the pad's settings across the flash. UltraDeck G9
(0.2.2 or later) does the same from its **Firmware** section.

The official 130.09 zip, flashed as it is, takes the pad back to stock. Details, the flasher and the
calibration on the pad: [docs/g7.md](docs/g7.md).

## GameSir G8+ MFi

Work in progress: there is no patched firmware for it here. [`tools/g8flash.py`](tools/g8flash.py) reads
the pad's settings and can check and flash the official 8900 firmware. **Not tested on a controller
yet**: follow [docs/g8mfi-flash-test.md](docs/g8mfi-flash-test.md), and do not flash with it before its
read-only steps have worked.

## Using per-LED

Per-LED needs a lighting tool that drives each LED. My Decky plugin
[UltraDeck G9](https://github.com/enij90/decky-ultradeck-g9) does: in its **Lights** tab choose
**Ambilight** and turn on **One color per LED**. Each grip LED then follows its own piece of the
screen edge.

Only turn it on with the patched image. On the stock firmware each per-LED command paints the whole
grip, and the grips jump between colors.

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
  [jl-casella](https://github.com/jl-casella/decky-colores): the lighting plugin the per-LED mode was
  first made for, and where UltraDeck G9's Ambilight comes from.
- [kagaimiq/jl-uboot-tool](https://github.com/kagaimiq/jl-uboot-tool): flash access through the Jieli
  download mode, my last-resort recovery.
- [dank0i/cyclone2](https://github.com/dank0i/cyclone2): reverse engineering of a twin GameSir controller,
  a great map of this firmware family.
- [mizasquare/legion-g9_2026-firmware](https://github.com/mizasquare/legion-g9_2026-firmware): an
  Android-oriented G9 2026 firmware built from these patches, where the M gate was found (the same
  code is in the 2025 firmware). Its 2026 image tool and patch sites, checked there on a real
  controller, are where the 2026 buttons patch here starts from.
- [CodeKi0303/g8-compat-patcher](https://github.com/CodeKi0303/g8-compat-patcher): a patcher for the
  G7's twin, the GameSir G8 Galileo, and a first look at this firmware.
- [Armada](https://github.com/armada-os/armada), the OS I run the G9 with, and
  [my port of it to the Legion Tab Gen 3](https://github.com/enij90/armada-tb321fu).

Lenovo, Legion and GameSir are trademarks of their owners. Not affiliated with them.
