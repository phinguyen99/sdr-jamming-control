/*
 * rs422.c - cau RS422 qua USART6 (PG14 TX, PG9 RX), 115200 8N1.
 *   RX : DMA2 Stream1 Ch5, che do vong, HAL_UARTEx_ReceiveToIdle_DMA -> su kien HT/TC/IDLE
 *        -> chep vao ring SPSC (ngat -> main).
 *   TX : DMA2 Stream6 Ch5, gui tung khoi lien tuc tu ring TX (nam o .ethram, DMA doc truc tiep).
 */
#include "rs422.h"
#include "config.h"
#include "dbg.h"
#include <string.h>

#define RX_DMA_SIZE   1024U
#define RX_RING_SIZE  4096U      /* luy thua cua 2 */
#define TX_RING_SIZE  4096U      /* luy thua cua 2 */

UART_HandleTypeDef huart6;
DMA_HandleTypeDef  hdma_usart6_rx;
DMA_HandleTypeDef  hdma_usart6_tx;

static uint8_t rx_dma_buf[RX_DMA_SIZE] __attribute__((section(".ethram"), aligned(32)));
static uint8_t tx_ring[TX_RING_SIZE]   __attribute__((section(".ethram"), aligned(32)));
static uint8_t rx_ring[RX_RING_SIZE];

static volatile uint32_t rx_head, rx_tail;     /* head: ngat, tail: main */
static volatile uint32_t tx_head, tx_tail;     /* head: main, tail: ngat TX-complete */
static volatile uint32_t tx_inflight;          /* so byte dang duoc DMA gui (0 = ranh) */
static uint16_t rx_last_pos;
static volatile uint32_t last_rx_ms;

volatile uint32_t rs422_stat_tx_bytes, rs422_stat_rx_bytes, rs422_stat_errors, rs422_stat_rx_overflow;

static void start_rx(void)
{
  rx_last_pos = 0;
  if (HAL_UARTEx_ReceiveToIdle_DMA(&huart6, rx_dma_buf, RX_DMA_SIZE) != HAL_OK) {
    rs422_stat_errors++;
  }
}

void rs422_init(void)
{
  huart6.Instance = USART6;
  huart6.Init.BaudRate = CFG_RS422_BAUD;
  huart6.Init.WordLength = UART_WORDLENGTH_8B;
  huart6.Init.StopBits = UART_STOPBITS_1;
  huart6.Init.Parity = UART_PARITY_NONE;
  huart6.Init.Mode = UART_MODE_TX_RX;
  huart6.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart6.Init.OverSampling = UART_OVERSAMPLING_16;
  /* Tat bao loi overrun de DMA RX khong bi dung giua chung */
  huart6.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_RXOVERRUNDISABLE_INIT;
  huart6.AdvancedInit.OverrunDisable = UART_ADVFEATURE_OVERRUN_DISABLE;
#if CFG_RS422_SWAP_PINS
  huart6.AdvancedInit.AdvFeatureInit |= UART_ADVFEATURE_SWAP_INIT;      /* TX <-> RX: TX ra PG9, RX vao PG14 */
  huart6.AdvancedInit.Swap = UART_ADVFEATURE_SWAP_ENABLE;
#endif
  if (HAL_UART_Init(&huart6) != HAL_OK) { dbg_printf("RS422: HAL_UART_Init LOI\r\n"); return; }
  start_rx();
}

/* ---- MSP cho USART6 + USART3 (debug) ---- */
void HAL_UART_MspInit(UART_HandleTypeDef *huart)
{
  GPIO_InitTypeDef g = {0};
  if (huart->Instance == USART6) {
    __HAL_RCC_USART6_CLK_ENABLE();
    __HAL_RCC_GPIOG_CLK_ENABLE();
    __HAL_RCC_DMA2_CLK_ENABLE();

    g.Pin = GPIO_PIN_14 | GPIO_PIN_9;      /* PG14 = TX, PG9 = RX */
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = GPIO_PULLUP;
    g.Speed = GPIO_SPEED_FREQ_HIGH;
    g.Alternate = GPIO_AF8_USART6;
    HAL_GPIO_Init(GPIOG, &g);

    hdma_usart6_rx.Instance = DMA2_Stream1;
    hdma_usart6_rx.Init.Channel = DMA_CHANNEL_5;
    hdma_usart6_rx.Init.Direction = DMA_PERIPH_TO_MEMORY;
    hdma_usart6_rx.Init.PeriphInc = DMA_PINC_DISABLE;
    hdma_usart6_rx.Init.MemInc = DMA_MINC_ENABLE;
    hdma_usart6_rx.Init.PeriphDataAlignment = DMA_PDATAALIGN_BYTE;
    hdma_usart6_rx.Init.MemDataAlignment = DMA_MDATAALIGN_BYTE;
    hdma_usart6_rx.Init.Mode = DMA_CIRCULAR;
    hdma_usart6_rx.Init.Priority = DMA_PRIORITY_HIGH;
    hdma_usart6_rx.Init.FIFOMode = DMA_FIFOMODE_DISABLE;
    HAL_DMA_Init(&hdma_usart6_rx);
    __HAL_LINKDMA(huart, hdmarx, hdma_usart6_rx);

    hdma_usart6_tx.Instance = DMA2_Stream6;
    hdma_usart6_tx.Init.Channel = DMA_CHANNEL_5;
    hdma_usart6_tx.Init.Direction = DMA_MEMORY_TO_PERIPH;
    hdma_usart6_tx.Init.PeriphInc = DMA_PINC_DISABLE;
    hdma_usart6_tx.Init.MemInc = DMA_MINC_ENABLE;
    hdma_usart6_tx.Init.PeriphDataAlignment = DMA_PDATAALIGN_BYTE;
    hdma_usart6_tx.Init.MemDataAlignment = DMA_MDATAALIGN_BYTE;
    hdma_usart6_tx.Init.Mode = DMA_NORMAL;
    hdma_usart6_tx.Init.Priority = DMA_PRIORITY_MEDIUM;
    hdma_usart6_tx.Init.FIFOMode = DMA_FIFOMODE_DISABLE;
    HAL_DMA_Init(&hdma_usart6_tx);
    __HAL_LINKDMA(huart, hdmatx, hdma_usart6_tx);

    HAL_NVIC_SetPriority(DMA2_Stream1_IRQn, 6, 0);  HAL_NVIC_EnableIRQ(DMA2_Stream1_IRQn);
    HAL_NVIC_SetPriority(DMA2_Stream6_IRQn, 6, 0);  HAL_NVIC_EnableIRQ(DMA2_Stream6_IRQn);
    HAL_NVIC_SetPriority(USART6_IRQn, 6, 0);        HAL_NVIC_EnableIRQ(USART6_IRQn);
  } else if (huart->Instance == USART3) {
    __HAL_RCC_USART3_CLK_ENABLE();
    __HAL_RCC_GPIOD_CLK_ENABLE();
    g.Pin = GPIO_PIN_8 | GPIO_PIN_9;       /* PD8 TX, PD9 RX -> ST-Link VCP */
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = GPIO_PULLUP;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    g.Alternate = GPIO_AF7_USART3;
    HAL_GPIO_Init(GPIOD, &g);
  }
}

