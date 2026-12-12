#include "legacy.h"
#include "keys.h"
#include "../arch/x86_64/io.h"
#include "../arch/x86_64/tables.h"

static volatile char queue[64]
    __attribute__((section(".data"))) = {0};

static volatile unsigned head
    __attribute__((section(".data"))) = 0;

static volatile unsigned tail
    __attribute__((section(".data"))) = 0;

static unsigned shifts
    __attribute__((section(".data"))) = 0;

static bool extended
    __attribute__((section(".data"))) = false;

static unsigned skip
    __attribute__((section(".data"))) = 0;

static const char normal[128] = {
    [2]='1', [3]='2', [4]='3', [5]='4',
    [6]='5', [7]='6', [8]='7', [9]='8',
    [10]='9', [11]='0', [12]='-', [13]='=',

    [14]='\b',

    [16]='q', [17]='w', [18]='e', [19]='r',
    [20]='t', [21]='y', [22]='u', [23]='i',
    [24]='o', [25]='p', [26]='[', [27]=']',

    [28]='\n',

    [30]='a', [31]='s', [32]='d', [33]='f',
    [34]='g', [35]='h', [36]='j', [37]='k',
    [38]='l', [39]=';', [40]='\'', [41]='`',

    [43]='\\', [44]='z', [45]='x', [46]='c',
    [47]='v', [48]='b', [49]='n', [50]='m',
    [51]=',', [52]='.', [53]='/', [57]=' '
};

static const char shifted[128] = {
    [2]='!', [3]='@', [4]='#', [5]='$',
    [6]='%', [7]='^', [8]='&', [9]='*',
    [10]='(', [11]=')', [12]='_', [13]='+',

    [26]='{', [27]='}', [39]=':', [40]='"',
    [41]='~', [43]='|', [51]='<', [52]='>',
    [53]='?'
};

static void enqueue(char c)
{
    unsigned next = (head + 1) % sizeof(queue);

    if (c && next != tail) {
        queue[head] = c;
        head = next;
    }
}

static void decode(uint8_t code)
{
    if (skip) {
        --skip;
        return;
    }

    if (code == 0xe0) {
        extended = true;
        return;
    }

    if (extended) {
        extended = false;

        if (code == 0x49)
            enqueue(KEY_PAGE_UP);

        if (code == 0x51)
            enqueue(KEY_PAGE_DOWN);

        return;
    }

    if (code == 0xe1) {
        skip = 5;
        return;
    }

    unsigned key = code & 0x7f;

    if (key == 0x2a || key == 0x36) {
        unsigned bit = key == 0x2a ? 1 : 2;

        if (code & 0x80) {
            shifts &= ~bit;
        } else {
            shifts |= bit;
        }

        return;
    }

    if (code & 0x80) {
        return;
    }

    char c = normal[key];

    if (shifts) {
        if (c >= 'a' && c <= 'z') {
            c -= 'a' - 'A';
        } else if (shifted[key]) {
            c = shifted[key];
        }
    }

    unsigned next = (head + 1) % sizeof(queue);

    if (c && next != tail) {
        queue[head] = c;
        head = next;
    }
}

__attribute__((interrupt))
static void keyboard_interrupt(
    struct interrupt_frame *frame
)
{
    (void)frame;

    uint8_t status = inb(0x64);

    if (status & 1) {
        uint8_t code = inb(0x60);

        if (!(status & 0xe0)) {
            decode(code);
        }
    }

    outb(0x20, 0x20);
}

static bool send(uint16_t port, uint8_t value)
{
    for (unsigned i = 0; i < 100000; ++i) {
        if (!(inb(0x64) & 2)) {
            outb(port, value);

            return true;
        }
    }

    return false;
}

static bool receive(uint8_t *value)
{
    for (unsigned i = 0; i < 100000; ++i) {
        uint8_t status = inb(0x64);

        if (status & 1) {
            uint8_t data = inb(0x60);

            if (!(status & 0xe0)) {
                *value = data;

                return true;
            }
        }
    }

    return false;
}

static bool keyboard_command(uint8_t command)
{
    uint8_t reply;

    for (unsigned i = 0; i < 3; ++i) {
        if (!send(0x60, command)
            || !receive(&reply)) {
            return false;
        }

        if (reply == 0xfa) {
            return true;
        }

        if (reply != 0xfe) {
            return false;
        }
    }

    return false;
}

bool keyboard_init(void)
{
    uint8_t config;

    head = tail = shifts = skip = 0;
    extended = false;

    idt_set_handler(
        0x21,
        (uintptr_t)keyboard_interrupt
    );

    if (!send(0x64, 0xad)
        || !send(0x64, 0xa7)) {
        return false;
    }

    for (unsigned i = 0;
         i < 64 && (inb(0x64) & 1);
         ++i) {

        (void)inb(0x60);
    }

    if (!send(0x64, 0x20)
        || !receive(&config)) {
        return false;
    }

    config = (config | 0x60) & ~0x03;

    if (!send(0x64, 0x60)
        || !send(0x60, config)
        || !send(0x64, 0xae)) {
        return false;
    }

    if (!keyboard_command(0xf5)
        || !keyboard_command(0xf0)
        || !keyboard_command(2)
        || !keyboard_command(0xf4)) {
        return false;
    }

    config = (config | 1) & ~0x10;

    return send(0x64, 0x60)
        && send(0x60, config);
}

bool keyboard_pop(char *character)
{
    if (head == tail) {
        return false;
    }

    *character = queue[tail];

    tail = (tail + 1) % sizeof(queue);

    return true;
}