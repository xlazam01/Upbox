// SPDX-License-Identifier: GPL-3.0-or-later
// USB CDC byte stream: an RX ring filled from the USB interrupt, a TX ring drained from the main loop.

#include "cdc_io.h"

#include "usbd_cdc.h"
#include "usbd_core.h"
#include "usbd_desc.h"

static USBD_HandleTypeDef usb_dev;

#define RX_SIZE 2048U
#define TX_SIZE 4096U

static uint8_t rx_ring[RX_SIZE];
static volatile uint32_t rx_head, rx_tail;  // head written in the ISR, tail in the main loop
static uint8_t tx_ring[TX_SIZE];
static volatile uint32_t tx_head, tx_tail;
__ALIGN_BEGIN static uint8_t rx_packet[CDC_DATA_FS_MAX_PACKET_SIZE] __ALIGN_END;
__ALIGN_BEGIN static uint8_t tx_packet[CDC_DATA_FS_MAX_PACKET_SIZE] __ALIGN_END;
static volatile uint8_t rx_paused;
static volatile uint8_t port_opened;
static volatile uint8_t configured;
static uint8_t line_coding[7] = {0x00, 0xC2, 0x01, 0x00, 0x00, 0x00, 0x08};  // 115200 8N1

static uint32_t rx_free(void) { return RX_SIZE - 1U - ((rx_head - rx_tail) & (RX_SIZE - 1U)); }

static int8_t itf_init(void) {
  USBD_CDC_SetTxBuffer(&usb_dev, tx_packet, 0);
  USBD_CDC_SetRxBuffer(&usb_dev, rx_packet);
  configured = 1;
  return USBD_OK;
}
static int8_t itf_deinit(void) {
  configured = 0;
  return USBD_OK;
}
static int8_t itf_control(uint8_t cmd, uint8_t *pbuf, uint16_t length) {
  (void)length;
  switch (cmd) {
    case CDC_SET_LINE_CODING:
      for (int i = 0; i < 7; i++) line_coding[i] = pbuf[i];
      port_opened = 1;
      break;
    case CDC_GET_LINE_CODING:
      for (int i = 0; i < 7; i++) pbuf[i] = line_coding[i];
      break;
    case CDC_SET_CONTROL_LINE_STATE:
      port_opened = 1;
      break;
    default:
      break;
  }
  return USBD_OK;
}
static int8_t itf_receive(uint8_t *buf, uint32_t *len) {
  for (uint32_t i = 0; i < *len; i++) {
    uint32_t next = (rx_head + 1U) & (RX_SIZE - 1U);
    if (next == rx_tail) break;  // full: drop (re-arm is held back below, so this is rare)
    rx_ring[rx_head] = buf[i];
    rx_head = next;
  }
  if (rx_free() >= CDC_DATA_FS_MAX_PACKET_SIZE) {
    USBD_CDC_ReceivePacket(&usb_dev);
  } else {
    rx_paused = 1;
  }
  return USBD_OK;
}
static int8_t itf_transmit_cplt(uint8_t *buf, uint32_t *len, uint8_t epnum) {
  (void)buf;
  (void)len;
  (void)epnum;
  return USBD_OK;
}

static USBD_CDC_ItfTypeDef cdc_fops = {itf_init, itf_deinit, itf_control, itf_receive, itf_transmit_cplt};

int cdc_init(void) {
  if (USBD_Init(&usb_dev, &UpBox_Desc, DEVICE_FS) != USBD_OK) return -1;
  if (USBD_RegisterClass(&usb_dev, &USBD_CDC) != USBD_OK) return -2;
  if (USBD_CDC_RegisterInterface(&usb_dev, &cdc_fops) != USBD_OK) return -3;
  if (USBD_Start(&usb_dev) != USBD_OK) return -4;
  return 0;
}

void cdc_stop(void) {
  USBD_Stop(&usb_dev);
  USBD_DeInit(&usb_dev);
}

// While rx_paused the OUT endpoint is not armed, so the ISR cannot run itf_receive meanwhile.
static void rx_resume(void) {
  if (rx_paused && rx_free() >= CDC_DATA_FS_MAX_PACKET_SIZE) {
    rx_paused = 0;
    USBD_CDC_ReceivePacket(&usb_dev);
  }
}

int cdc_read(void) {
  if (rx_tail == rx_head) {
    rx_resume();
    return -1;
  }
  uint8_t c = rx_ring[rx_tail];
  rx_tail = (rx_tail + 1U) & (RX_SIZE - 1U);
  rx_resume();
  return c;
}

int cdc_port_opened(void) {
  if (!port_opened) return 0;
  port_opened = 0;
  return 1;
}

int cdc_configured(void) { return configured && usb_dev.dev_state == USBD_STATE_CONFIGURED; }

void cdc_poll(void) {
  if (!cdc_configured()) return;
  USBD_CDC_HandleTypeDef *hcdc = (USBD_CDC_HandleTypeDef *)usb_dev.pClassData;
  if (hcdc == NULL || hcdc->TxState != 0U) return;
  uint32_t n = 0;
  while (tx_tail != tx_head && n < CDC_DATA_FS_MAX_PACKET_SIZE - 1U) {  // < 64: no ZLP needed
    tx_packet[n++] = tx_ring[tx_tail];
    tx_tail = (tx_tail + 1U) & (TX_SIZE - 1U);
  }
  if (n == 0) return;
  USBD_CDC_SetTxBuffer(&usb_dev, tx_packet, n);
  USBD_CDC_TransmitPacket(&usb_dev);
}

void cdc_write(const uint8_t *buf, uint32_t len) {
  for (uint32_t i = 0; i < len; i++) {
    uint32_t next = (tx_head + 1U) & (TX_SIZE - 1U);
    uint32_t t0 = HAL_GetTick();
    while (next == tx_tail) {  // full: drain, give up after 200 ms if nobody reads
      cdc_poll();
      if (!cdc_configured() || HAL_GetTick() - t0 > 200U) return;
    }
    tx_ring[tx_head] = buf[i];
    tx_head = next;
  }
}

void cdc_flush(uint32_t timeout_ms) {
  uint32_t t0 = HAL_GetTick();
  while (HAL_GetTick() - t0 < timeout_ms) {
    cdc_poll();
    USBD_CDC_HandleTypeDef *hcdc = (USBD_CDC_HandleTypeDef *)usb_dev.pClassData;
    if (tx_tail == tx_head && (hcdc == NULL || hcdc->TxState == 0U)) return;
  }
}
