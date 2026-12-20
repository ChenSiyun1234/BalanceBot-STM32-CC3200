/* cc -O1 -ISTM32/Robot -ISTM32/Driver tools/host_tests/test_w25q_log.c -lm -o t && ./t */
#undef NDEBUG
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define AX_BOARD 1
#define AX_USE_FLASH 1
#include "w25q_log_stubs.h"
#include "../../STM32/Driver/ax_w25q/ax_w25q.c"
#include "../../STM32/Driver/ax_w25q/ax_log.c"

typedef struct { uint32_t word[5]; } Sample;
enum { PER_SECTOR = 2 + 63 * 3, RETAINED = BYTES / 4096 - 1 };
static unsigned cuts, programs, erases;

static Sample sample(unsigned n)
{
    return (Sample){{n, ~n, 0, UINT32_MAX, n * 1234567u}};
}

static void append(unsigned n)
{
    Sample s = sample(n);
    assert(AX_LOG_Append(&s));
}

static int drain(void)
{
    for (unsigned i = 0; i < 20000; ++i)
    {
        now += 2;
        unsigned before = selects, cost = AX_LOG_ServiceCost();
        int rc = AX_LOG_Service(now);
        assert(cost && cost <= 3 && selects - before <= cost);
        if (rc != AX_LOG_PENDING) return rc;
    }
    assert(0);
    return -1;
}

static void mount_log(void)
{
    chip = (struct Chip){0};
    assert(AX_LOG_Mount(sizeof(Sample), now) == AX_LOG_PENDING);
    assert(drain() == AX_LOG_IDLE);
}

static void check(unsigned first, unsigned end, int sessions)
{
    AX_LOG_Rewind();
    for (unsigned i = 0; i < 2 * BYTES / sizeof(Sample); ++i)
    {
        Sample got;
        uint32_t session;
        int rc = AX_LOG_Next(&session, &got);
        if (rc == AX_LOG_PENDING) continue;
        if (rc == AX_LOG_IDLE)
        {
            assert(first == end);
            return;
        }
        assert(rc == AX_LOG_RECORD && first < end);
        assert(session == (sessions ? first + 1 : 1));
        Sample expected = sample(first++);
        assert(!memcmp(&got, &expected, sizeof got));
    }
    assert(0);
}

static void commands(void)
{
    uint8_t data[69] = {0};
    battery = 0;
    assert(AX_LOG_Mount(20, now) == AX_LOG_IO && !AX_LOG_Append(data));
    battery = 1;
    assert(!AX_W25Q_Release());
    ++now;
    id[2] = 0x17;
    assert(AX_W25Q_Probe() == 8388608);
    id[2] = 0x19;
    assert(!AX_W25Q_Probe());
    id[2] = 0x10;
    assert(AX_W25Q_Probe() == BYTES);
    assert(AX_W25Q_Read(0, data, 69) && AX_W25Q_Read(BYTES - 1, data, 2));
    assert(AX_W25Q_Program(255, data, 2) && AX_W25Q_Program(0, data, 69));
    assert(AX_W25Q_Erase(1));
    assert(!AX_W25Q_Program(0, data, 68));
    assert(AX_W25Q_Busy() == 1 && AX_W25Q_Erase(0));
    now += program_ms;
    assert(!AX_W25Q_Busy() && !chip.wel);
    memset(data, 0xff, 68);
    assert(!AX_W25Q_Program(0, data, 68));
    now += program_ms;
    assert(!AX_W25Q_Read(0, data, 68) && !data[0] && !data[67]);
    assert(!AX_W25Q_PowerDown() && chip.sleep);
    ++now;
    assert(!AX_W25Q_Release() && !chip.sleep);
    id[0] = 0;
    assert(AX_LOG_Mount(20, now) == AX_LOG_PENDING && drain() == AX_LOG_ID);
    id[0] = 0xef;
    bus_error = 1;
    assert(AX_LOG_Mount(20, now) == AX_LOG_IO);
    bus_error = 0;
    assert(AX_LOG_Mount(0, now) == AX_LOG_FORMAT && AX_LOG_Mount(49, now) == AX_LOG_FORMAT);
}

/* Fork the running image at every service boundary, including busy polls.
   Compare to the producer's sequence, then restore it to advance one step. */
static void cut(unsigned expected, int wiping)
{
    static uint8_t backup[BYTES];
    struct Chip saved = chip;
    uint32_t clock = now;
    unsigned char state[sizeof logbook];
    uint8_t enabled = online;
    memcpy(state, &logbook, sizeof state);
    memcpy(backup, nor, BYTES);
    if (chip.busy == 2) ++programs;
    if (chip.busy == 0x20) ++erases;
    ++cuts;
    finish(1);
    mount_log();
    unsigned sectors = (expected + PER_SECTOR - 1) / PER_SECTOR;
    unsigned first = sectors > RETAINED ? (sectors - RETAINED) * PER_SECTOR : 0;
    check(first, expected, 0);
    if (!wiping && saved.busy == 2)
    {
        /* The last bit can land before the task gets to see BUSY clear. */
        memcpy(nor, backup, BYTES);
        chip = saved;
        finish(0);
        mount_log();
        unsigned end = expected + saved.payload[60];
        sectors = (end + PER_SECTOR - 1) / PER_SECTOR;
        check(sectors > RETAINED ? (sectors - RETAINED) * PER_SECTOR : 0, end, 0);
    }
    memcpy(nor, backup, BYTES);
    memcpy(&logbook, state, sizeof state);
    online = enabled;
    now = clock;
    chip = saved;
}

