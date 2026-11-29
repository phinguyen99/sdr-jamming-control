#ifndef ETHERNETIF_H
#define ETHERNETIF_H

#include "lwip/err.h"
#include "lwip/netif.h"

/* ETH_RX_BUF_SIZE lay tu HAL (stm32f7xx_hal_eth.h) */

err_t ethernetif_init(struct netif *netif);
void  ethernetif_poll(struct netif *netif);        /* goi lien tuc trong main loop: RX + giai phong TX */
void  ethernetif_link_poll(struct netif *netif);   /* goi ~ moi 100 ms: theo doi cap mang / toc do */
int   ethernetif_link_is_up(void);
uint32_t ethernetif_link_speed_mbps(void);         /* 0 neu chua link */

#endif
