// SPDX-License-Identifier: GPL-3.0-or-later
#ifndef USBD_DESC_H
#define USBD_DESC_H

#ifdef __cplusplus
extern "C" {
#endif

#include "usbd_def.h"

extern USBD_DescriptorsTypeDef UpBox_Desc;

// The board's USB serial (12 hex digits + NUL), as the ROM DFU bootloader reports it.
void upbox_usb_serial(char *out12);

#ifdef __cplusplus
}
#endif

#endif  // USBD_DESC_H