void USART6_IRQHandler(void)          { HAL_UART_IRQHandler(&huart6); }
void DMA2_Stream1_IRQHandler(void)    { HAL_DMA_IRQHandler(&hdma_usart6_rx); }
void DMA2_Stream6_IRQHandler(void)    { HAL_DMA_IRQHandler(&hdma_usart6_tx); }

/* ---- RX: chep vung moi tu buffer DMA vao ring ---- */
static void rx_push(const uint8_t *src, uint32_t n)
{
  while (n--) {
    uint32_t next = (rx_head + 1U) & (RX_RING_SIZE - 1U);
    if (next == rx_tail) { rs422_stat_rx_overflow++; return; }
    rx_ring[rx_head] = *src++;
    rx_head = next;
    rs422_stat_rx_bytes++;
  }
}

void HAL_UARTEx_RxEventCallback(UART_HandleTypeDef *huart, uint16_t Size)
{
  (void)Size;   /* KHONG tin tham so Size: HAL co the bao su kien gia (vd Size=1024 luc khoi dong, chua co byte nao).
                   Vi tri ghi that cua DMA = RX_DMA_SIZE - NDTR. */
  if (huart->Instance != USART6) return;
  uint16_t pos = (uint16_t)(RX_DMA_SIZE - __HAL_DMA_GET_COUNTER(&hdma_usart6_rx));
  if (pos >= RX_DMA_SIZE) pos = 0;
  if (pos != rx_last_pos) {
    if (pos > rx_last_pos) {
      rx_push(&rx_dma_buf[rx_last_pos], pos - rx_last_pos);
    } else {                       /* vong qua cuoi buffer */
      rx_push(&rx_dma_buf[rx_last_pos], RX_DMA_SIZE - rx_last_pos);
      if (pos > 0) rx_push(&rx_dma_buf[0], pos);
    }
    rx_last_pos = (pos >= RX_DMA_SIZE) ? 0 : pos;
  }
  last_rx_ms = HAL_GetTick();
}

void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart)
{
  if (huart->Instance == USART6) rs422_stat_errors++;
}

void HAL_UART_TxCpltCallback(UART_HandleTypeDef *huart)
{
  if (huart->Instance != USART6) return;
  tx_tail = (tx_tail + tx_inflight) & (TX_RING_SIZE - 1U);
  rs422_stat_tx_bytes += tx_inflight;
  tx_inflight = 0;
}

/* ---- API ---- */
size_t rs422_tx_space(void)
{
  return (tx_tail - tx_head - 1U) & (TX_RING_SIZE - 1U);
}

void rs422_tx_put(uint8_t b)
{
  uint32_t next = (tx_head + 1U) & (TX_RING_SIZE - 1U);
  if (next == tx_tail) return;               /* day: bo (da kiem tra rs422_tx_space truoc) */
  tx_ring[tx_head] = b;
  tx_head = next;
}

void rs422_poll(void)
{
  /* Tu phuc hoi RX neu HAL da dung nhan vi loi */
  if (huart6.RxState == HAL_UART_STATE_READY) start_rx();

  /* Khoi dong DMA TX neu ranh va co du lieu (gui khoi lien tuc, toi cuoi ring) */
  if (tx_inflight == 0 && huart6.gState == HAL_UART_STATE_READY) {
    uint32_t head = tx_head, tail = tx_tail;
    if (head != tail) {
      uint32_t n = (head > tail) ? (head - tail) : (TX_RING_SIZE - tail);
      tx_inflight = n;
      if (HAL_UART_Transmit_DMA(&huart6, &tx_ring[tail], (uint16_t)n) != HAL_OK) {
        tx_inflight = 0;
        rs422_stat_errors++;
      }
    }
  }
}

size_t rs422_rx_available(void)
{
  return (rx_head - rx_tail) & (RX_RING_SIZE - 1U);
}

size_t rs422_rx_get(uint8_t *dst, size_t max)
{
  size_t n = 0;
  while (n < max && rx_tail != rx_head) {
    dst[n++] = rx_ring[rx_tail];
    rx_tail = (rx_tail + 1U) & (RX_RING_SIZE - 1U);
  }
  return n;
}

void rs422_rx_flush(void) { rx_tail = rx_head; }
uint32_t rs422_last_rx_ms(void) { return last_rx_ms; }
