/*
 * config.h - cau hinh Gateway Ethernet <-> RS422 (NUCLEO-F767ZI)
 *
 * So do chan (theo thiet ke):
 *   USART6  TX = PG14 (Zio D1)   RX = PG9 (Zio D0)   -> mo dun RS422 MAX490
 *   PC9  = Chuyen mach RF
 *   PC11 = Nguon PA 1
 *   PC10 = Nguon PA 2
 *   (dau ra push-pull, muc cao = 3.3V; PC1/PC4/PC5 la ETH RMII, KHONG dung lam GPIO)
 *   Debug log   = USART3 PD8/PD9 -> ST-Link VCP (cong COM ao tren may tinh)
 */
#ifndef CONFIG_H
#define CONFIG_H

#include "stm32f7xx_hal.h"

/* ---- Mang ---- */
#define CFG_IP_ADDR       192, 168, 50, 2
#define CFG_IP_MASK       255, 255, 255, 0
#define CFG_IP_GW         192, 168, 50, 1
#define CFG_TCP_PORT      5000

/* ---- RS422 (USART6) ---- */
#define CFG_RS422_BAUD    115200U
/* 1 = hoan doi TX/RX ngay trong USART6 (bit CR2.SWAP): TX ra o PG9, RX vao o PG14.
 * Dung khi day TTL dau cheo (PG9 -> chan "TXD" cua MAX490, PG14 -> chan "RXD"). 0 = mac dinh (TX=PG14, RX=PG9). */
#define CFG_RS422_SWAP_PINS 1

/* ---- GPIO dieu khien ---- */
#define CTRL_GPIO_PORT    GPIOC      /* ca 3 chan cung 1 port (Early_Gpio_Safe cau hinh chung) */
#define CTRL_GPIO_CLK_EN() (RCC->AHB1ENR |= RCC_AHB1ENR_GPIOCEN)
#define RF_SW_PORT        CTRL_GPIO_PORT
#define RF_SW_PIN         GPIO_PIN_9
#define PA1_PORT          CTRL_GPIO_PORT
#define PA1_PIN           GPIO_PIN_11
#define PA2_PORT          CTRL_GPIO_PORT
#define PA2_PIN           GPIO_PIN_10

/* ---- Giao thuc goi dieu khien GPIO ----
 * [0xAA 0x55][CMD][LEN][VALUE...][XOR]
 *   XOR = CMD ^ LEN ^ VALUE[0] ^ ... (KHONG gom 2 byte header)
 */
#define GW_HDR0           0xAA
#define GW_HDR1           0x55
#define GW_CMD_SWITCH_RF  0x10
#define GW_CMD_PA1        0x20
#define GW_CMD_PA2        0x21
#define GW_CMD_READ_STATE 0x30
#define GW_CMD_PING       0x31     /* mo rong: tra ve phien ban firmware (kiem tra ket noi) */
#define GW_ERR_FLAG       0x80     /* CMD | 0x80 = goi loi */
#define GW_ERR_CHECKSUM   0x01
#define GW_ERR_LEN_VALUE  0x02
#define GW_ERR_UNKNOWN    0x03

/* ---- Khung SDR (module gay nhieu): 7E 55 mod cmd lenH lenL data.. crcL crcH 55 7E ---- */
#define SDR_HDR0          0x7E
#define SDR_HDR1          0x55

/* ---- An toan ---- */
#define CFG_FW_VERSION    0x0100   /* v1.0 */
#define CFG_PARSER_TIMEOUT_MS   300    /* goi GPIO do dang bi dut -> bo */
#define CFG_SDR_FRAME_TIMEOUT_MS 1500  /* khung SDR do dang bi dut -> ve IDLE */
#define CFG_IWDG_ENABLE   1            /* watchdog ~1s; reset => PA1/PA2 (PC11/PC10) ve LOW */

#endif
