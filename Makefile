EFI_INCLUDE ?= /usr/include/efi
EFI_LIB ?= /usr/lib
CC := gcc
CFLAGS := -std=c11 -O2 -Wall -Wextra -Werror -fpic -ffreestanding -fno-stack-protector -fno-stack-check -fshort-wchar -mno-red-zone -maccumulate-outgoing-args -DGNU_EFI_USE_MS_ABI -DBM_DEBUG -I$(EFI_INCLUDE) -I$(EFI_INCLUDE)/x86_64
LDFLAGS := -nostdlib -znocombreloc -T $(EFI_LIB)/elf_x86_64_efi.lds -shared -Bsymbolic
EFI_SECTIONS := -j .text -j .sdata -j .data -j .rodata -j .dynamic -j .dynsym -j .dynstr -j .rel -j .rela -j .reloc

.PHONY: all image run settings test test-uefi test-ui clean
all: build/BOOTX64.EFI build/diagnostics.efi

build:
	mkdir -p build
build/%.o: firmware/%.c firmware/config.h Makefile | build
	$(CC) $(CFLAGS) -c $< -o $@
build/graphics.o: firmware/font.h firmware/graphics.h
build/main.o: firmware/graphics.h
build/bootmanager.so: build/main.o build/config.o build/graphics.o
	ld $(LDFLAGS) $(EFI_LIB)/crt0-efi-x86_64.o $^ -L$(EFI_LIB) -lefi -lgnuefi -o $@
build/diagnostics.so: build/diagnostics.o
	ld $(LDFLAGS) $(EFI_LIB)/crt0-efi-x86_64.o $^ -L$(EFI_LIB) -lefi -lgnuefi -o $@
build/BOOTX64.EFI: build/bootmanager.so
	objcopy $(EFI_SECTIONS) -O pei-x86-64 --subsystem=10 $< $@
build/diagnostics.efi: build/diagnostics.so
	objcopy $(EFI_SECTIONS) -O pei-x86-64 --subsystem=10 $< $@
image: all
	python3 tools/make_image.py
run: image
	python3 tools/run_vm.py
settings:
	python3 -m settings.app
test: all
	$(CC) -std=c11 -g -Wall -Wextra -Werror -fsanitize=address,undefined firmware/config.c tests/config_test.c -o build/config_test
	./build/config_test
	python3 -m unittest discover -s tests -v
test-uefi: image
	python3 tests/qemu_smoke.py
test-ui: all
	xvfb-run -a -s '-screen 0 1400x1000x24' python3 tests/ui_smoke.py
clean:
	rm -rf build
