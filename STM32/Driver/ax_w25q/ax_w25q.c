#include "ax_board.h"
#if AX_USE_FLASH
#include "ax_w25q.h"
#include "ax_spi.h"
#include <stddef.h>

static uint32_t capacity;

static int command(uint8_t op, uint32_t addr, const void *tx, void *rx, unsigned len)
{
	uint8_t header[] = {op, addr >> 16, addr >> 8, addr};
	unsigned n = (op == 0x03 || op == 0x02 || op == 0x20) ? 4 : 1;
	if (len > AX_SPI_MAX_BYTES - n) return -1;
	AX_SPI_Begin(AX_SPI_FLASH);
	int failed = AX_SPI_Transfer(header, NULL, n) || (len && AX_SPI_Transfer(tx, rx, len));
	AX_SPI_End(AX_SPI_FLASH);
	return -failed;
}

int AX_W25Q_Release(void)
{
	capacity = 0;
	if (AX_SPI_Init()) return -1;
	AX_SPI_SetSpeed(AX_SPI_FLASH, AX_W25Q_SPI_HZ);
	return command(0xab, 0, NULL, NULL, 0);
}

int AX_W25Q_PowerDown(void)
{
	return command(0xb9, 0, NULL, NULL, 0);
}

int32_t AX_W25Q_Probe(void)
{
	uint8_t id[3];
	capacity = 0;
	if (command(0x9f, 0, NULL, id, 3)) return -1;
	/* EF 40 17 is the Winbond 64 Mbit part. The module may carry another maker's chip;
	   the commands used here are common to them, so only the capacity byte decides.
	   00 and FF mean nothing answered. Stop at the three-byte address limit. */
	if (id[0] != 0x00 && id[0] != 0xff && id[2] >= 0x10 && id[2] <= 0x18)
		capacity = 1u << id[2];
	return capacity;
}

int AX_W25Q_Status(uint8_t *status)
{
	return command(0x05, 0, NULL, status, 1);
}

int AX_W25Q_Busy(void)
{
	uint8_t sr;
	return AX_W25Q_Status(&sr) ? -1 : sr & 1;
}

static int write_enable(void)
{
	uint8_t sr;
	return command(0x06, 0, NULL, NULL, 0) || AX_W25Q_Status(&sr) || (sr & 3) != 2;
}

int AX_W25Q_Program(uint32_t addr, const void *src, unsigned len)
{
	if (!src || !len || addr >= capacity || len > AX_SPI_MAX_BYTES - 4 ||
		(addr & 255) + len > 256 || write_enable()) return -1;
	return command(0x02, addr, src, NULL, len);
}

int AX_W25Q_Erase(uint32_t addr)
{
	if (addr >= capacity || addr % AX_W25Q_SECTOR || write_enable()) return -1;
	return command(0x20, addr, NULL, NULL, 0);
}

int AX_W25Q_Read(uint32_t addr, void *dst, unsigned len)
{
	if (!dst || !len || addr >= capacity || len > capacity - addr) return -1;
	return command(0x03, addr, NULL, dst, len);
}
#endif
