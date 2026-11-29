# Build firmware SDR Jamming Gateway (NUCLEO-F767ZI) bang xPack arm-none-eabi-gcc
# Dung:  make            (build)       make flash   (nap qua o dia ST-Link)      make clean
TARGET   := jamming_gateway
BUILD    := build
TOOLS    ?= D:/stm32-tools
GCC_BIN  ?= $(TOOLS)/arm-gcc/xpack-arm-none-eabi-gcc-15.2.1-1.1/bin
PREFIX   := $(GCC_BIN)/arm-none-eabi-

CC := $(PREFIX)gcc
SZ := $(PREFIX)size
OC := $(PREFIX)objcopy

V := vendor
LWIP := $(V)/lwip/src

SRCS := \
  $(wildcard src/*.c) \
  $(V)/cmsis/device/system_stm32f7xx.c \
  $(wildcard $(V)/hal/Src/*.c) \
  $(LWIP)/core/init.c $(LWIP)/core/def.c $(LWIP)/core/inet_chksum.c $(LWIP)/core/ip.c \
  $(LWIP)/core/mem.c $(LWIP)/core/memp.c $(LWIP)/core/netif.c $(LWIP)/core/pbuf.c \
  $(LWIP)/core/stats.c $(LWIP)/core/sys.c $(LWIP)/core/tcp.c $(LWIP)/core/tcp_in.c \
  $(LWIP)/core/tcp_out.c $(LWIP)/core/timeouts.c $(LWIP)/core/udp.c \
  $(LWIP)/core/ipv4/etharp.c $(LWIP)/core/ipv4/icmp.c $(LWIP)/core/ipv4/ip4.c \
  $(LWIP)/core/ipv4/ip4_addr.c $(LWIP)/core/ipv4/ip4_frag.c \
  $(LWIP)/netif/ethernet.c

ASMS := $(V)/cmsis/device/startup_stm32f767xx.s

INCS := -Iinclude -I$(V)/hal/Inc -I$(V)/cmsis/core -I$(V)/cmsis/device \
        -I$(LWIP)/include -I$(V)/lwip

CPU    := -mcpu=cortex-m7 -mthumb -mfpu=fpv5-d16 -mfloat-abi=hard
DEFS   := -DSTM32F767xx -DUSE_HAL_DRIVER
CFLAGS := $(CPU) $(DEFS) $(INCS) -Os -g3 -Wall -ffunction-sections -fdata-sections -fno-common -std=gnu11
LDFLAGS := $(CPU) -specs=nano.specs -specs=nosys.specs -TSTM32F767ZI.ld -Wl,--gc-sections -Wl,--no-warn-rwx-segments \
           -Wl,-Map=$(BUILD)/$(TARGET).map,--cref -lc -lm -lnosys

OBJS := $(patsubst %.c,$(BUILD)/obj/%.o,$(SRCS)) $(patsubst %.s,$(BUILD)/obj/%.o,$(ASMS))

all: $(BUILD)/$(TARGET).bin size

$(BUILD)/obj/%.o: %.c
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -MMD -MP -c $< -o $@

$(BUILD)/obj/%.o: %.s
	@mkdir -p $(dir $@)
	$(CC) $(CPU) -x assembler-with-cpp -c $< -o $@

$(BUILD)/$(TARGET).elf: $(OBJS) STM32F767ZI.ld
	$(CC) $(OBJS) $(LDFLAGS) -o $@

$(BUILD)/$(TARGET).bin: $(BUILD)/$(TARGET).elf
	$(OC) -O binary $< $@

size: $(BUILD)/$(TARGET).elf
	@$(SZ) $<

# Nap qua o dia mass-storage cua ST-Link (khong can driver / quyen admin)
flash: $(BUILD)/$(TARGET).bin
	python ../tools/flash_msd.py $(BUILD)/$(TARGET).bin

clean:
	rm -rf $(BUILD)

-include $(OBJS:.o=.d)
.PHONY: all size flash clean
