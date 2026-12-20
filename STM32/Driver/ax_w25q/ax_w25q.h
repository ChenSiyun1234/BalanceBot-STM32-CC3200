#ifndef AX_W25Q_H
#define AX_W25Q_H

#include <stdint.h>

#define AX_W25Q_SECTOR 4096u
/* Half of what the bus can do, for the first bring-up of a module on a socket. */
#define AX_W25Q_SPI_HZ 9000000u
/* W25Q64JV section 9.6, tPP and tSE maxima. */
#define AX_W25Q_PP_MS 3u
#define AX_W25Q_SE_MS 400u

/* One owner. After release or power-down allow 3 us before the next command.
   Probe returns bytes, 0 for an unsupported ID, -1 for bus failure.
   Busy returns 1 while working. Other calls return 0 on success, -1 on error. */
int AX_W25Q_Release(void);
int AX_W25Q_PowerDown(void);
int32_t AX_W25Q_Probe(void);
int AX_W25Q_Status(uint8_t *status);
int AX_W25Q_Busy(void);
/* Poll Busy before the next command. Program one erased piece within a page.
   Read and program take at most 68 bytes. Erase takes a sector base address. */
int AX_W25Q_Program(uint32_t addr, const void *src, unsigned len);
int AX_W25Q_Erase(uint32_t addr);
int AX_W25Q_Read(uint32_t addr, void *dst, unsigned len);

#endif
