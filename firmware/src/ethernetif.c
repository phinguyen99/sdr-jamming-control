/*
 * ethernetif.c - netif lwIP (NO_SYS, raw API) cho ETH MAC cua STM32F767 + PHY LAN8742 (RMII)
 * Dua tren mau ethernetif cua STM32CubeF7, bo RTOS, tu viet phan PHY (khong can driver lan8742).
 *
 * Bo dem DMA (descriptor, RX pool, heap lwIP) nam o .ethram - vung MPU non-cacheable.
 */
#include "stm32f7xx_hal.h"
#include "lwip/timeouts.h"
#include "lwip/pbuf.h"
#include "lwip/stats.h"
#include "netif/ethernet.h"
#include "netif/etharp.h"
#include "ethernetif.h"
#include "dbg.h"
#include <string.h>
#include <stddef.h>

#define IFNAME0 'e'
#define IFNAME1 'n'
#define ETH_RX_BUFFER_CNT   12
#define ETH_PHY_MAX_ADDR    31

/* ---- Bo nho DMA (khong cache) ---- */
static ETH_DMADescTypeDef DMARxDscrTab[ETH_RX_DESC_CNT] __attribute__((section(".RxDescripSection"), aligned(32)));
static ETH_DMADescTypeDef DMATxDscrTab[ETH_TX_DESC_CNT] __attribute__((section(".TxDescripSection"), aligned(32)));

unsigned char lwip_heap_mem[MEM_SIZE] __attribute__((section(".ethram"), aligned(32)));

typedef struct {
  struct pbuf_custom pbuf_custom;
  uint8_t buff[(ETH_RX_BUF_SIZE + 31) & ~31U] __attribute__((aligned(32)));
} RxBuff_t;

static RxBuff_t rx_pool[ETH_RX_BUFFER_CNT] __attribute__((section(".ethram"), aligned(32)));
static uint32_t rx_pool_used;          /* bitmask */

static ETH_HandleTypeDef heth;
static ETH_TxPacketConfig TxConfig;
static uint8_t macaddr[6];
static uint32_t phy_addr;
static volatile uint8_t tx_done_flag;
static uint8_t link_up;
static uint32_t link_speed;

/* ---- PHY (LAN8742A) ---- */
#define LAN_BCR   0
#define LAN_BSR   1
#define LAN_ID1   2
#define LAN_ID2   3
#define LAN_SCSR  31
#define PHY_BCR_RESET   (1U << 15)
#define PHY_BCR_ANEN    (1U << 12)
#define PHY_BCR_ANRST   (1U << 9)
#define PHY_BSR_LINK    (1U << 2)

static int phy_read(uint32_t reg, uint32_t *v)  { return HAL_ETH_ReadPHYRegister(&heth, phy_addr, reg, v)  == HAL_OK ? 0 : -1; }
static int phy_write(uint32_t reg, uint32_t v)  { return HAL_ETH_WritePHYRegister(&heth, phy_addr, reg, v) == HAL_OK ? 0 : -1; }

static int phy_init(void)
{
  uint32_t id1 = 0, id2 = 0, v = 0, t0;
  int found = 0;
  for (phy_addr = 0; phy_addr <= ETH_PHY_MAX_ADDR; phy_addr++) {
    if (phy_read(LAN_ID1, &id1) == 0 && phy_read(LAN_ID2, &id2) == 0 &&
        id1 == 0x0007 && (id2 & 0xFFF0) == 0xC130) { found = 1; break; }
  }
  if (!found) { dbg_printf("PHY: khong thay LAN8742\r\n"); return -1; }
  dbg_printf("PHY: LAN8742 addr=%lu id=%04lX/%04lX\r\n", (unsigned long)phy_addr, (unsigned long)id1, (unsigned long)id2);

  phy_write(LAN_BCR, PHY_BCR_RESET);
  t0 = HAL_GetTick();
  do {
    if (phy_read(LAN_BCR, &v) != 0) return -1;
    if (!(v & PHY_BCR_RESET)) break;
  } while (HAL_GetTick() - t0 < 500);
  phy_write(LAN_BCR, PHY_BCR_ANEN | PHY_BCR_ANRST);   /* auto-negotiation */
  return 0;
}

/* Tra ve toc do Mbps (0 = mat link) va duplex qua con tro */
static uint32_t phy_link_state(uint32_t *full_duplex)
{
  uint32_t bsr = 0, scsr = 0;
  /* BSR can doc 2 lan (latched-low) */
  if (phy_read(LAN_BSR, &bsr) != 0 || phy_read(LAN_BSR, &bsr) != 0) return 0;
  if (!(bsr & PHY_BSR_LINK)) return 0;
  if (phy_read(LAN_SCSR, &scsr) != 0) return 0;
  switch ((scsr >> 2) & 7U) {
    case 1: *full_duplex = 0; return 10;
    case 5: *full_duplex = 1; return 10;
    case 2: *full_duplex = 0; return 100;
    case 6: *full_duplex = 1; return 100;
    default: return 0;   /* dang auto-negotiate */
  }
}

