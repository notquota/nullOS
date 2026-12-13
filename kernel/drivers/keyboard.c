#include "legacy.h"
#include "keys.h"
#include "ps2.h"
#include "mouse.h"

#include "../arch/x86_64/io.h"
#include "../arch/x86_64/tables.h"

#define DATA __attribute__((section(".data")))

/* ==================================================
 * INPUT STATE
 * ================================================== */

static volatile char queue[128]
    DATA = {0};

static volatile unsigned head DATA = 0;
static volatile unsigned tail DATA = 0;

static unsigned ctrls DATA = 0;
static unsigned shifts DATA = 0;
static unsigned skip DATA = 0;

static bool extended DATA = false;

/* ==================================================
 * KEYBOARD MAP
 * ================================================== */

static const char normal[128] = {
    [2] = '1',
    [3] = '2',
    [4] = '3',
    [5] = '4',
    [6] = '5',
    [7] = '6',
    [8] = '7',
    [9] = '8',
    [10] = '9',
    [11] = '0',
    [12] = '-',
    [13] = '=',

    [14] = '\b',

    [16] = 'q',
    [17] = 'w',
    [18] = 'e',
    [19] = 'r',
    [20] = 't',
    [21] = 'y',
    [22] = 'u',
    [23] = 'i',
    [24] = 'o',
    [25] = 'p',
    [26] = '[',
    [27] = ']',

    [28] = '\n',

    [30] = 'a',
    [31] = 's',
    [32] = 'd',
    [33] = 'f',
    [34] = 'g',
    [35] = 'h',
    [36] = 'j',
    [37] = 'k',
    [38] = 'l',
    [39] = ';',
    [40] = '\'',
    [41] = '`',

    [43] = '\\',
    [44] = 'z',
    [45] = 'x',
    [46] = 'c',
    [47] = 'v',
    [48] = 'b',
    [49] = 'n',
    [50] = 'm',
    [51] = ',',
    [52] = '.',
    [53] = '/',

    [57] = ' '
};

static const char shifted[128] = {
    [2] = '!',
    [3] = '@',
    [4] = '#',
    [5] = '$',
    [6] = '%',
    [7] = '^',
    [8] = '&',
    [9] = '*',
    [10] = '(',
    [11] = ')',
    [12] = '_',
    [13] = '+',

    [26] = '{',
    [27] = '}',
    [39] = ':',
    [40] = '"',
    [41] = '~',
    [43] = '|',
    [51] = '<',
    [52] = '>',
    [53] = '?'
};

/* ==================================================
 * INPUT QUEUE
 * ================================================== */

void ps2_enqueue(char event)
{
    unsigned next =
        (head + 1) % sizeof(queue);

    if (!event || next == tail)
        return;

    queue[head] = event;
    head = next;
}

bool keyboard_pop(char *character)
{
    if (!character || head == tail)
        return false;

    *character = queue[tail];

    tail = (tail + 1) % sizeof(queue);

    return true;
}

/* ==================================================
 * KEYBOARD SCANCODE DECODER
 * ================================================== */

static void decode(uint8_t code)
{
    if (skip) {
        --skip;
        return;
    }

    if (code == 0xe1) {
        extended = false;
        skip = 5;
        return;
    }

    if (code == 0xe0) {
        extended = true;
        return;
    }

    bool was_extended = extended;
    extended = false;

    unsigned key = code & 0x7f;

    bool released =
        (code & 0x80) != 0;

    if(key==0x1d){
        unsigned mask=was_extended?2u:1u;
        if(released) ctrls&=~mask;
        else ctrls|=mask;
        return;
    }

    /* Shift keys */

    if (!was_extended &&
        (key == 0x2a || key == 0x36)) {

        unsigned bit =
            key == 0x2a ? 1u : 2u;

        if (released)
            shifts &= ~bit;
        else
            shifts |= bit;

        return;
    }

    if (released)
        return;

    /* Page Up, F5 and Shift + Up */

    if (key == 0x49 ||
        (!was_extended && key == 0x3f) ||
        (was_extended && shifts &&
         key == 0x48)) {

        ps2_enqueue(KEY_PAGE_UP);
        return;
    }

    /* Page Down, F6 and Shift + Down */

    if (key == 0x51 ||
        (!was_extended && key == 0x40) ||
        (was_extended && shifts &&
         key == 0x50)) {

        ps2_enqueue(KEY_PAGE_DOWN);
        return;
    }

    if (was_extended) {
        switch(key){
        case 0x48: ps2_enqueue(KEY_UP);break;
        case 0x50: ps2_enqueue(KEY_DOWN);break;
        case 0x4b: ps2_enqueue(KEY_LEFT);break;
        case 0x4d: ps2_enqueue(KEY_RIGHT);break;
        case 0x47: ps2_enqueue(KEY_HOME);break;
        case 0x4f: ps2_enqueue(KEY_END);break;
        case 0x53: ps2_enqueue(KEY_DEL);break;
        case 0x1c: ps2_enqueue('\n');break;
        }
        return;
    }
    if(key==1){ps2_enqueue(27);return;}
    if(key==15){ps2_enqueue('\t');return;}
    if(ctrls){
        char ch=normal[key];
        if(ch=='c') ps2_enqueue(KEY_CANCEL);
        else if(ch=='x'||ch=='o'||ch=='s'||ch=='w'||ch=='k'||ch=='u'||ch=='z')
            ps2_enqueue((char)(ch-'a'+1));
        return;
    }

    char character = normal[key];

    if (shifts) {
        if (character >= 'a' &&
            character <= 'z') {

            character -= 'a' - 'A';

        } else if (shifted[key]) {
            character = shifted[key];
        }
    }

    ps2_enqueue(character);
}

