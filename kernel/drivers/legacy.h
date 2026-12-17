#ifndef NULLOS_LEGACY_H
#define NULLOS_LEGACY_H

#include <stdbool.h>
#include <stdint.h>

struct interrupt_frame {
    uint64_t rip;
    uint64_t cs;
    uint64_t flags;
    uint64_t rsp;
    uint64_t ss;
};

/* Programmable interrupt controller. */

bool pic_init(void);
void pic_enable_timer_keyboard(void);

/* Programmable interval timer. */

bool timer_init(void);
uint64_t timer_ticks(void);
void timer_tick_eoi(void);

/* PS/2 keyboard. */

bool keyboard_init(void);
bool keyboard_pop(char *character);

/* CMOS real-time clock. */

struct rtc_time {
    uint8_t hour;
    uint8_t minute;
    uint8_t second;
};

bool rtc_init(void);
bool rtc_read(struct rtc_time *time);
bool rtc_tls12(uint32_t *days,uint32_t *seconds);
#endif
