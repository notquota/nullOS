ENTRY(kernel_entry)

SECTIONS
{
    . = 0x200000;

    .text : {
        KEEP(*(.text.entry))
        *(.text .text.*)
    }

    .rodata : {
        *(.rodata .rodata.*)
    }

    .data : {
        *(.data .data.*)
    }

    .bss : {
        *(.bss .bss.*)
        *(COMMON)
    }

    ASSERT(SIZEOF(.bss) == 0,
        "Kernel BSS requires initialization")

    ASSERT(kernel_entry == 0x200000,
        "Unexpected kernel entry")

    ASSERT(. <= 0x31ffe00,
        "Kernel exceeds reserved slot")

    /DISCARD/ : {
        *(.eh_frame*)
        *(.note*)
        *(.comment*)
    }
}