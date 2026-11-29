/*
 * gateway.c - cau TCP <-> RS422 trong suot + dieu khien GPIO RF/PA bang goi lenh rieng.
 *
 * Luong byte PC -> board duoc phan tich boi may trang thai (khong phu thuoc cach TCP cat doan):
 *   - Goi GPIO:  AA 55 | CMD | LEN | VALUE.. | XOR      (XOR = CMD ^ LEN ^ VALUE..)
 *   - Khung SDR: 7E 55 | mod | cmd | lenH lenL | data | crcL crcH | 55 7E
 *     Khung SDR duoc chuyen NGUYEN KHOI xuong RS422 theo do dai (lenH:lenL), nen cac byte AA 55
 *     tinh co nam trong data/CRC cua khung SDR KHONG bao gio bi hieu nham thanh lenh GPIO.
 *   - Byte khac: chuyen thang xuong RS422.
 * An toan: moi khi ngat ket noi TCP / mat link / reset => PC11 (PA1), PC10 (PA2) ve LOW.
 */
#include "gateway.h"
#include "config.h"
#include "rs422.h"
#include "ethernetif.h"
#include "dbg.h"
#include "lwip/tcp.h"
#include <string.h>

/* ---------------- GPIO ---------------- */
static void pin_write(GPIO_TypeDef *port, uint16_t pin, uint8_t v)
{
  port->BSRR = v ? (uint32_t)pin : ((uint32_t)pin << 16);
}
static uint8_t pin_read(GPIO_TypeDef *port, uint16_t pin) { return (port->ODR & pin) ? 1 : 0; }

void gateway_outputs_safe(void)
{
  /* Ghi thanh ghi truc tiep (an toan khi goi tu fault handler) */
  PA1_PORT->BSRR = (uint32_t)PA1_PIN << 16;
  PA2_PORT->BSRR = (uint32_t)PA2_PIN << 16;
}

/* ---------------- Hang doi phan hoi goi GPIO (gui khi duong RS422->TCP ranh) ---------------- */
#define RESP_Q_N     8
#define RESP_MAX_LEN 24
typedef struct { uint8_t len; uint8_t d[RESP_MAX_LEN]; } resp_t;
static resp_t resp_q[RESP_Q_N];
static uint8_t resp_head, resp_tail;
static uint32_t resp_wait_since;

static void resp_push(uint8_t cmd, const uint8_t *data, uint8_t n)
{
  uint8_t next = (resp_head + 1U) % RESP_Q_N;
  if (next == resp_tail) return;                 /* day: bo phan hoi (hiem) */
  resp_t *r = &resp_q[resp_head];
  uint8_t x = cmd ^ n;
  r->d[0] = GW_HDR0; r->d[1] = GW_HDR1; r->d[2] = cmd; r->d[3] = n;
  for (uint8_t i = 0; i < n; i++) { r->d[4 + i] = data[i]; x ^= data[i]; }
  r->d[4 + n] = x;
  r->len = (uint8_t)(5 + n);
  if (resp_head == resp_tail) resp_wait_since = HAL_GetTick();
  resp_head = next;
}
static void resp_err(uint8_t cmd, uint8_t code) { resp_push((uint8_t)(cmd | GW_ERR_FLAG), &code, 1); }

/* ---------------- May trang thai phan tich luong PC -> RS422 ---------------- */
typedef enum { ST_IDLE, ST_AA, ST_CMD, ST_LEN, ST_VAL, ST_XOR, ST_SDR_H2, ST_SDR_HDR, ST_SDR_BODY } pstate_t;
static pstate_t st;
static uint8_t p_cmd, p_len, p_idx, p_xor, p_val[8];
static uint8_t sdr_hdr[4], sdr_hdr_n;
static uint16_t sdr_remaining;
static uint32_t parser_ms;

static void parser_reset(void) { st = ST_IDLE; }
static inline void fwd(uint8_t b) { rs422_tx_put(b); }

static void u32be(uint8_t *d, uint32_t v) { d[0] = v >> 24; d[1] = v >> 16; d[2] = v >> 8; d[3] = v; }

