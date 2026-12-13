#include "mouse.h"
#include "ps2.h"
#include "keys.h"

#define DATA __attribute__((section(".data")))

/* ==================================================
 * MOUSE STATE
 * ================================================== */

static bool ready DATA = false;

static uint8_t device_id DATA = 0;

static uint8_t packet[4]
    DATA = {0};

static unsigned cursor DATA = 0;

/* ==================================================
 * MOUSE CONFIGURATION
 * ================================================== */

static bool rate(uint8_t value)
{
    return ps2_command(true, 0xf3)
        && ps2_command(true, value);
}

bool mouse_prepare(void)
{
    ready = false;
    device_id = 0;
    cursor = 0;

    /* Enable the auxiliary PS/2 port. */

    if (!ps2_write(0x64, 0xa8))
        return false;

    /* Disable reporting and restore defaults. */

    if (!ps2_command(true, 0xf5) ||
        !ps2_command(true, 0xf6)) {

        return false;
    }

    /* Negotiate wheel mode. */

    if (!rate(200) ||
        !rate(100) ||
        !rate(80)) {

        return false;
    }

    /* Identify the mouse. */

    if (!ps2_command(true, 0xf2) ||
        !ps2_read(true, &device_id)) {

        return false;
    }

    /*
     * Device 0: standard PS/2 mouse.
     * Device 3: wheel mouse.
     * Device 4: wheel and extra buttons.
     */

    return device_id == 0
        || device_id == 3
        || device_id == 4;
}

bool mouse_start(void)
{
    cursor = 0;

    ready = ps2_command(true, 0xf4);

    return ready;
}

/* ==================================================
 * DEVICE INFORMATION
 * ================================================== */

bool mouse_available(void)
{
    return ready;
}

bool mouse_has_wheel(void)
{
    return ready &&
        (device_id == 3 || device_id == 4);
}

/* ==================================================
 * PACKET MANAGEMENT
 * ================================================== */

void mouse_reset_packet(void)
{
    cursor = 0;
}

void mouse_receive(uint8_t byte)
{
    if (!ready)
        return;

    /* Synchronize with the packet header. */

    if (!cursor && !(byte & 0x08))
        return;

    packet[cursor++] = byte;

    unsigned length =
        mouse_has_wheel() ? 4 : 3;

    if (cursor < length)
        return;

    cursor = 0;

    /* Standard mice contain no wheel byte. */

    if (length == 3)
        return;

    /* Decode signed wheel movement. */

    int wheel;

    if (device_id == 4) {
        wheel = packet[3] & 0x0f;

        if (wheel & 8)
            wheel -= 16;

    } else {
        wheel = packet[3];

        if (wheel & 128)
            wheel -= 256;
    }

    /* Prevent excessive events in one packet. */

    if (wheel < -8)
        wheel = -8;

    if (wheel > 8)
        wheel = 8;

    /* Send scroll-up events. */

    while (wheel < 0) {
        ps2_enqueue(KEY_SCROLL_UP);
        ++wheel;
    }

    /* Send scroll-down events. */

    while (wheel > 0) {
        ps2_enqueue(KEY_SCROLL_DOWN);
        --wheel;
    }
}