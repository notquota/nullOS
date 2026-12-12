ENTRY(stage2_entry)

SECTIONS
{
    . = 0x8000;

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
        "Stage two BSS requires initialization")

    ASSERT(. <= 0xc000,
        "Stage two exceeds 32 sectors")

    /DISCARD/ : {
        *(.eh_frame*)
        *(.note*)
        *(.comment*)
    }
}