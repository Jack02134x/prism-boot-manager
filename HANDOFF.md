# Prism Boot Manager — continuation handoff

Prepared 2026-11-27. Read this first when continuing from a fresh checkout or another Codex conversation. [CHAT_HISTORY.md](CHAT_HISTORY.md) contains the visible conversation history; [README.md](README.md) documents the implementation.

## User intent and decisions

- Build a modern boot manager with an editable boot-entry configuration, a separate theme configuration, wallpapers and a desktop settings application.
- The user explicitly chose a **new UEFI boot manager**, not a GRUB theme or GRUB configuration wrapper.
- The project name is **Prism Boot Manager**.
- The latest plan is to verify in the existing nested test VM, push the source to Git and create another VM for further testing. The user subsequently asked the assistant to perform the push. Do not assume the user still wants the current host VM rebooted or switched to EFI.
- The user requested a conversation copy for continuity. Do not claim access to the earlier main-PC conversation; it was never provided.

## What exists

- `firmware/`: standalone x86-64 UEFI application in C11 using GNU-EFI. Graphics Output Protocol, embedded Roboto font atlas, scrolling keyboard menu, timeout/default selection, EFI image launching, reboot/shutdown and a text fallback.
- `settings/`: native Python/Tk/Pillow editor. Entry add/edit/remove/reorder, theme controls, wallpaper conversion, approximate visual preview, real QEMU preview and EFI-folder export.
- `config/boot.ini`: ordered demo entries and boot behavior.
- `config/theme.ini`: colors, wallpaper/dimming, row height and corner radius.
- `tools/`: build a disposable FAT image, launch QEMU/OVMF and regenerate the font atlas.
- `tests/`: parser/model tests, editor smoke test, QEMU boot tests and an optional real Linux UKI handoff test.
- `licenses/`: third-party notices for embedded font and GNU-EFI code.

`/EFI/BootManager/` remains the technical directory name; the visible product name is Prism Boot Manager. Renaming that path is not necessary for branding and would require coordinated config/export/firmware changes.

The build creates `build/BOOTX64.EFI`, `build/diagnostics.efi` and `build/bootmanager.img`. The image is a disposable development volume, not an installer. `make run` does not attach the running machine's system disk.

## Reproduce on a fresh VM

Create the new VM with **x86-64 UEFI/OVMF** and **Secure Boot disabled** from the outset. Install its OS normally with an EFI system partition. A fresh GPT layout is convenient; converting the old VM's disk is unnecessary for this plan.

On an Arch Linux test VM, after cloning the user's repository:

```sh
sudo pacman -S --needed base-devel gnu-efi python tk python-pillow \
  qemu-system-x86 qemu-ui-gtk edk2-ovmf mtools dosfstools xorg-server-xvfb
make
make test
make test-ui
make test-uefi
make settings
# Or open the actual firmware demo:
make run
```

These packages and paths were used on the original Arch VM. Other distributions may need the `EFI_INCLUDE`, `EFI_LIB`, `OVMF_CODE` and `OVMF_VARS` overrides documented in README. The GUI requires a desktop display. QEMU uses KVM if available; otherwise it falls back to software emulation.

The default menu launches the included diagnostic application. It does **not** contain the new VM's operating system, kernel or root-filesystem UUID. To test a real Linux kernel without installing Prism, first create or locate that VM's unified kernel image (UKI), then run:

```sh
python3 tests/uki_smoke.py --uki /path/to/that-machines-kernel.efi
```

This test copies the supplied UKI into a temporary MBR/EFI disk, boots Prism under OVMF, launches the kernel with test-only options, and checks that its initramfs shell executes `uname -r`. It requires `/bin/sh` in the initramfs. It never attaches the original root filesystem. Evidence is kept under `build/uki-smoke/`; temporary disks are removed.

For a full boot of the new VM, inspect **its** firmware, partition layout, mount points, installed kernel, initramfs and root UUID first. Create its UKI with its own kernel command line. Export Prism to a staging folder, add a Linux entry pointing to that UKI on the same EFI partition, then install the reviewed files. There is currently no general-purpose installation command. Do not blindly copy the original VM's UUID, `/dev/vda` assumptions or partition-edit commands.