static void power_cuts(void)
{
    memset(nor, 0xff, BYTES);
    now = UINT32_MAX - 12;
    mount_log();
    check(0, 0, 0);
    unsigned sent = 0;
    while (sent < (RETAINED + 3) * PER_SECTOR)
    {
        unsigned batch = sent % PER_SECTOR ? 3 : 2;
        for (unsigned i = 0; i < batch; ++i) append(sent++);
        cut(sent - batch, 0);
        int rc;
        do
        {
            now += 2;
            rc = AX_LOG_Service(now);
            assert(rc >= 0);
            cut(AX_LOG_Committed(), 0);
        } while (rc != AX_LOG_IDLE);
        assert(AX_LOG_Committed() == sent && !AX_LOG_Dropped());
    }
    assert(programs && erases);
    check(3 * PER_SECTOR, sent, 0);
    assert(AX_LOG_EraseAll() == AX_LOG_PENDING);
    int rc;
    do
    {
        now += 2;
        rc = AX_LOG_Service(now);
        assert(rc >= 0);
        cut(logbook.wipe_left || !logbook.found ? 0 : sent, 1);
    } while (rc != AX_LOG_IDLE);
    for (unsigned i = 0; i < BYTES; ++i) assert(nor[i] == 0xff);
    append(0);
    assert(!drain());
    mount_log();
    check(0, 1, 0);
}

static void sessions_and_faults(void)
{
    for (unsigned i = 1; i < 50; ++i)
    {
        append(i);
        assert(!drain());
        mount_log();
        check(i + 1 > RETAINED ? i + 1 - RETAINED : 0, i + 1, 1);
    }
    assert(AX_LOG_Mount(7, now) == AX_LOG_PENDING && drain() == AX_LOG_FORMAT);
    mount_log();
    protect = 1;
    append(50);
    assert(drain() == AX_LOG_IO);
    protect = 0;
    mount_log();
    ignore_write = 1;
    append(50);
    assert(drain() == AX_LOG_IO);
    ignore_write = 0;
    mount_log();
    append(50);
    assert(AX_LOG_Service(now) == AX_LOG_PENDING && chip.busy == 0x20);
    stuck = 1;
    assert(drain() == AX_LOG_TIMEOUT && !AX_LOG_Append(NULL));
    stuck = 0;
    mount_log();
    append(50);
    append(51);
    while (chip.busy != 2)
    {
        now += 2;
        assert(AX_LOG_Service(now) == AX_LOG_PENDING);
    }
    stuck = 1;
    now += 4;
    assert(AX_LOG_Service(now) == AX_LOG_PENDING);   /* past the datasheet maximum, inside the doubled limit */
    now += 4;
    assert(AX_LOG_Service(now) == AX_LOG_TIMEOUT);
    stuck = 0;
    mount_log();
    check(50 - RETAINED, 50, 1);
}

static void sizes(void)
{
    uint8_t record[48], got[48];
    for (unsigned size = 1; size <= sizeof record; ++size)
    {
        memset(nor, 0xff, BYTES);
        assert(AX_LOG_Mount(size, now) == AX_LOG_PENDING && !drain());
        for (unsigned i = 0; i < 80; ++i)
        {
            memset(record, i, size);
            assert(AX_LOG_Append(record));
            if (i % 20 == 19) assert(!drain());
        }
        assert(AX_LOG_Mount(size, now) == AX_LOG_PENDING && !drain());
        AX_LOG_Rewind();
        unsigned n = 0;
        uint32_t session;
        for (;;)
        {
            int rc = AX_LOG_Next(&session, got);
            if (rc == AX_LOG_IDLE) break;
            if (rc == AX_LOG_PENDING) continue;
            assert(rc == AX_LOG_RECORD && session == 1 && n < 80);
            memset(record, n++, size);
            assert(!memcmp(got, record, size));
        }
        assert(n == 80);
    }
}

static void stream(void)
{
    memset(nor, 0xff, BYTES);
    mount_log();
    erase_ms = 45;
    program_ms = 1;
    for (unsigned ms = 0; ms < 10000; ++ms, ++now)
    {
        if (!(ms % 5)) append(ms / 5);
        if (!(ms % 2)) assert(AX_LOG_Service(now) >= 0);
    }
    assert(!drain() && AX_LOG_Committed() == 2000 && !AX_LOG_Dropped());
    mount_log();
    check(0, 2000, 0);
    erase_ms = 400;
    unsigned accepted = 0;
    for (unsigned ms = 0; ms < 400; ++ms, ++now)
    {
        Sample s = sample(ms);
        if (!(ms % 5)) accepted += AX_LOG_Append(&s);
        if (!(ms % 2)) assert(AX_LOG_Service(now) >= 0);
    }
    assert(accepted == 50 && AX_LOG_Dropped() == 30);
    /* The first two slots stay occupied through erase verification and program. */
    for (unsigned ms = 400; ms <= 532; ++ms, ++now)
    {
        Sample s = sample(ms);
        if (!(ms % 5)) assert(!AX_LOG_Append(&s));
        if (!(ms % 2)) assert(AX_LOG_Service(now) >= 0);
    }
    assert(AX_LOG_Committed() == 2 && AX_LOG_Dropped() == 57);
    assert(!drain() && AX_LOG_Committed() == 50);
}

int main(void)
{
    commands();
    power_cuts();
    sessions_and_faults();
    sizes();
    stream();
    printf("w25q_log OK: %u cuts (%u program, %u erase), wrap, wipe, sizes 1-48, 50 sessions, faults, 200 Hz, drops 30 during erase / 57 through verify\n",
           cuts, programs, erases);
    return 0;
}
