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
/* X.509 epoch is Jan 1 of year zero. Configure the VM RTC as UTC. */
bool rtc_tls12(uint32_t *days,uint32_t *seconds)
{
    static const uint8_t months[]={31,28,31,30,31,30,31,31,30,31,30,31};
    for(unsigned i=0;i<5;i++){
        struct rtc_time a,b;
        if(!rtc_read(&a)) continue;
        uint8_t d=cmos(7),m=cmos(8),y=cmos(9),mode=cmos(11);
        if(!rtc_read(&b) || a.hour!=b.hour || a.minute!=b.minute || a.second!=b.second) continue;
        if(!(mode&4)){d=binary(d);m=binary(m);y=binary(y);}
        if(y<24 || y>99 || !m || m>12 || !d || d>months[m-1]+(m==2 && y%4==0))return false;
        unsigned total=730485u+365u*y+(y+3)/4; /* complete years 0..1999, then 2000.. */
        for(unsigned j=1;j<m;j++) total+=months[j-1]+(j==2 && y%4==0);
        *days=total+d-1;*seconds=a.hour*3600u+a.minute*60u+a.second;
        return true;
    }
    return false;
}
