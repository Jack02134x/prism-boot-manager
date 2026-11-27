# Prism Boot Manager

A working x86-64 UEFI boot manager with a graphical menu, editable themes and a native desktop settings app. This is an early development prototype. It runs independently of GRUB.

Moving to another VM or conversation? Start with [HANDOFF.md](HANDOFF.md), [CHAT_HISTORY.md](CHAT_HISTORY.md) and the latest [verification results](VERIFICATION.md).

## Try it

From this directory:

```sh
make settings       # Open Prism Boot Manager settings
make run            # Build a disposable disk image and boot it in QEMU/OVMF
```

The Studio **Launch UEFI preview** button saves your configuration, builds it and opens a separate QEMU window. It uses a private test image; it does not install anything on the host's boot partition. Close that window to stop the test VM. Preview artifacts are kept under `build/preview-*` for debugging.

The included menu has **System check**, **Restart** and **Power off**. System check launches a separate EFI executable and returns when you press a key. Restart and Power off apply to the nested VM when testing in QEMU.

Use **Up/Down**, **Home/End**, and **Enter** in the boot menu. Any key cancels automatic boot. `timeout = 0` waits indefinitely. Lists scroll when there are more entries than fit on screen.

Studio lets you add, remove, rename and reorder entries; set the default and timeout; edit colors and spacing; and import a wallpaper. It edits normal files without root access. The live preview approximates the firmware layout; the QEMU preview runs the real boot manager. Save validates both configs and retains their previous contents in `.bak` files. Comments are replaced by the editor's normalized formatting.

## Build dependencies

On Arch Linux:

```sh
sudo pacman -S --needed base-devel gnu-efi python tk python-pillow \
  qemu-system-x86 qemu-ui-gtk edk2-ovmf mtools dosfstools
```

These are installed in this VM. The firmware is C11 and links GNU-EFI. The settings app uses Python, Tk and Pillow. The embedded Roboto font atlas is checked in, so a normal build does not need font-generation dependencies. To regenerate it, install `ttf-roboto` and run `python3 tools/make_font.py`.

`make` builds `build/BOOTX64.EFI` and `build/diagnostics.efi`. `make image` creates the 64 MiB FAT32 development image at `build/bootmanager.img`. This is an unpartitioned test volume, not an installer for a physical disk.

The Makefile defaults to Arch's GNU-EFI layout. Override `EFI_INCLUDE` and `EFI_LIB` for other distributions. Set `OVMF_CODE` and `OVMF_VARS` to your distribution's matching firmware/template paths if needed. The runner uses KVM when accessible and otherwise uses software emulation. Network and host disks are not attached to the test VM.

## Config files

The development configs live in `config/`. In an EFI system partition, their layout is:

```text
EFI/
  BOOT/
    BOOTX64.EFI
  BootManager/
    boot.ini
    theme.ini
    diagnostics.efi
    wallpaper-....bmp      # Optional
```

The boot manager always reads `/EFI/BootManager/boot.ini` from the partition it was launched from. Paths use `/` or `\` and start at that partition's root, not the running Linux filesystem root. This first version launches EFI programs from that same partition.

`boot.ini` controls behavior and ordered entries:

```ini
[boot]
title = Where to next?
default = linux
timeout = 5
theme = /EFI/BootManager/theme.ini

[entry:linux]
title = Arch Linux
subtitle = Everyday workspace
action = efi
path = /EFI/Linux/arch.efi
options =

[entry:windows]
title = Windows
subtitle = Games and other things
action = efi
path = /EFI/Microsoft/Boot/bootmgfw.efi

[entry:restart]
title = Restart
action = reboot

[entry:off]
title = Power off
action = shutdown
```

These OS paths are examples: you must supply the actual EFI programs and their required files. For Linux, a unified kernel image (UKI) is the intended initial route; it includes the kernel and initramfs in one EFI executable. The prototype does not assemble an initramfs or boot a plain kernel plus a separate initrd. `options` is passed as a UTF-16 UEFI load-options string; each launched program decides whether/how to use it.

Each entry needs a unique ID and a title. IDs use 1–31 ASCII letters, digits, underscores or hyphens. Supported actions are `efi` (the default), `reboot`, and `shutdown`. An EFI entry requires a path; reset actions require empty paths/options. There can be 1–32 entries. Titles support 63 characters, subtitles 127, paths 255 and options 511. Timeout is 0–300 seconds. Omitting the default selects the first entry.

`theme.ini` controls appearance separately:

```ini
[theme]
background = #101521
surface = #1C2535
foreground = #F3F5FA
muted = #9BAAC0
accent = #89B4FA
wallpaper =
wallpaper_dim = 45
corner_radius = 16
row_height = 82
```

Theme keys may be omitted to use the defaults above. Colors are `#RRGGBB`. Wallpaper dimming is 0–100 percent; corner radius is 0–32 pixels; row height is 64–112 pixels. With no wallpaper, the screen uses a subtle gradient based on the background and accent colors.

Firmware wallpaper support is uncompressed **24-bit BMP**, a 40-byte BITMAPINFOHEADER, dimensions at most 4096 × 4096, file size at most 16 MiB. Images fill the screen with a centered crop. Studio accepts PNG/JPEG/BMP/WebP and converts them to a compatible BMP of at most 1920 × 1080. The editor manages themes and wallpapers beneath `/EFI/BootManager/`.