static void gw_exec(uint8_t cmd, uint8_t len, const uint8_t *val)
{
  uint8_t out[16];
  switch (cmd) {
    case GW_CMD_SWITCH_RF:
    case GW_CMD_PA1:
    case GW_CMD_PA2: {
      if (len != 1 || val[0] > 1) { resp_err(cmd, GW_ERR_LEN_VALUE); return; }
      GPIO_TypeDef *port; uint16_t pin; const char *name;
      if (cmd == GW_CMD_SWITCH_RF) { port = RF_SW_PORT; pin = RF_SW_PIN; name = "RF"; }
      else if (cmd == GW_CMD_PA1)  { port = PA1_PORT;   pin = PA1_PIN;   name = "PA1"; }
      else                         { port = PA2_PORT;   pin = PA2_PIN;   name = "PA2"; }
      pin_write(port, pin, val[0]);
      out[0] = pin_read(port, pin);
      dbg_printf("GW: %s <- %u\r\n", name, out[0]);
      resp_push(cmd, out, 1);
      break;
    }
    case GW_CMD_READ_STATE:
      if (len != 1) { resp_err(cmd, GW_ERR_LEN_VALUE); return; }
      out[0] = pin_read(RF_SW_PORT, RF_SW_PIN);
      out[1] = pin_read(PA1_PORT, PA1_PIN);
      out[2] = pin_read(PA2_PORT, PA2_PIN);
      resp_push(cmd, out, 3);
      break;
    case GW_CMD_PING:
      if (len != 1) { resp_err(cmd, GW_ERR_LEN_VALUE); return; }
      out[0] = CFG_FW_VERSION >> 8; out[1] = CFG_FW_VERSION & 0xFF;
      resp_push(cmd, out, 2);
      break;
    case 0x32:   /* thong ke: uptime_ms, rs422_tx, rs422_rx, rs422_err (u32 BE moi truong) */
      if (len != 1) { resp_err(cmd, GW_ERR_LEN_VALUE); return; }
      u32be(out + 0, HAL_GetTick());
      u32be(out + 4, rs422_stat_tx_bytes);
      u32be(out + 8, rs422_stat_rx_bytes);
      u32be(out + 12, rs422_stat_errors + rs422_stat_rx_overflow);
      resp_push(cmd, out, 16);
      break;
    default:
      resp_err(cmd, GW_ERR_UNKNOWN);
      break;
  }
}

static void feed(uint8_t b)
{
  parser_ms = HAL_GetTick();
  switch (st) {
    case ST_IDLE:
      if (b == GW_HDR0) { st = ST_AA; return; }
      if (b == SDR_HDR0) { fwd(b); st = ST_SDR_H2; return; }
      fwd(b);
      return;
    case ST_AA:
      if (b == GW_HDR1) { st = ST_CMD; return; }
      fwd(GW_HDR0);                       /* khong phai header: tra lai 0xAA xuong RS422 */
      st = ST_IDLE;
      feed(b);
      return;
    case ST_CMD:  p_cmd = b; st = ST_LEN; return;
    case ST_LEN:
      p_len = b; p_idx = 0; p_xor = (uint8_t)(p_cmd ^ b);
      if (p_len > sizeof(p_val)) { resp_err(p_cmd, GW_ERR_LEN_VALUE); st = ST_IDLE; }
      else st = (p_len == 0) ? ST_XOR : ST_VAL;
      return;
    case ST_VAL:
      p_val[p_idx++] = b; p_xor ^= b;
      if (p_idx >= p_len) st = ST_XOR;
      return;
    case ST_XOR:
      st = ST_IDLE;
      if (b != p_xor) resp_err(p_cmd, GW_ERR_CHECKSUM);
      else gw_exec(p_cmd, p_len, p_val);
      return;
    case ST_SDR_H2:
      if (b == SDR_HDR1) { fwd(b); st = ST_SDR_HDR; sdr_hdr_n = 0; }
      else { st = ST_IDLE; feed(b); }
      return;
    case ST_SDR_HDR:
      fwd(b);
      sdr_hdr[sdr_hdr_n++] = b;
      if (sdr_hdr_n == 4) {
        uint16_t dl = (uint16_t)((sdr_hdr[2] << 8) | sdr_hdr[3]);
        if (dl > 1024) st = ST_IDLE;           /* do dai vo ly: khong phai khung SDR that */
        else { sdr_remaining = (uint16_t)(dl + 4); st = ST_SDR_BODY; }   /* data + CRC(2) + tail(2) */
      }
      return;
    case ST_SDR_BODY:
      fwd(b);
      if (--sdr_remaining == 0) st = ST_IDLE;
      return;
  }
}

/* ---------------- TCP server ---------------- */
static struct tcp_pcb *listen_pcb;
static struct tcp_pcb *client;
static uint32_t stat_connections;

static void client_dropped(const char *why)
{
  if (client) dbg_printf("TCP: ngat ket noi (%s)\r\n", why);
  client = NULL;
  gateway_outputs_safe();                    /* AN TOAN: tat nguon PA1, PA2 */
  parser_reset();
  resp_head = resp_tail = 0;
  rs422_rx_flush();
}

static void client_close(struct tcp_pcb *pcb)
{
  tcp_arg(pcb, NULL); tcp_recv(pcb, NULL); tcp_err(pcb, NULL); tcp_sent(pcb, NULL); tcp_poll(pcb, NULL, 0);
  if (tcp_close(pcb) != ERR_OK) tcp_abort(pcb);
}