/* ==================================================
 * SHARED PS/2 INPUT DISPATCHER
 * ================================================== */

static void dispatch_input(void)
{
    for (unsigned i = 0; i < 32; ++i) {
        uint8_t status = inb(0x64);

        if (!(status & 1))
            break;

        uint8_t data = inb(0x60);

        /* Parity or timeout error. */

        if (status & 0xc0) {
            if (status & 0x20) {
                mouse_reset_packet();
            } else {
                extended = false;
                skip = 0;
                shifts = ctrls = 0;
            }

            continue;
        }

        /* Route auxiliary input to mouse. */

        if (status & 0x20)
            mouse_receive(data);
        else
            decode(data);
    }
}

/* ==================================================
 * INTERRUPT HANDLERS
 * ================================================== */

__attribute__((interrupt))
static void keyboard_interrupt(
    struct interrupt_frame *frame
)
{
    (void)frame;

    dispatch_input();

    outb(0x20, 0x20);
}

__attribute__((interrupt))
static void mouse_interrupt(
    struct interrupt_frame *frame
)
{
    (void)frame;

    dispatch_input();

    /* Acknowledge slave and master PIC. */

    outb(0xa0, 0x20);
    outb(0x20, 0x20);
}

/* ==================================================
 * PS/2 CONTROLLER COMMUNICATION
 * ================================================== */

bool ps2_write(
    uint16_t port,
    uint8_t value
)
{
    for (unsigned i = 0;
         i < 100000;
         ++i) {

        if (!(inb(0x64) & 2)) {
            outb(port, value);
            return true;
        }
    }

    return false;
}

bool ps2_read(
    bool auxiliary,
    uint8_t *value
)
{
    for (unsigned i = 0;
         i < 100000;
         ++i) {

        uint8_t status = inb(0x64);

        if (!(status & 1))
            continue;

        uint8_t data = inb(0x60);

        bool source_is_mouse =
            (status & 0x20) != 0;

        if (!(status & 0xc0) &&
            source_is_mouse == auxiliary) {

            *value = data;
            return true;
        }
    }

    return false;
}

bool ps2_command(
    bool auxiliary,
    uint8_t command
)
{
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t reply;

        /* Route the next command to the mouse. */

        if (auxiliary &&
            !ps2_write(0x64, 0xd4)) {

            return false;
        }

        if (!ps2_write(0x60, command) ||
            !ps2_read(auxiliary, &reply)) {

            return false;
        }

        /* Acknowledged. */

        if (reply == 0xfa)
            return true;

        /* Resend requested. */

        if (reply != 0xfe)
            return false;
    }

    return false;
}

static bool write_config(uint8_t config)
{
    return ps2_write(0x64, 0x60)
        && ps2_write(0x60, config);
}

/* ==================================================
 * INPUT INITIALIZATION
 * ================================================== */

bool keyboard_init(void)
{
    uint8_t config;

    head = 0;
    tail = 0;
    shifts = ctrls = 0;
    skip = 0;
    extended = false;

    idt_set_handler(
        0x21,
        (uintptr_t)keyboard_interrupt
    );

    idt_set_handler(
        0x2c,
        (uintptr_t)mouse_interrupt
    );

    /* Disable both PS/2 ports. */

    if (!ps2_write(0x64, 0xad) ||
        !ps2_write(0x64, 0xa7)) {

        return false;
    }

    /* Flush stale controller data. */

    for (unsigned i = 0;
         i < 64 && (inb(0x64) & 1);
         ++i) {

        (void)inb(0x60);
    }

    /* Read controller configuration. */

    if (!ps2_write(0x64, 0x20) ||
        !ps2_read(false, &config)) {

        return false;
    }

    config = (config | 0x70) & ~0x03;

    if (!write_config(config) ||
        !ps2_write(0x64, 0xae) ||
        !ps2_command(false, 0xf5) ||
        !ps2_command(false, 0xf0) ||
        !ps2_command(false, 2)) {

        return false;
    }

    /* Mouse initialization is optional. */

    bool mouse = mouse_prepare();

    if (!mouse)
        (void)ps2_write(0x64, 0xa7);

    /* Enable keyboard scanning. */

    if (!ps2_command(false, 0xf4))
        return false;

    /* Enable mouse reporting if available. */

    if (mouse && !mouse_start()) {
        mouse = false;

        (void)ps2_write(0x64, 0xa7);
    }

    config = (config | 0x41) & ~0x10;

    if (mouse) {
        config = (config | 0x02) & ~0x20;
    } else {
        config = (config | 0x20) & ~0x02;
    }

    return write_config(config);
}