## Validation and limitations

See [VERIFICATION.md](VERIFICATION.md) for the latest measured results. Distinguish these milestones:

1. Firmware menu and a separate EFI diagnostic executable: tested.
2. Actual Linux kernel plus initramfs shell, via Prism on an MBR EFI partition: tested.
3. Full installed Linux root filesystem and desktop, physical hardware, or Windows boot: not yet verified.

Current limits: x86-64 only, unsigned binaries, ASCII labels/configs, keyboard input, same-partition EFI targets, BMP decoding in firmware. No automatic OS detection, cross-partition selection, Secure Boot signing/enrollment, general installer/rollback tool, mouse support or configurable fonts yet. The settings preview approximates the firmware renderer. Saving through the editor normalizes formatting and drops comments, with `.bak` backups.

## Original VM state — historical, not portable setup instructions

The working directory was `/home/virt-user/bootmanager`. The machine reports QEMU/KVM (Q35), even though the user originally called it VirtualBox. It was still running legacy BIOS at the last check. The user enabled passwordless sudo for `virt-user` in this disposable VM; do not assume that access exists in a new VM.

Changes made before the user chose the fresh-VM plan:

- Created a 4 GiB root-owned mode-600 `/swapfile` and added it to `/etc/fstab`. Original fstab backup: `/etc/fstab.backup.kdbgcO`.
- Installed build, GUI and nested-QEMU dependencies.
- Backed up the boot files, partition table, first MiB of disk, fstab and kernel preset to `/var/backups/prism-before-efi.HH9zpl/`; the path is also in `/var/backups/prism-latest-backup`.
- Installed Prism at `/boot/EFI/BOOT/BOOTX64.EFI` and its configuration at `/boot/EFI/BootManager/`. The installed config differs from the repository demo: it defaults to Arch Linux after eight seconds and includes GRUB recovery.
- Installed the original machine's Linux UKI at `/boot/EFI/Linux/prism-linux-zen.efi`; its kernel was `7.3.6-zen1-1-zen`.
- Installed a GRUB EFI recovery executable at `/boot/EFI/Recovery/grubx64.efi`, which reads the existing GRUB config.
- Added `/etc/kernel/cmdline` and `default_uki` to `/etc/mkinitcpio.d/linux-zen.preset`; verified that mkinitcpio rebuilds both the existing BIOS initramfs and the UKI.
- Changed only the first partition's MBR type byte from `0x0B` to `0xEF`. The disk remains MBR. Partition locations/sizes, filesystem UUIDs and BIOS boot code were retained. No GPT conversion or reformat occurred.

Those files outside the repository will **not** travel with a Git push. The historical backup remains only in the original VM. The original BIOS setup was preserved but has not been reboot-tested since this work. The latest user message does not request reverting these changes.

## Git handoff

After this handoff was first prepared, the user initialized Git on branch `main`, configured `origin` as `https://github.com/Jack02134x/prism-boot-manager.git`, and asked the assistant to commit and push the project. The user approved using `Jack02134x` and its GitHub noreply address for commit attribution. Use `git status`, `git log` and `git remote -v` to inspect the checkout's current synchronization state.

Commit source, configs, documentation, tests, `firmware/font.h` and the license notices. `.gitignore` excludes `build/`, Python caches and demo config `.bak` files. Do not force-add test disks, kernel binaries, firmware variable stores or machine boot backups. All generated demo artifacts can be rebuilt from the checkout; a real OS UKI must come from the new VM.

## Suggested next-session prompt

> Continue Prism Boot Manager. Read HANDOFF.md, README.md and VERIFICATION.md first. I want a standalone UEFI boot manager with a desktop editor and separate boot/theme configs. The previous VM passed nested QEMU/OVMF tests, including a Linux kernel/initramfs handoff, but a full installed-system boot is still unverified. This is a new VM: inspect its firmware, partitions and kernel before adapting installation steps. Do not reuse the previous VM's root UUID. Keep the project name Prism Boot Manager and preserve the separate boot.ini/theme.ini design.
