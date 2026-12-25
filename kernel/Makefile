
.DEFAULT_GOAL := all

ROOT := ..
BUILD_DIR ?= $(ROOT)/build-make
DISK_MIB ?= 1024

.PHONY: all image iso check clean help

all: image

# Delegate to the complete project builder.
# The kernel build requires generated userspace and TLS artifacts.
image:
	cd "$(ROOT)" && \
	bash tools/build.sh "$(BUILD_DIR)" "$(DISK_MIB)"

iso: image
	cd "$(ROOT)" && \
	bash tools/build-iso.sh \
		"$(BUILD_DIR)/boot/nullos.img" \
		"$(BUILD_DIR)/NullOS.iso"

check:
	cd "$(ROOT)" && make check

clean:
	rm -rf "$(BUILD_DIR)"

help:
	@echo "NullOS kernel build targets"
	@echo "make -C kernel"
	@echo "make -C kernel image"
	@echo "make -C kernel iso"
	@echo "make -C kernel check"
	@echo "make -C kernel clean"