static err_t on_recv(void *arg, struct tcp_pcb *pcb, struct pbuf *p, err_t err)
{
  (void)arg;
  if (p == NULL) {                            /* phia kia dong ket noi */
    if (pcb == client) client_dropped("peer dong");
    client_close(pcb);
    return ERR_OK;
  }
  if (err != ERR_OK) { pbuf_free(p); return err; }
  if (pcb != client) { pbuf_free(p); tcp_abort(pcb); return ERR_ABRT; }

  /* Phan hoi nguoc dong: neu ring TX RS422 khong du cho thi giu pbuf, lwIP se thu lai */
  if (rs422_tx_space() < (size_t)p->tot_len + 8U) return ERR_MEM;

  for (struct pbuf *q = p; q != NULL; q = q->next) {
    const uint8_t *d = (const uint8_t *)q->payload;
    for (u16_t i = 0; i < q->len; i++) feed(d[i]);
  }
  tcp_recved(pcb, p->tot_len);
  pbuf_free(p);
  return ERR_OK;
}

static void on_err(void *arg, err_t err)
{
  (void)arg; (void)err;                       /* pcb da bi lwIP giai phong */
  if (client) client_dropped("loi TCP/reset");
}

static err_t on_accept(void *arg, struct tcp_pcb *newpcb, err_t err)
{
  (void)arg;
  if (err != ERR_OK || newpcb == NULL) return ERR_VAL;

  if (client) {                               /* chi 1 client: client moi thay the client cu (co the da chet) */
    struct tcp_pcb *old = client;
    client_dropped("bi client moi thay the");
    tcp_arg(old, NULL); tcp_err(old, NULL);
    tcp_abort(old);
  }
  tcp_setprio(newpcb, TCP_PRIO_MAX);
  tcp_nagle_disable(newpcb);
  ip_set_option(newpcb, SOF_KEEPALIVE);
  tcp_arg(newpcb, NULL);
  tcp_recv(newpcb, on_recv);
  tcp_err(newpcb, on_err);
  client = newpcb;
  stat_connections++;
  parser_reset();
  resp_head = resp_tail = 0;
  rs422_rx_flush();
  dbg_printf("TCP: client ket noi %s:%u (#%lu)\r\n", ipaddr_ntoa(&newpcb->remote_ip), newpcb->remote_port, (unsigned long)stat_connections);
  return ERR_OK;
}

int gateway_client_connected(void) { return client != NULL; }

void gateway_init(void)
{
  gateway_outputs_safe();
  listen_pcb = tcp_new();
  if (listen_pcb == NULL || tcp_bind(listen_pcb, IP_ADDR_ANY, CFG_TCP_PORT) != ERR_OK) {
    dbg_printf("TCP: bind %d LOI\r\n", CFG_TCP_PORT);
    return;
  }
  listen_pcb = tcp_listen(listen_pcb);
  tcp_accept(listen_pcb, on_accept);
  dbg_printf("TCP: dang nghe cong %d\r\n", CFG_TCP_PORT);
}

/* ---------------- Vong lap chinh ---------------- */
void gateway_poll(int link_up)
{
  uint32_t now = HAL_GetTick();

  /* Mat link vat ly: tuong duong ngat ket noi -> tat PA */
  if (!link_up && client) {
    struct tcp_pcb *old = client;
    client_dropped("mat link Ethernet");
    tcp_arg(old, NULL); tcp_err(old, NULL);
    tcp_abort(old);
  }

  /* Goi lenh do dang bi dut -> bo */
  if (st == ST_AA && (now - parser_ms) > CFG_PARSER_TIMEOUT_MS) { fwd(GW_HDR0); st = ST_IDLE; }
  else if ((st >= ST_CMD && st <= ST_XOR) && (now - parser_ms) > CFG_PARSER_TIMEOUT_MS) { resp_err(p_cmd, GW_ERR_LEN_VALUE); st = ST_IDLE; }
  else if ((st >= ST_SDR_H2) && (now - parser_ms) > CFG_SDR_FRAME_TIMEOUT_MS) { st = ST_IDLE; }

  if (!client) { rs422_rx_flush(); return; }

  /* RS422 -> TCP */
  uint8_t buf[512];
  size_t avail = rs422_rx_available();
  if (avail > 0) {
    size_t sndbuf = tcp_sndbuf(client);
    size_t n = avail;
    if (n > sizeof(buf)) n = sizeof(buf);
    if (n > sndbuf) n = sndbuf;
    if (n > 0) {
      n = rs422_rx_get(buf, n);
      if (tcp_write(client, buf, (u16_t)n, TCP_WRITE_FLAG_COPY) == ERR_OK) tcp_output(client);
    }
  } else if (resp_head != resp_tail) {
    /* Chen phan hoi GPIO chi khi duong RS422->TCP dang ranh (tranh chen giua 1 khung SDR) */
    if ((now - rs422_last_rx_ms()) >= 4U || (now - resp_wait_since) > 100U) {
      resp_t *r = &resp_q[resp_tail];
      if (tcp_sndbuf(client) >= r->len && tcp_write(client, r->d, r->len, TCP_WRITE_FLAG_COPY) == ERR_OK) {
        tcp_output(client);
        resp_tail = (resp_tail + 1U) % RESP_Q_N;
        resp_wait_since = now;
      }
    }
  }
}
