/* SPDX-License-Identifier: GPL-3.0-or-later */
/* USB CDC: a receive ring filled by the USB interrupt and a send ring drained by the main loop. */

#include "usb_cdc.h"

#include "usbd_cdc.h"
#include "usbd_core.h"
#include "usbd_desc.h"

#define RX_SIZE 512U /* powers of two */
#define TX_SIZE 1024U
#define PACKET CDC_DATA_FS_MAX_PACKET_SIZE

static USBD_HandleTypeDef usb_dev;
static uint8_t rx_ring[RX_SIZE];
static uint8_t tx_ring[TX_SIZE];
static volatile uint32_t rx_head; /* written by the interrupt */
static volatile uint32_t rx_tail; /* written by the main loop */
static uint32_t tx_head, tx_tail; /* main loop only */
__ALIGN_BEGIN static uint8_t rx_packet[PACKET] __ALIGN_END;
__ALIGN_BEGIN static uint8_t tx_packet[PACKET] __ALIGN_END;
static volatile uint8_t rx_paused;
static volatile uint8_t begun;
static volatile uint32_t begun_at; /* rx_head at that moment */
static uint8_t line_coding[7] = {0x00, 0xC2, 0x01, 0x00, 0x00, 0x00, 0x08}; /* 115200 8N1 */

static uint32_t rx_free(void) { return RX_SIZE - 1U - ((rx_head - rx_tail) & (RX_SIZE - 1U)); }

static void begin_session(void) {
  begun_at = rx_head;
  begun = 1;
}

static int8_t itf_init(void) {
  USBD_CDC_SetTxBuffer(&usb_dev, tx_packet, 0);
  USBD_CDC_SetRxBuffer(&usb_dev, rx_packet);
  rx_paused = 0; /* the class arms the endpoint next */
  begin_session();
  return USBD_OK;
}

static int8_t itf_deinit(void) {
  begin_session();
  return USBD_OK;
}

static int8_t itf_control(uint8_t cmd, uint8_t *data, uint16_t length) {
  switch (cmd) {
    case CDC_SET_LINE_CODING:
      if (length >= sizeof line_coding) memcpy(line_coding, data, sizeof line_coding);
      begin_session();
      break;
    case CDC_GET_LINE_CODING:
      memcpy(data, line_coding, sizeof line_coding);
      break;
    case CDC_SET_CONTROL_LINE_STATE:
      begin_session();
      break;
    default:
      break;
  }
  return USBD_OK;
}

static int8_t itf_receive(uint8_t *data, uint32_t *size) {
  /* The endpoint is armed only while a whole packet fits. */
  for (uint32_t i = 0; i < *size && rx_free() > 0U; i++) {
    rx_ring[rx_head] = data[i];
    rx_head = (rx_head + 1U) & (RX_SIZE - 1U);
  }
  if (rx_free() >= PACKET) {
    USBD_CDC_ReceivePacket(&usb_dev);
  } else {
    rx_paused = 1;
  }
  return USBD_OK;
}

static int8_t itf_sent(uint8_t *data, uint32_t *size, uint8_t endpoint) {
  (void)data;
  (void)size;
  (void)endpoint;
  return USBD_OK;
}

static USBD_CDC_ItfTypeDef cdc_interface = {itf_init, itf_deinit, itf_control, itf_receive, itf_sent};

int cdc_start(void) {
  if (USBD_Init(&usb_dev, &UpBox_Desc, DEVICE_FS) != USBD_OK) return -1;
  if (USBD_RegisterClass(&usb_dev, &USBD_CDC) != USBD_OK) return -2;
  if (USBD_CDC_RegisterInterface(&usb_dev, &cdc_interface) != USBD_OK) return -3;
  if (USBD_Start(&usb_dev) != USBD_OK) return -4;
  return 0;
}

void cdc_stop(void) {
  USBD_Stop(&usb_dev);
  USBD_DeInit(&usb_dev);
}

/* While rx_paused the endpoint is not armed, so the interrupt cannot run itf_receive meanwhile. */
static void rx_resume(void) {
  if (rx_paused && rx_free() >= PACKET) {
    rx_paused = 0;
    USBD_CDC_ReceivePacket(&usb_dev);
  }
}

int cdc_session_begun(void) {
  if (!begun) return 0;
  __disable_irq();
  begun = 0;
  rx_tail = begun_at;
  __enable_irq();
  tx_tail = tx_head;
  rx_resume();
  return 1;
}

/* A cable that goes shows as a suspend after 3 ms without bus activity. */
int cdc_connected(void) { return usb_dev.dev_state == USBD_STATE_CONFIGURED; }

int cdc_read(void) {
  if (rx_tail == rx_head) return -1;
  const uint8_t c = rx_ring[rx_tail];
  rx_tail = (rx_tail + 1U) & (RX_SIZE - 1U);
  rx_resume();
  return c;
}

static USBD_CDC_HandleTypeDef *ready_class(void) {
  return usb_dev.dev_state == USBD_STATE_CONFIGURED ? (USBD_CDC_HandleTypeDef *)usb_dev.pClassData : NULL;
}

void cdc_poll(void) {
  USBD_CDC_HandleTypeDef *cdc = ready_class();
  if (cdc == NULL || cdc->TxState != 0U) return;
  uint32_t n = 0;
  while (tx_tail != tx_head && n < PACKET - 1U) { /* below 64 bytes no zero-length packet is needed */
    tx_packet[n++] = tx_ring[tx_tail];
    tx_tail = (tx_tail + 1U) & (TX_SIZE - 1U);
  }
  if (n == 0U) return;
  USBD_CDC_SetTxBuffer(&usb_dev, tx_packet, n);
  USBD_CDC_TransmitPacket(&usb_dev);
}

uint32_t cdc_tx_free(void) { return TX_SIZE - 1U - ((tx_head - tx_tail) & (TX_SIZE - 1U)); }

void cdc_write(const char *data, uint32_t size) {
  for (uint32_t i = 0; i < size && cdc_tx_free() > 0U; i++) {
    tx_ring[tx_head] = (uint8_t)data[i];
    tx_head = (tx_head + 1U) & (TX_SIZE - 1U);
  }
}

int cdc_tx_idle(void) {
  const USBD_CDC_HandleTypeDef *cdc = ready_class();
  return cdc == NULL || (tx_head == tx_tail && cdc->TxState == 0U);
}
