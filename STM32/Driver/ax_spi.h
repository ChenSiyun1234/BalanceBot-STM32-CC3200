/* ax_spi.h - the one SPI bus of the Rev A board.
 *
 * SPI1 (PA5 SCK, PA6 MISO, PA7 MOSI, mode 3) is shared by the W25Q64 flash (chip select PC13)
 * and the ICM-42688 (chip select PA10). A transaction is everything between Begin and End.
 *
 * Begin keeps the control interrupt (priority 6) out until End, by raising BASEPRI, so a
 * transaction started in a task cannot be cut in two by the IMU read in that interrupt. It may be
 * called from a task or from the control interrupt itself. That is also why a transaction has to
 * stay short: at most AX_SPI_MAX_BYTES, with no RTOS call and no waiting for the chip in between.
 */
#ifndef AX_SPI_H
#define AX_SPI_H

#include <stdint.h>

#define AX_SPI_MAX_BYTES 72u   /* 64 us at 9 MHz, and the control interrupt waits that long at worst */

typedef enum { AX_SPI_FLASH = 0, AX_SPI_IMU = 1 } AX_SPI_Device;

/* 0 when the bus is up. Non-zero, with no pin touched, while the board has no battery: on USB
   alone the modules have no supply and a driven pin would feed them. Call again later. */
uint8_t AX_SPI_Init(void);

/* The fastest rate the prescaler offers that is not above max_hz. Kept per device. */
void AX_SPI_SetSpeed(AX_SPI_Device dev, uint32_t max_hz);

void AX_SPI_Begin(AX_SPI_Device dev);   /* control interrupt masked, this device's rate, chip select low */

/* tx NULL sends 0xFF, rx NULL discards. Every byte has a bounded wait; non-zero means it ran out. */
uint8_t AX_SPI_Transfer(const uint8_t *tx, uint8_t *rx, uint16_t len);

void AX_SPI_End(AX_SPI_Device dev);     /* chip select high, control interrupt allowed again */

#endif
