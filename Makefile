
.DEFAULT_GOAL := all

BUILD_DIR ?= build-make
RELEASE_DIR ?= build-release
DISK_MIB ?= 1024
SERIAL ?=

.PHONY: all image iso release release144 check clean help

all: iso

# Build the kernel and formatted NullFS disk image.
image:
	bash tools/build.sh "$(BUILD_DIR)" "$(DISK_MIB)"

# Build a bootable ISO from the generated disk.
iso: image
	bash tools/build-iso.sh \
		"$(BUILD_DIR)/boot/nullos.img" \
		"$(BUILD_DIR)/NullOS.iso"

# Build a standard release including ISO and VDI.
release:
	bash tools/build-release.sh "$(RELEASE_DIR)" "$(DISK_MIB)"

# Build a signed 14.4-compatible release.
release144:
	@test -n "$(SERIAL)" || \
		(echo "Usage: make release144 SERIAL=19"; exit 1)
	bash tools/build-144.sh "$(SERIAL)"

# Check build scripts without creating an image.
check:
	bash -n tools/build.sh
	bash -n tools/build-iso.sh
	bash -n tools/build-release.sh
	bash -n boot/build.sh
	python3 tools/formats143.py --check

# Only remove the default Makefile build directory.
clean:
	rm -rf "$(BUILD_DIR)"

help:
	@echo "NullOS build system"
	@echo ""
	@echo "make                 Build disk and ISO"
	@echo "make image           Build disk image"
	@echo "make iso             Build disk image and ISO"
	@echo "make release         Build ISO and VDI"
	@echo "make release144 SERIAL=19"
	@echo "make check           Check build scripts"
	@echo "make clean           Remove default build directory"
