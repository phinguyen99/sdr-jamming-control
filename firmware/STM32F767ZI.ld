/* Linker script - STM32F767ZI (NUCLEO-F767ZI)
 *
 * DTCM  : stack (CPU-only, DMA KHONG truy cap duoc)
 * RAM   : SRAM1 phan dau - .data/.bss thuong (co cache)
 * ETHRAM: 64KB cuoi SRAM1+SRAM2 (0x20070000..0x2007FFFF) - vung DMA:
 *         descriptor ETH, bo dem RX ETH, heap lwIP (payload TX), bo dem UART DMA.
 *         MPU cau hinh vung nay NORMAL NON-CACHEABLE => khong can clean/invalidate cache.
 */
ENTRY(Reset_Handler)

_estack = 0x20020000;          /* dinh DTCM */
_Min_Heap_Size  = 0x400;
_Min_Stack_Size = 0x4000;

MEMORY
{
  FLASH  (rx)  : ORIGIN = 0x08000000, LENGTH = 2048K
  DTCM   (xrw) : ORIGIN = 0x20000000, LENGTH = 128K
  RAM    (xrw) : ORIGIN = 0x20020000, LENGTH = 320K
  ETHRAM (xrw) : ORIGIN = 0x20070000, LENGTH = 64K
}

SECTIONS
{
  .isr_vector : { . = ALIGN(4); KEEP(*(.isr_vector)) . = ALIGN(4); } >FLASH

  .text : {
    . = ALIGN(4);
    *(.text) *(.text*) *(.glue_7) *(.glue_7t) *(.eh_frame)
    KEEP(*(.init)) KEEP(*(.fini))
    . = ALIGN(4);
    _etext = .;
  } >FLASH

  .rodata : { . = ALIGN(4); *(.rodata) *(.rodata*) . = ALIGN(4); } >FLASH

  .ARM.extab : { *(.ARM.extab* .gnu.linkonce.armextab.*) } >FLASH
  .ARM : { __exidx_start = .; *(.ARM.exidx*) __exidx_end = .; } >FLASH

  .preinit_array : { PROVIDE_HIDDEN(__preinit_array_start = .); KEEP(*(.preinit_array*)) PROVIDE_HIDDEN(__preinit_array_end = .); } >FLASH
  .init_array    : { PROVIDE_HIDDEN(__init_array_start = .); KEEP(*(SORT(.init_array.*))) KEEP(*(.init_array*)) PROVIDE_HIDDEN(__init_array_end = .); } >FLASH
  .fini_array    : { PROVIDE_HIDDEN(__fini_array_start = .); KEEP(*(SORT(.fini_array.*))) KEEP(*(.fini_array*)) PROVIDE_HIDDEN(__fini_array_end = .); } >FLASH

  _sidata = LOADADDR(.data);

  .data : {
    . = ALIGN(4);
    _sdata = .;
    *(.data) *(.data*)
    . = ALIGN(4);
    _edata = .;
  } >RAM AT> FLASH

  .bss : {
    . = ALIGN(4);
    _sbss = .;
    __bss_start__ = _sbss;
    *(.bss) *(.bss*) *(COMMON)
    . = ALIGN(4);
    _ebss = .;
    __bss_end__ = _ebss;
  } >RAM

  /* Heap newlib (gan nhu khong dung) */
  ._user_heap_stack : {
    . = ALIGN(8);
    PROVIDE(end = .);
    PROVIDE(_end = .);
    . = . + _Min_Heap_Size;
    . = ALIGN(8);
  } >RAM

  /* Vung DMA khong cache. Thu tu: descriptor truoc (can 1KB dau vung cho MPU Device) */
  .ethram (NOLOAD) : {
    . = ALIGN(1024);
    *(.RxDescripSection)
    *(.TxDescripSection)
    . = ALIGN(1024);            /* het 1KB dau */
    *(.ethram)
    *(.ethram*)
    . = ALIGN(4);
  } >ETHRAM

  /* Stack nam o DTCM, kiem tra tran */
  .stack (NOLOAD) : {
    . = ALIGN(8);
    . = . + _Min_Stack_Size;
    . = ALIGN(8);
  } >DTCM
  .ARM.attributes 0 : { *(.ARM.attributes) }
}