/* ---- Pool RX ---- */
static void pbuf_free_custom(struct pbuf *p)
{
  RxBuff_t *b = (RxBuff_t *)p;
  uint32_t idx = (uint32_t)(b - rx_pool);
  rx_pool_used &= ~(1UL << idx);
}

void HAL_ETH_RxAllocateCallback(uint8_t **buff)
{
  for (uint32_t i = 0; i < ETH_RX_BUFFER_CNT; i++) {
    if (!(rx_pool_used & (1UL << i))) {
      RxBuff_t *b = &rx_pool[i];
      rx_pool_used |= (1UL << i);
      *buff = b->buff;
      b->pbuf_custom.custom_free_function = pbuf_free_custom;
      pbuf_alloced_custom(PBUF_RAW, 0, PBUF_REF, &b->pbuf_custom, b->buff, ETH_RX_BUF_SIZE);
      return;
    }
  }
  *buff = NULL;
}

void HAL_ETH_RxLinkCallback(void **pStart, void **pEnd, uint8_t *buff, uint16_t Length)
{
  struct pbuf **ppStart = (struct pbuf **)pStart;
  struct pbuf **ppEnd = (struct pbuf **)pEnd;
  struct pbuf *p = (struct pbuf *)(buff - offsetof(RxBuff_t, buff));
  p->next = NULL;
  p->tot_len = 0;
  p->len = Length;
  if (!*ppStart) *ppStart = p; else (*ppEnd)->next = p;
  *ppEnd = p;
  for (p = *ppStart; p != NULL; p = p->next) p->tot_len += Length;
}

void HAL_ETH_TxFreeCallback(uint32_t *buff) { pbuf_free((struct pbuf *)buff); }
void HAL_ETH_TxCpltCallback(ETH_HandleTypeDef *h) { (void)h; tx_done_flag = 1; }
void HAL_ETH_RxCpltCallback(ETH_HandleTypeDef *h) { (void)h; }
void HAL_ETH_ErrorCallback(ETH_HandleTypeDef *h)  { (void)h; }

void ETH_IRQHandler(void) { HAL_ETH_IRQHandler(&heth); }

/* ---- MSP: chan RMII ---- */
void HAL_ETH_MspInit(ETH_HandleTypeDef *h)
{
  (void)h;
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE(); __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE(); __HAL_RCC_GPIOG_CLK_ENABLE();
  /* RMII: PA1 REF_CLK, PA2 MDIO, PA7 CRS_DV, PC1 MDC, PC4 RXD0, PC5 RXD1,
           PG11 TX_EN, PG13 TXD0, PB13 TXD1 (khop mach NUCLEO-144) */
  g.Speed = GPIO_SPEED_FREQ_VERY_HIGH; g.Mode = GPIO_MODE_AF_PP; g.Pull = GPIO_NOPULL; g.Alternate = GPIO_AF11_ETH;
  g.Pin = GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_7;  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_13;                           HAL_GPIO_Init(GPIOB, &g);
  g.Pin = GPIO_PIN_1 | GPIO_PIN_4 | GPIO_PIN_5;  HAL_GPIO_Init(GPIOC, &g);
  g.Pin = GPIO_PIN_11 | GPIO_PIN_13;             HAL_GPIO_Init(GPIOG, &g);
  HAL_NVIC_SetPriority(ETH_IRQn, 5, 0);
  HAL_NVIC_EnableIRQ(ETH_IRQn);
  __HAL_RCC_ETH_CLK_ENABLE();
}

/* ---- lwIP -> ETH ---- */
static err_t low_level_output(struct netif *netif, struct pbuf *p)
{
  (void)netif;
  ETH_BufferTypeDef txb[ETH_TX_DESC_CNT];
  uint32_t i = 0;
  struct pbuf *q;

  if (!link_up) return ERR_IF;
  memset(txb, 0, sizeof(txb));
  for (q = p; q != NULL; q = q->next) {
    if (i >= ETH_TX_DESC_CNT) return ERR_IF;
    txb[i].buffer = q->payload;
    txb[i].len = q->len;
    if (i > 0) txb[i - 1].next = &txb[i];
    if (q->next == NULL) txb[i].next = NULL;
    i++;
  }
  TxConfig.Length = p->tot_len;
  TxConfig.TxBuffer = txb;
  TxConfig.pData = p;
  pbuf_ref(p);

  uint32_t t0 = HAL_GetTick();
  for (;;) {
    if (HAL_ETH_Transmit_IT(&heth, &TxConfig) == HAL_OK) return ERR_OK;
    if (HAL_ETH_GetError(&heth) & HAL_ETH_ERROR_BUSY) {
      HAL_ETH_ReleaseTxPacket(&heth);
      if (HAL_GetTick() - t0 > 20U) { pbuf_free(p); return ERR_BUF; }
    } else {
      pbuf_free(p);
      return ERR_IF;
    }
  }
}

