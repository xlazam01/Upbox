/* SPDX-License-Identifier: GPL-3.0-or-later */
/* USB CDC byte stream. Nothing here waits for the Host. */
#ifndef USB_CDC_H
#define USB_CDC_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

int cdc_start(void);         /* 0 on success */
void cdc_stop(void);         /* leaves the bus */
void cdc_poll(void);         /* from the main loop: sends what is queued */
int cdc_session_begun(void); /* 1 once after a Host opened the port, changed its settings or the bus was reset.
                                Drops everything received before that and every unsent answer. */
int cdc_connected(void);     /* 0 while the bus is idle: cable out, or the PC asleep */
int cdc_read(void);          /* next byte or -1 */
uint32_t cdc_tx_free(void);
void cdc_write(const char *data, uint32_t size); /* what does not fit is dropped: check cdc_tx_free first */
int cdc_tx_idle(void);       /* 1 when all is sent, or nobody is there to read it */

#ifdef __cplusplus
}
#endif

#endif
