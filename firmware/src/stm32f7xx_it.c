#include "stm32f7xx_hal.h"
#include "gateway.h"

/* Moi loi nghiem trong: tat PA truoc, roi reset chip (khi reset, 3 chan ve LOW) */
static void fault_safe_reset(void)
{
  gateway_outputs_safe();
  for (volatile int i = 0; i < 100000; i++) { }
  NVIC_SystemReset();
  for (;;) { }
}

void NMI_Handler(void)        { fault_safe_reset(); }
void HardFault_Handler(void)  { fault_safe_reset(); }
void MemManage_Handler(void)  { fault_safe_reset(); }
void BusFault_Handler(void)   { fault_safe_reset(); }
void UsageFault_Handler(void) { fault_safe_reset(); }
void SVC_Handler(void)        { }
void DebugMon_Handler(void)   { }
void PendSV_Handler(void)     { }
void SysTick_Handler(void)    { HAL_IncTick(); }
