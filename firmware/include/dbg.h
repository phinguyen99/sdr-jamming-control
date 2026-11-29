#ifndef DBG_H
#define DBG_H

#include <stdint.h>

/* Log debug qua USART3 (PD8/PD9) -> cong COM ao cua ST-Link, 115200 8N1. Chi dung o su kien (blocking). */
void dbg_init(void);
void dbg_printf(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

#endif
