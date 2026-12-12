#include "legacy.h"
#include "../arch/x86_64/io.h"

static uint8_t cmos(uint8_t index)
{
    outb(0x70, index);

    return inb(0x71);
}

static bool snapshot(
    struct rtc_time *time,
    uint8_t *mode
)
{
    for (unsigned i = 0; i < 100000; ++i) {
        // Wait until the RTC finishes updating.
        if (cmos(0x0a) & 0x80) {
            continue;
        }

        time->second = cmos(0);
        time->minute = cmos(2);
        time->hour = cmos(4);

        *mode = cmos(0x0b);

        if (!(cmos(0x0a) & 0x80)) {
            return true;
        }
    }

    return false;
}

static uint8_t binary(uint8_t value)
{
    return (value >> 4) * 10 + (value & 15);
}

bool rtc_read(struct rtc_time *time)
{
    struct rtc_time first;
    struct rtc_time second;

    uint8_t mode_a;
    uint8_t mode_b;

    for (unsigned i = 0; i < 8; ++i) {
        if (!snapshot(&first, &mode_a)
            || !snapshot(&second, &mode_b)) {
            return false;
        }

        // Require two consistent clock readings.
        if (first.hour != second.hour
            || first.minute != second.minute
            || first.second != second.second
            || mode_a != mode_b) {
            continue;
        }

        bool pm = (first.hour & 0x80) != 0;

        first.hour &= 0x7f;

        // Convert BCD values when required.
        if (!(mode_a & 4)) {
            first.hour = binary(first.hour);
            first.minute = binary(first.minute);
            first.second = binary(first.second);
        }

        // Convert 12-hour time into 24-hour time.
        if (!(mode_a & 2)) {
            first.hour = (first.hour % 12)
                + (pm ? 12 : 0);
        }

        if (first.hour >= 24
            || first.minute >= 60
            || first.second >= 60) {
            return false;
        }

        *time = first;

        return true;
    }

    return false;
}

bool rtc_init(void)
{
    struct rtc_time time;

    return rtc_read(&time);
}