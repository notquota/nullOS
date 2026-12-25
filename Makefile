.DEFAULT_GOAL := all

BUILD_DIR ?= build-make
RELEASE_DIR ?= build-release
DISK_MIB ?= 1024
SERIAL ?=

.PHONY: all updates image iso release release144 check clean help

# Default: create signed .bundle files in updates/.
all: updates

updates:
	@test -n "$(SERIAL)" || \
		(echo "Usage: make SERIAL=19"; exit 1)
	bash tools/build-144.sh "$(SERIAL)"

# Build the kernel and formatted NullFS disk image only.
image:
	bash tools/build.sh "$(BUILD_DIR)" "$(DISK_MIB)"

# Explicit ISO target. Not part of the default release process.
iso: image
	bash tools/build-iso.sh \
		"$(BUILD_DIR)/boot/nullos.img" \
		"$(BUILD_DIR)/NullOS.iso"

release:
	bash tools/build-release.sh "$(RELEASE_DIR)" "$(DISK_MIB)"

release144: updates

check:
	bash -n tools/build.sh
	bash -n tools/build-iso.sh
	bash -n tools/build-release.sh
	bash -n tools/build-144.sh
	bash -n boot/build.sh
	python3 tools/formats143.py --check

clean:
	rm -rf "$(BUILD_DIR)"

help:
	@echo "NullOS build system"
	@echo ""
	@echo "make SERIAL=19       Build signed update bundles"
	@echo "make updates SERIAL=19"
	@echo "make image           Build kernel and NullFS disk"
	@echo "make iso             Explicitly build an ISO"
	@echo "make check           Check build scripts"
	@echo "make clean           Remove default build directory"