static void low_level_init(struct netif *netif)
{
  /* MAC dia phuong (locally administered) + 3 byte cuoi tu UID chip -> moi board mot MAC */
  uint32_t uid = HAL_GetUIDw0() ^ HAL_GetUIDw1() ^ HAL_GetUIDw2();
  macaddr[0] = 0x02; macaddr[1] = 0x50; macaddr[2] = 0x4A;
  macaddr[3] = (uint8_t)(uid >> 16); macaddr[4] = (uint8_t)(uid >> 8); macaddr[5] = (uint8_t)uid;

  heth.Instance = ETH;
  heth.Init.MACAddr = macaddr;
  heth.Init.MediaInterface = HAL_ETH_RMII_MODE;
  heth.Init.RxDesc = DMARxDscrTab;
  heth.Init.TxDesc = DMATxDscrTab;
  heth.Init.RxBuffLen = ETH_RX_BUF_SIZE;
  if (HAL_ETH_Init(&heth) != HAL_OK) { dbg_printf("ETH: HAL_ETH_Init LOI\r\n"); }
  HAL_ETH_SetMDIOClockRange(&heth);

  netif->hwaddr_len = ETH_HWADDR_LEN;
  memcpy(netif->hwaddr, macaddr, 6);
  netif->mtu = ETH_MAX_PAYLOAD;
  netif->flags |= NETIF_FLAG_BROADCAST | NETIF_FLAG_ETHARP;

  memset(&TxConfig, 0, sizeof(TxConfig));
  TxConfig.Attributes = ETH_TX_PACKETS_FEATURES_CSUM | ETH_TX_PACKETS_FEATURES_CRCPAD;
  TxConfig.ChecksumCtrl = ETH_CHECKSUM_IPHDR_PAYLOAD_INSERT_PHDR_CALC;
  TxConfig.CRCPadCtrl = ETH_CRC_PAD_INSERT;

  if (phy_init() != 0) dbg_printf("ETH: khoi tao PHY that bai\r\n");
}

err_t ethernetif_init(struct netif *netif)
{
  LWIP_ASSERT("netif != NULL", (netif != NULL));
  netif->name[0] = IFNAME0;
  netif->name[1] = IFNAME1;
  netif->output = etharp_output;
  netif->linkoutput = low_level_output;
  low_level_init(netif);
  return ERR_OK;
}

void ethernetif_poll(struct netif *netif)
{
  struct pbuf *p;
  if (tx_done_flag) { tx_done_flag = 0; HAL_ETH_ReleaseTxPacket(&heth); }
  if (!link_up) return;
  for (;;) {
    p = NULL;
    if (HAL_ETH_ReadData(&heth, (void **)&p) != HAL_OK || p == NULL) break;
    if (netif->input(p, netif) != ERR_OK) pbuf_free(p);
  }
}

void ethernetif_link_poll(struct netif *netif)
{
  uint32_t full = 1;
  uint32_t speed = phy_link_state(&full);

  if (link_up && speed == 0) {
    HAL_ETH_Stop_IT(&heth);
    link_up = 0; link_speed = 0;
    netif_set_link_down(netif);
    dbg_printf("ETH: MAT LINK\r\n");
  } else if (!link_up && speed != 0) {
    ETH_MACConfigTypeDef mc;
    memset(&mc, 0, sizeof(mc));
    HAL_ETH_GetMACConfig(&heth, &mc);
    mc.DuplexMode = full ? ETH_FULLDUPLEX_MODE : ETH_HALFDUPLEX_MODE;
    mc.Speed = (speed == 100) ? ETH_SPEED_100M : ETH_SPEED_10M;
    HAL_ETH_SetMACConfig(&heth, &mc);
    HAL_ETH_Start_IT(&heth);
    link_up = 1; link_speed = speed;
    netif_set_link_up(netif);
    dbg_printf("ETH: LINK UP %luM %s\r\n", (unsigned long)speed, full ? "full" : "half");
  }
}

int ethernetif_link_is_up(void) { return link_up; }
uint32_t ethernetif_link_speed_mbps(void) { return link_speed; }

u32_t sys_now(void) { return HAL_GetTick(); }
