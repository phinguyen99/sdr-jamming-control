/* lwipopts.h - lwIP NO_SYS (raw API), TCP server cho gateway */
#ifndef LWIPOPTS_H
#define LWIPOPTS_H

#define NO_SYS                     1
#define SYS_LIGHTWEIGHT_PROT       0
#define LWIP_TIMERS                1
#define LWIP_NETCONN               0
#define LWIP_SOCKET                0

#define MEM_ALIGNMENT              4
#define MEM_SIZE                   (24 * 1024)
#define LWIP_RAM_HEAP_POINTER      ((void *)lwip_heap_mem)   /* nam trong .ethram (khong cache) */
extern unsigned char lwip_heap_mem[];

#define MEMP_NUM_PBUF              16
#define MEMP_NUM_TCP_PCB           4
#define MEMP_NUM_TCP_PCB_LISTEN    2
#define MEMP_NUM_TCP_SEG           32
#define MEMP_NUM_UDP_PCB           2
#define MEMP_NUM_SYS_TIMEOUT       12
#define PBUF_POOL_SIZE             4
#define PBUF_POOL_BUFSIZE          LWIP_MEM_ALIGN_SIZE(TCP_MSS + 40 + PBUF_LINK_ENCAPSULATION_HLEN + PBUF_LINK_HLEN)

#define LWIP_SUPPORT_CUSTOM_PBUF   1
#define LWIP_ARP                   1
#define LWIP_ETHERNET              1
#define LWIP_ICMP                  1
#define LWIP_RAW                   0
#define LWIP_DHCP                  0
#define LWIP_AUTOIP                0
#define LWIP_IGMP                  0
#define LWIP_DNS                   0
#define LWIP_UDP                   1
#define LWIP_TCP                   1
#define LWIP_IPV4                  1
#define LWIP_IPV6                  0
#define IP_REASSEMBLY              0
#define IP_FRAG                    0

#define TCP_MSS                    1460
#define TCP_WND                    (4 * TCP_MSS)
#define TCP_SND_BUF                (4 * TCP_MSS)
#define TCP_SND_QUEUELEN           (2 * TCP_SND_BUF / TCP_MSS)
#define TCP_QUEUE_OOSEQ            0
#define LWIP_TCP_KEEPALIVE         1     /* phat hien cap mang bi rut -> ngat ket noi -> tat PA */
#define TCP_KEEPIDLE_DEFAULT       4000UL
#define TCP_KEEPINTVL_DEFAULT      1000UL
#define TCP_KEEPCNT_DEFAULT        3U
#define TCP_MAXRTX                 6
#define TCP_SYNMAXRTX              4
#define LWIP_TCP_SACK_OUT          0

#define LWIP_NETIF_STATUS_CALLBACK 0
#define LWIP_NETIF_LINK_CALLBACK   1
#define LWIP_NETIF_HOSTNAME        0
#define LWIP_STATS                 0
#define LWIP_STATS_DISPLAY         0
#define LWIP_CHKSUM_ALGORITHM      3

/* Checksum do phan cung ETH tinh/kiem tra */
#define CHECKSUM_GEN_IP            0
#define CHECKSUM_GEN_UDP           0
#define CHECKSUM_GEN_TCP           0
#define CHECKSUM_GEN_ICMP          0
#define CHECKSUM_CHECK_IP          0
#define CHECKSUM_CHECK_UDP         0
#define CHECKSUM_CHECK_TCP         0
#define CHECKSUM_CHECK_ICMP        0

#define LWIP_DEBUG                 0

#endif
