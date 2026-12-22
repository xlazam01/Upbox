// SPDX-License-Identifier: GPL-3.0-or-later
// USB descriptors: pid.codes 1209:0001 (shared TEST pid, as OpenWheel and AstroUniBoard), so
// dfu_flash.py (Astro tools repo, tools/dfu_flash.py) finds the board by its USB serial.

#include "usbd_desc.h"

#include "usbd_core.h"
#include "usbd_def.h"
#include "usbd_conf.h"

#define USBD_VID 0x1209
#define USBD_PID 0x0001
#define USBD_LANGID_STRING 0x0409
#define USBD_MANUFACTURER_STRING "UpBox"
#define USBD_PRODUCT_STRING "UpBox Bring-up Console"
#define USBD_CONFIGURATION_STRING "CDC Config"
#define USBD_INTERFACE_STRING "CDC Interface"
#define USB_SIZ_STRING_SERIAL 0x1A

static uint8_t *dev_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *langid_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *manufacturer_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *product_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *serial_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *config_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *interface_desc(USBD_SpeedTypeDef speed, uint16_t *length);

USBD_DescriptorsTypeDef UpBox_Desc = {
    dev_desc, langid_desc, manufacturer_desc, product_desc, serial_desc, config_desc, interface_desc,
};

__ALIGN_BEGIN static uint8_t device_desc[USB_LEN_DEV_DESC] __ALIGN_END = {
    0x12,                  // bLength
    USB_DESC_TYPE_DEVICE,  // bDescriptorType
    0x00, 0x02,            // bcdUSB 2.00
    0x02,                  // bDeviceClass: CDC
    0x02,                  // bDeviceSubClass
    0x00,                  // bDeviceProtocol
    USB_MAX_EP0_SIZE,      // bMaxPacketSize
    LOBYTE(USBD_VID), HIBYTE(USBD_VID),
    LOBYTE(USBD_PID), HIBYTE(USBD_PID),
    0x00, 0x02,            // bcdDevice 2.00
    USBD_IDX_MFC_STR, USBD_IDX_PRODUCT_STR, USBD_IDX_SERIAL_STR,
    USBD_MAX_NUM_CONFIGURATION,
};

__ALIGN_BEGIN static uint8_t langid[USB_LEN_LANGID_STR_DESC] __ALIGN_END = {
    USB_LEN_LANGID_STR_DESC, USB_DESC_TYPE_STRING, LOBYTE(USBD_LANGID_STRING), HIBYTE(USBD_LANGID_STRING),
};

__ALIGN_BEGIN static uint8_t str_desc[USBD_MAX_STR_DESC_SIZ] __ALIGN_END;
__ALIGN_BEGIN static uint8_t serial_str[USB_SIZ_STRING_SERIAL] __ALIGN_END = {USB_SIZ_STRING_SERIAL,
                                                                             USB_DESC_TYPE_STRING};

static uint8_t *dev_desc(USBD_SpeedTypeDef speed, uint16_t *length) {
  (void)speed;
  *length = sizeof(device_desc);
  return device_desc;
}
static uint8_t *langid_desc(USBD_SpeedTypeDef speed, uint16_t *length) {
  (void)speed;
  *length = sizeof(langid);
  return langid;
}
static uint8_t *manufacturer_desc(USBD_SpeedTypeDef speed, uint16_t *length) {
  (void)speed;
  USBD_GetString((uint8_t *)USBD_MANUFACTURER_STRING, str_desc, length);
  return str_desc;
}
static uint8_t *product_desc(USBD_SpeedTypeDef speed, uint16_t *length) {
  (void)speed;
  USBD_GetString((uint8_t *)USBD_PRODUCT_STRING, str_desc, length);
  return str_desc;
}
static uint8_t *config_desc(USBD_SpeedTypeDef speed, uint16_t *length) {
  (void)speed;
  USBD_GetString((uint8_t *)USBD_CONFIGURATION_STRING, str_desc, length);
  return str_desc;
}
static uint8_t *interface_desc(USBD_SpeedTypeDef speed, uint16_t *length) {
  (void)speed;
  USBD_GetString((uint8_t *)USBD_INTERFACE_STRING, str_desc, length);
  return str_desc;
}

// Serial: the same 12 hex digits as the ROM DFU bootloader and stm32duino
// (UID0 + UID2 as 8 digits, then the top 16 bits of UID1).
void upbox_usb_serial(char *out12) {
  uint32_t w0 = HAL_GetUIDw0() + HAL_GetUIDw2();
  uint32_t w1 = HAL_GetUIDw1() >> 16;
  static const char hex[] = "0123456789ABCDEF";
  for (int i = 0; i < 8; i++) out12[i] = hex[(w0 >> (28 - 4 * i)) & 0xF];
  for (int i = 0; i < 4; i++) out12[8 + i] = hex[(w1 >> (12 - 4 * i)) & 0xF];
  out12[12] = '\0';
}

static uint8_t *serial_desc(USBD_SpeedTypeDef speed, uint16_t *length) {
  (void)speed;
  char s[13];
  upbox_usb_serial(s);
  for (int i = 0; i < 12; i++) {
    serial_str[2 + 2 * i] = (uint8_t)s[i];
    serial_str[3 + 2 * i] = 0;
  }
  *length = USB_SIZ_STRING_SERIAL;
  return serial_str;
}
