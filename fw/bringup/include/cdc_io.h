// SPDX-License-Identifier: GPL-3.0-or-later
#ifndef CDC_IO_H
#define CDC_IO_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

int cdc_init(void);   // 0 on success
void cdc_stop(void);  // detach from the bus (before a reset into DFU)
int cdc_read(void);   // next byte or -1
void cdc_write(const uint8_t *buf, uint32_t len);
void cdc_poll(void);  // call from the main loop: sends what is queued
void cdc_flush(uint32_t timeout_ms);
int cdc_configured(void);
int cdc_port_opened(void);  // 1 once after a host opened the port (line coding / control line state)

#ifdef __cplusplus
}
#endif

#endif  // CDC_IO_H
