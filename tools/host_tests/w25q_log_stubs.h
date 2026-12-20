/* SPI wire model. The array survives reset, the latch and command do not. */
#ifndef W25Q_LOG_STUBS_H
#define W25Q_LOG_STUBS_H

#include "ax_spi.h"
#include "ax_w25q/ax_w25q.h"

#define BYTES (1u << 16)
static uint8_t nor[BYTES];
static uint32_t now;
static int battery = 1, stuck, bus_error, protect, ignore_write;
static uint8_t id[] = {0xef, 0x40, 0x10};
static unsigned selects;
static unsigned program_ms = 3, erase_ms = 8;

static struct Chip
{
    uint8_t op, wel, sleep, busy, selected, refused;
    unsigned total, len;
    uint32_t addr, started;
    uint8_t payload[68];
} chip;

static void finish(unsigned torn)
{
    if (chip.busy == 0x02)
    {
        for (unsigned i = 0; i < chip.len; ++i)
        {
            uint8_t missing = torn ? (uint8_t)(0x55u << (i % 2)) : 0;
            nor[chip.addr + i] &= chip.payload[i] | missing;
        }
    }
    if (chip.busy == 0x20)
    {
        /* Preserve the old header and some whole pieces on a torn erase. */
        for (unsigned i = 0; i < 4096; ++i)
            if (!torn || (i >= 128 && i % 3)) nor[chip.addr + i] = 0xff;
    }
    chip.busy = chip.wel = 0;
}

uint8_t AX_SPI_Init(void) { return !battery; }

void AX_SPI_SetSpeed(AX_SPI_Device dev, uint32_t hz)
{
    assert(dev == AX_SPI_FLASH && hz == AX_W25Q_SPI_HZ);
}

void AX_SPI_Begin(AX_SPI_Device dev)
{
    assert(dev == AX_SPI_FLASH && !chip.selected);
    ++selects;
    chip.selected = 1;
    chip.total = chip.op = chip.refused = 0;
    if (!stuck && chip.busy && now - chip.started >= (chip.busy == 2 ? program_ms : erase_ms))
        finish(0);
}

uint8_t AX_SPI_Transfer(const uint8_t *tx, uint8_t *rx, uint16_t len)
{
    assert(chip.selected && len && chip.total + len <= AX_SPI_MAX_BYTES);
    if (bus_error || !battery) return 1;
    chip.total += len;
    if (!chip.op)
    {
        assert(tx && !rx);
        chip.op = tx[0];
        chip.refused = ((stuck || chip.busy) && chip.op != 5) || (chip.sleep && chip.op != 0xab);
        if (chip.refused) return 0;
        if (chip.op == 2 || chip.op == 3 || chip.op == 0x20)
        {
            assert(len == 4);
            chip.addr = (tx[1] << 16) | (tx[2] << 8) | tx[3];
            assert(chip.addr < BYTES);
            chip.len = 0;
        }
        else assert(len == 1);
        return 0;
    }
    if (chip.refused)
    {
        if (rx) memset(rx, 0xff, len);
        return 0;
    }
    switch (chip.op)
    {
    case 5:
        assert(rx && len == 1);
        *rx = (stuck || chip.busy) | (chip.wel << 1);
        break;
    case 0x9f:
        assert(rx && len == 3);
        memcpy(rx, id, 3);
        break;
    case 3:
        assert(rx && chip.addr + len <= BYTES);
        memcpy(rx, nor + chip.addr, len);
        break;
    case 2:
        assert(tx && (chip.addr & 255) + len <= 256);
        memcpy(chip.payload, tx, len);
        chip.len = len;
        break;
    default: assert(0);
    }
    return 0;
}

void AX_SPI_End(AX_SPI_Device dev)
{
    assert(chip.selected && dev == AX_SPI_FLASH);
    chip.selected = 0;
    if (chip.refused || bus_error || !battery) return;
    switch (chip.op)
    {
    case 0xab: chip.sleep = 0; break;
    case 0xb9: chip.sleep = 1; break;
    case 6: chip.wel = !protect; break;
    case 2:
    case 0x20:
        if (!chip.wel || ignore_write) return;
        if (chip.op == 2) assert(chip.len);
        else assert(!(chip.addr & 4095));
        chip.started = now;
        chip.busy = chip.op;
        break;
    case 3: case 5: case 0x9f: break;
    default: assert(0);
    }
}
#endif