Configuration syntax is deliberately small: printable ASCII, `[section]`, `key = value`, and whole-line `#`/`;` comments. Values are unquoted. Inline comments, interpolation, multiline values, duplicate keys/sections and unknown keys are rejected. Files are capped at 64 KiB and lines at 1023 bytes. Config errors display a recovery menu; theme/image errors use defaults and cancel automatic boot. Missing EFI programs display an error and keep the menu usable.

## Export

Studio's **Export EFI folder** writes the current validated settings and built binaries into a chosen folder that has no existing `EFI` subdirectory. It includes the selected theme and wallpaper. It does not copy your operating systems' loaders, register firmware boot entries or install to a disk. An existing EFI folder is never merged or overwritten by this export operation.

## Verification

```sh
make test           # C parser with ASan/UBSan + Python config/editor-model tests
make test-uefi      # Real QEMU/OVMF boot and input tests; no display required
make test-ui        # Desktop edit/save smoke test (requires xorg-server-xvfb)
python3 tests/uki_smoke.py --uki /path/to/linux.efi  # Optional kernel/initramfs handoff
```

The firmware suite checks graphical boot, launching/returning from another EFI executable, keyboard navigation, shutdown, automatic boot and cancellation, missing executables, invalid configs, and valid/invalid wallpaper loading. It saves actual firmware screenshots in `build/`.

For a headless session with QMP:

```sh
python3 tools/run_vm.py --headless --qmp /tmp/bootmanager-qmp.sock
```

Development binaries emit events to QEMU's debug port (`build/debug.log`). Remove `-DBM_DEBUG` from the build flags for a build without debug-port output.

## Current boundaries and next steps

This prototype targets x86-64 UEFI with keyboard input and ASCII labels. It prefers a 1280 × 800 graphics mode, can use other supported desktop-sized modes, and falls back to a text menu without suitable graphics. It has been exercised in QEMU/OVMF, including launching this VM's installed Linux Zen kernel and initramfs from an MBR EFI partition. That test used an initramfs shell on an isolated disk, not the running root filesystem. A complete installed-system boot and physical firmware testing remain outstanding.

The binary is unsigned: signed boot and key enrollment are not implemented. Cross-partition discovery, automatic OS detection, installation/rollback tooling, mouse support, configurable fonts, icons and broader layout customization are future work. The existing split keeps these additions independent: `firmware/` is the UEFI application, `settings/` is the desktop editor, and `config/` holds user data.

The loading flow follows UEFI's [`LoadImage` / `StartImage` boot services](https://uefi.org/specs/UEFI/2.11/07_Services_Boot_Services.html). Graphics use the firmware Graphics Output Protocol. Third-party font and GNU-EFI notices are included in `licenses/`.

## Installation on this development VM

Prism is now installed at `/boot/EFI/BOOT/BOOTX64.EFI`. The installed configuration is `/boot/EFI/BootManager/boot.ini`, separate from the demo files in `config/`. It defaults to **Arch Linux** after 8 seconds and also provides GRUB recovery, diagnostics, restart and shutdown entries.

The disk remains MBR. Its existing 1 GiB FAT32 `/boot` partition (`/dev/vda1`) was marked as an EFI system partition by changing its MBR type from `0x0B` to `0xEF`. Partition locations, sizes, filesystem UUIDs and BIOS boot code were preserved. The UEFI specification explicitly supports [EFI system partitions on MBR disks](https://uefi.org/specs/UEFI/2.11/05_GUID_Partition_Table_Format.html).

The installed Linux EFI image is `/boot/EFI/Linux/prism-linux-zen.efi`. It contains the kernel, initramfs and root-filesystem command line. `/etc/kernel/cmdline` stores that command line; `/etc/mkinitcpio.d/linux-zen.preset` now rebuilds both the existing BIOS initramfs and the EFI image during kernel updates. The EFI GRUB recovery loader at `/boot/EFI/Recovery/grubx64.efi` loads the existing `/boot/grub/grub.cfg`.

To boot Prism, shut down the VM, select **UEFI/OVMF** firmware in the host's VM settings with **Secure Boot disabled**, then start it again. This environment reports QEMU/KVM. The switch must be made by the host; the guest cannot replace its running firmware. Merely rebooting while still configured for BIOS starts the existing GRUB setup.

To edit the installed settings, run from this repository:

```sh
sudo python3 -m settings.app --config-dir /boot/EFI/BootManager
```

The pre-installation backup is `/var/backups/prism-before-efi.HH9zpl/` (also recorded in `/var/backups/prism-latest-backup`). It contains the original boot files, the first MiB of the disk including BIOS boot code, the partition table, fstab and the old kernel preset. The original BIOS GRUB files and boot code remain in place; switching the VM back to BIOS is the first recovery option if the EFI boot fails. Do not blindly restore a whole partition table after making subsequent disk-layout changes.

The isolated MBR/UEFI test and its kernel serial log are in `build/installed-uefi-test/`. The test reached the installed kernel's initramfs shell and confirmed command execution; a full desktop boot is the next check after the host firmware switch.
