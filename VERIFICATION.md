# Prism Boot Manager — verification record

Verified on 2026-11-27 in the original Arch Linux development VM, using nested QEMU/OVMF. This record describes completed checks, not intended behavior.

## Commands executed

```sh
make test test-ui test-uefi
python3 tests/uki_smoke.py --uki /boot/EFI/Linux/prism-linux-zen.efi
```

Both commands exited successfully.

## Results

| Check | Result |
| --- | --- |
| C configuration parser under AddressSanitizer/UndefinedBehaviorSanitizer | Passed validation, limits and 20,000 malformed-input iterations |
| Python model tests | 8 passed |
| Desktop editor | Passed add/edit/reorder, default/timeout selection, wallpaper import, save/reload and removal |
| UEFI menu | Booted successfully in OVMF |
| EFI program launching | Diagnostic executable started and returned to the menu |
| Keyboard and shutdown | Navigation and power-off action passed |
| Default/timeout | Automatic launch occurred once; input canceled the timer |
| Missing EFI executable | Reported an error and retained the menu |
| Invalid configuration | Displayed a recovery menu |
| Wallpaper | Valid BMP produced expected pixels; invalid BMP fell back without crashing |
| MBR with an EFI system partition | OVMF booted Prism successfully |
| Real Linux UKI handoff | Prism started Linux `7.3.6-zen1-1-zen`; its initramfs shell executed `uname -r` |

The UKI test supplied `console=ttyS0,115200 rdinit=/bin/sh loglevel=7` through the test entry's load options. Those options are confined to the temporary test disk. The source UKI was copied, not modified. No host block devices or running root filesystem were attached to the nested VM. The test's temporary disk was removed afterward.

## Evidence remaining in the original workspace

Generated logs/screenshots are ignored by Git and can be recreated:

- `build/verification.log`: parser, model, GUI and UEFI suite output.
- `build/uki-verification.log`: Linux handoff test summary.
- `build/uki-smoke/kernel-serial.log`: kernel boot and initramfs-shell output.
- `build/uki-smoke/debug.log`: Prism's boot and image-loading events.
- `build/uki-smoke/menu.png`: actual Prism screen from the MBR/UEFI test.
- `build/boot-preview.png`, `build/settings-preview.png`: firmware and desktop screenshots.

Tested Prism EFI binary SHA-256:

```text
fe6793acbeaad2a80eecaf9771b9cb8fd9db341fd3f12d3ef97e1a3aadb1d7fc
```

Tested original-VM Linux UKI SHA-256:

```text
7cd0a26a160c712c23bf3b8c33de96af19997ba3ead1e13e5b9c751753dce49f
```

The kernel image is machine-specific and is not part of the source checkout.

## Not yet verified

- A complete boot into an installed Linux root filesystem and desktop.
- A reboot of the original VM using its newly installed EFI boot files.
- Windows boot, physical firmware, Secure Boot, or other architectures.
- The original BIOS fallback after the installation changes; its files and boot code were preserved but it has not been reboot-tested.

The next milestone is a full boot in the user's new UEFI test VM, using that VM's own kernel image and root UUID. See [HANDOFF.md](HANDOFF.md) for the continuation plan.
