/*
 * SDR Jamming Gateway - NUCLEO-F767ZI
 *   Ethernet (TCP :5000, IP tinh 192.168.50.2) <-> RS422 (USART6, MAX490) + GPIO RF/PA
 */
#include "stm32f7xx_hal.h"
#include "config.h"
#include "dbg.h"
#include "rs422.h"
#include "gateway.h"
#include "ethernetif.h"
#include "lwip/init.h"
#include "lwip/netif.h"
#include "lwip/timeouts.h"
#include "netif/ethernet.h"

#define IP4_ADDR_X(p, ...) IP4_ADDR(p, __VA_ARGS__)
static struct netif gnetif;
static IWDG_HandleTypeDef hiwdg;

static void SystemClock_Config(void);
static void MPU_Config(void);
static void Early_Gpio_Safe(void);
static void Fatal(const char *msg);

/* Dat 3 chan dieu khien ve LOW cang som cang tot (truoc ca khi cau hinh clock) */
static void Early_Gpio_Safe(void)
{
  /* RF = PC9, PA1 = PC11, PA2 = PC10 (cung GPIOC; chi sua cac bit cua 3 chan nay, KHONG dung toi PC1/PC4/PC5 cua ETH RMII) */
  const uint32_t pins = (uint32_t)(RF_SW_PIN | PA1_PIN | PA2_PIN);
  uint32_t mask2 = 0, out2 = 0;
  for (uint32_t i = 0; i < 16; i++) if (pins & (1UL << i)) { mask2 |= 3UL << (i * 2); out2 |= 1UL << (i * 2); }
  CTRL_GPIO_CLK_EN();
  (void)RCC->AHB1ENR;
  CTRL_GPIO_PORT->BSRR = pins << 16;                                 /* ODR = 0 (LOW) truoc khi thanh output */
  CTRL_GPIO_PORT->OTYPER &= ~pins;                                   /* push-pull: muc cao = VDD = 3.3V */
  CTRL_GPIO_PORT->PUPDR  &= ~mask2;                                  /* khong keo them */
  CTRL_GPIO_PORT->OSPEEDR &= ~mask2;                                 /* toc do thap (dieu khien cham) */
  CTRL_GPIO_PORT->MODER = (CTRL_GPIO_PORT->MODER & ~mask2) | out2;   /* output */
}

int main(void)
{
  Early_Gpio_Safe();
  MPU_Config();                  /* vung DMA/Ethernet khong cache */
  SCB_EnableICache();
  SCB_EnableDCache();
  HAL_Init();
  SystemClock_Config();
  dbg_init();
  dbg_printf("\r\n== SDR Jamming Gateway v%d.%d (NUCLEO-F767ZI) ==\r\n", CFG_FW_VERSION >> 8, CFG_FW_VERSION & 0xFF);
  dbg_printf("Reset cause: 0x%02lX\r\n", (unsigned long)(RCC->CSR >> 24));
  __HAL_RCC_CLEAR_RESET_FLAGS();

  rs422_init();
#if CFG_RS422_SWAP_PINS
  dbg_printf("RS422: USART6 %lu 8N1 (SWAP: TX=PG9, RX=PG14)\r\n", (unsigned long)CFG_RS422_BAUD);
#else
  dbg_printf("RS422: USART6 %lu 8N1 (TX=PG14, RX=PG9)\r\n", (unsigned long)CFG_RS422_BAUD);
#endif

  lwip_init();
  ip4_addr_t ip, mask, gw;
  IP4_ADDR_X(&ip, CFG_IP_ADDR);
  IP4_ADDR_X(&mask, CFG_IP_MASK);
  IP4_ADDR_X(&gw, CFG_IP_GW);
  netif_add(&gnetif, &ip, &mask, &gw, NULL, &ethernetif_init, &ethernet_input);
  netif_set_default(&gnetif);
  netif_set_up(&gnetif);
  dbg_printf("IP: %d.%d.%d.%d/24\r\n", CFG_IP_ADDR);

  gateway_init();

#if CFG_IWDG_ENABLE
  __HAL_DBGMCU_FREEZE_IWDG();
  hiwdg.Instance = IWDG;
  hiwdg.Init.Prescaler = IWDG_PRESCALER_32;     /* LSI ~32 kHz / 32 = 1 kHz */
  hiwdg.Init.Reload = 1000;                     /* ~1 s */
  hiwdg.Init.Window = IWDG_WINDOW_DISABLE;
  if (HAL_IWDG_Init(&hiwdg) != HAL_OK) Fatal("IWDG");
#endif

  uint32_t last_link = 0;
  for (;;) {
#if CFG_IWDG_ENABLE
    HAL_IWDG_Refresh(&hiwdg);
#endif
    ethernetif_poll(&gnetif);
    sys_check_timeouts();
    uint32_t now = HAL_GetTick();
    if (now - last_link >= 100U) { last_link = now; ethernetif_link_poll(&gnetif); }
    gateway_poll(ethernetif_link_is_up());
    rs422_poll();
  }
}

