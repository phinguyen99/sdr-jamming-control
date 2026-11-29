#ifndef RS422_H
#define RS422_H

#include <stdint.h>
#include <stddef.h>

/* USART6 (PG14 TX / PG9 RX) + DMA2, RX: DMA vong + ngat IDLE, TX: DMA tu ring buffer */
void     rs422_init(void);
void     rs422_poll(void);                       /* main loop: khoi dong DMA TX, tu phuc hoi RX khi loi */

/* PC -> SDR (chi goi tu main loop) */
size_t   rs422_tx_space(void);
void     rs422_tx_put(uint8_t b);

/* SDR -> PC (nguoi tieu thu o main loop, nguoi san xuat o ngat) */
size_t   rs422_rx_available(void);
size_t   rs422_rx_get(uint8_t *dst, size_t max);
void     rs422_rx_flush(void);
uint32_t rs422_last_rx_ms(void);

extern volatile uint32_t rs422_stat_tx_bytes;
extern volatile uint32_t rs422_stat_rx_bytes;
extern volatile uint32_t rs422_stat_errors;
extern volatile uint32_t rs422_stat_rx_overflow;

#endif
