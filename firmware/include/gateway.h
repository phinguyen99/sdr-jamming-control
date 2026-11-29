#ifndef GATEWAY_H
#define GATEWAY_H

#include <stdint.h>

void gateway_init(void);                 /* mo TCP server (port CFG_TCP_PORT), dat GPIO ve LOW */
void gateway_poll(int link_up);          /* goi lien tuc trong main loop */
void gateway_outputs_safe(void);         /* keo PC11, PC10 (PA1, PA2) ve LOW - dung duoc ca trong fault handler */
int  gateway_client_connected(void);

#endif