static void Fatal(const char *msg)
{
  gateway_outputs_safe();
  dbg_printf("FATAL: %s\r\n", msg);
  for (;;) { }
}

/* 216 MHz tu HSE 8 MHz (bypass tu ST-Link MCO), Over-drive */
static void SystemClock_Config(void)
{
  RCC_OscInitTypeDef osc = {0};
  RCC_ClkInitTypeDef clk = {0};

  __HAL_RCC_PWR_CLK_ENABLE();
  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);

  osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
  osc.HSEState = RCC_HSE_BYPASS;
  osc.PLL.PLLState = RCC_PLL_ON;
  osc.PLL.PLLSource = RCC_PLLSOURCE_HSE;
  osc.PLL.PLLM = 8;
  osc.PLL.PLLN = 432;
  osc.PLL.PLLP = RCC_PLLP_DIV2;
  osc.PLL.PLLQ = 9;
  if (HAL_RCC_OscConfig(&osc) != HAL_OK) Fatal("HSE/PLL");
  if (HAL_PWREx_EnableOverDrive() != HAL_OK) Fatal("OverDrive");

  clk.ClockType = RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
  clk.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  clk.AHBCLKDivider = RCC_SYSCLK_DIV1;
  clk.APB1CLKDivider = RCC_HCLK_DIV4;
  clk.APB2CLKDivider = RCC_HCLK_DIV2;
  if (HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_7) != HAL_OK) Fatal("ClockConfig");
}

/* MPU: 64 KB 0x20070000.. (descriptor ETH, RX pool, heap lwIP, bo dem UART DMA) = Normal NON-CACHEABLE.
 *      1 KB dau (descriptor ETH) = Device. */
static void MPU_Config(void)
{
  MPU_Region_InitTypeDef r = {0};
  HAL_MPU_Disable();

  r.Enable = MPU_REGION_ENABLE;
  r.Number = MPU_REGION_NUMBER0;
  r.BaseAddress = 0x20070000;
  r.Size = MPU_REGION_SIZE_64KB;
  r.SubRegionDisable = 0x00;
  r.TypeExtField = MPU_TEX_LEVEL1;
  r.AccessPermission = MPU_REGION_FULL_ACCESS;
  r.DisableExec = MPU_INSTRUCTION_ACCESS_DISABLE;
  r.IsShareable = MPU_ACCESS_SHAREABLE;
  r.IsCacheable = MPU_ACCESS_NOT_CACHEABLE;
  r.IsBufferable = MPU_ACCESS_NOT_BUFFERABLE;
  HAL_MPU_ConfigRegion(&r);

  r.Number = MPU_REGION_NUMBER1;
  r.Size = MPU_REGION_SIZE_1KB;
  r.TypeExtField = MPU_TEX_LEVEL0;
  r.IsBufferable = MPU_ACCESS_BUFFERABLE;
  HAL_MPU_ConfigRegion(&r);

  HAL_MPU_Enable(MPU_PRIVILEGED_DEFAULT);
}

void assert_failed(uint8_t *file, uint32_t line) { (void)file; (void)line; Fatal("assert"); }
