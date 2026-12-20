/* cc -O1 -ISTM32/Robot -ISTM32/Driver tools/host_tests/test_icm42688.c -lm -o t && ./t */
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <string.h>

#define AX_BOARD 1
#define AX_USE_ICM42688 1
#include "../../STM32/Driver/ax_icm42688/ax_icm42688.h"
/* Exercise a quarter turn while the real mounting is unknown. */
#undef AX_ICM42688_MOUNT
#define AX_ICM42688_MOUNT {{0,-1,0}, {1,0,0}, {0,0,1}}
#include "../../STM32/Driver/ax_icm42688/ax_attitude.c"
#include "../../STM32/Driver/ax_icm42688/ax_icm42688.c"

static struct {
    uint8_t reg[5][128], bank, powered, irq, selected, phase, cmd;
    unsigned ms, reset_ms, start_ms, speed, bursts;
    int timeout, ignore;
} chip;

static void reset_chip(void)
{
    memset(chip.reg, 0, sizeof chip.reg);
    chip.bank = 0;
    chip.reg[0][0x75] = 0x47;
    chip.reg[0][0x2d] = chip.reg[0][0x64] = chip.reg[0][0x65] = 0x10;
    chip.reg[0][0x4f] = chip.reg[0][0x50] = 6;
    chip.reg[0][0x52] = 0x11;
    chip.start_ms = 0;
}

uint8_t AX_ICM42688_Powered(void) { return chip.powered; }

void AX_ICM42688_Wait(uint16_t ms)
{
    assert(!chip.selected);
    chip.ms += ms;
}

void AX_ICM42688_EnableIRQ(void)
{
    assert(chip.powered && !chip.selected && chip.reset_ms && chip.start_ms);
    assert(!chip.bank && chip.reg[0][0x65] == 8);
    chip.irq = 1;
}

uint8_t AX_SPI_Init(void)
{
    assert(chip.powered && !chip.selected);
    return 0;
}

void AX_SPI_SetSpeed(AX_SPI_Device dev, uint32_t speed)
{
    assert(dev == AX_SPI_IMU && speed == 1000000);
    chip.speed = speed;
}

void AX_SPI_Begin(AX_SPI_Device dev)
{
    assert(chip.powered && chip.speed && !chip.selected && dev == AX_SPI_IMU);
    assert(chip.ms > chip.reset_ms);
    chip.selected = 1;
    chip.phase = 0;
}

static void write_reg(uint8_t reg, uint8_t value)
{
    if (reg == 0x76) {
        assert(value < 5);
        chip.bank = value;
        return;
    }
    assert(chip.bank == 0);
    uint8_t *r = chip.reg[0];
    if (reg == chip.ignore) return;
    if (reg == 0x11) {
        assert(value == 1 && r[0x75] == 0x47 && !(r[0x2d] & 0x10));
        reset_chip();
        chip.reset_ms = chip.ms;
        return;
    }
    assert(chip.reset_ms && !(r[0x2d] & 0x10));
    if (reg == 0x4e) {
        assert(value == 0x0f && r[0x4f] == 7 && r[0x50] == 0x67 && r[0x52] == 0x33);
        chip.start_ms = chip.ms;
    } else if (reg == 0x65) {
        assert(chip.start_ms && chip.ms - chip.start_ms >= 45);
        assert(value == 8 && r[0x14] == 2 && !r[0x64] && r[0x4e] == 0x0f);
    } else {
        assert(!chip.start_ms);
        assert(reg == 0x14 || reg == 0x64 || reg == 0x4f || reg == 0x50 || reg == 0x52);
    }
    r[reg] = value;
}

uint8_t AX_SPI_Transfer(const uint8_t *tx, uint8_t *rx, uint16_t len)
{
    assert(chip.selected && ++chip.phase <= 2);
    if (chip.phase == chip.timeout) return 1;
    if (chip.phase == 1) {
        assert(tx && !rx && len == 1);
        chip.cmd = *tx;
    } else if (chip.cmd & 0x80) {
        uint8_t reg = chip.cmd & 0x7f;
        assert(!tx && rx && len + 1 <= (int)AX_SPI_MAX_BYTES);
        if (reg == 0x1f) {
            assert(chip.irq && !chip.bank && len == 15);
            ++chip.bursts;
        } else {
            assert(len == 1);
        }
        memcpy(rx, chip.reg[chip.bank] + reg, len);
        if (reg + len == 0x2e) chip.reg[chip.bank][0x2d] = 0;
    } else {
        assert(tx && !rx && len == 1);
        write_reg(chip.cmd, *tx);
    }
    return 0;
}

void AX_SPI_End(AX_SPI_Device dev)
{
    assert(dev == AX_SPI_IMU && chip.selected);
    assert(chip.phase == 2 || chip.timeout == 1);
    chip.selected = 0;
}

static void test_chip(void)
{
    int16_t out[9] = {0}, old[9];
    int16_t *g = out, *a = out + 3, *h = out + 6;
    uint8_t *r = chip.reg[0];

    reset_chip();
    assert(AX_ICM42688_Init() && !chip.speed);
    chip.powered = 1;
    chip.timeout = 1;
    assert(AX_ICM42688_Init() && !chip.selected);
    chip.timeout = 0;
    r[0x75] = 0x46;
    assert(AX_ICM42688_Init() && !chip.reset_ms);
    r[0x75] = 0x47;
    chip.ignore = 0x11;
    assert(AX_ICM42688_Init() && !chip.reset_ms);
    chip.ignore = 0x64;
    assert(AX_ICM42688_Init() && !chip.irq && !ax_icm_ready);
    assert(!AX_ICM42688_GetData(g, a, h));

    chip.ignore = 0;
    chip.bank = 3;
    assert(!AX_ICM42688_Init() && chip.irq && ax_icm_ready);
    const uint8_t sample[] = {0xfe,0xdc, 0x01,0x23, 0x40,0x00, 0x80,0x02, 0x7f,0xff, 0xff,0xff};
    memcpy(r + 0x1f, sample, sizeof sample);
    r[0x2d] = 0x28;
    assert(AX_ICM42688_GetData(g, a, h) && chip.bursts == 1);
    assert(a[0] == -291 && a[1] == -292 && a[2] == 16384);
    assert(g[0] == -32767 && g[1] == -32766 && g[2] == -1);
    assert(abs(h[0] + 102) <= 1 && abs(h[1] - 101) <= 1);
    memcpy(old, out, sizeof old);
    assert(!AX_ICM42688_GetData(g, a, h));  /* status was cleared */
    r[0x2d] = 8;
    chip.timeout = 2;
    assert(!AX_ICM42688_GetData(g, a, h) && !chip.selected);
    chip.timeout = 0;
    r[0x26] = 0;
    assert(!AX_ICM42688_GetData(g, a, h));  /* invalid gyro */
    memset(r + 0x1f, 0xff, 15);
    assert(!AX_ICM42688_GetData(g, a, h));
    memset(r + 0x1f, 0, 15);
    assert(!AX_ICM42688_GetData(g, a, h));
    chip.powered = 0;
    assert(!AX_ICM42688_GetData(g, a, h) && !memcmp(old, out, sizeof old));
    assert(AX_ICM42688_Init() && !ax_icm_ready);
    chip.powered = 1;
    assert(!AX_ICM42688_Init() && !attitude.samples);
    r[0x23] = 0x40;
    r[0x2d] = 8;
    assert(AX_ICM42688_GetData(g, a, h));
    assert(!h[0] && !h[1] && !h[2]);
    assert(!AX_ICM42688_GetData(g, a, h));
    assert(attitude.moving);
}

static const int16_t level[] = {0, 0, 16384}, zero[3] = {0};
static const int16_t tilted[] = {-8192, 0, 14189};
static int16_t angle[3];

static void run(AX_Attitude *s, int n, const int16_t *g, const int16_t *a)
{
    for (int i = 0; i < n; ++i) AX_Attitude_Update(s, g, a, angle);
}

static void test_bias(void)
{
    AX_Attitude s = {0};
    const int16_t bias[] = {-5, 12, 8};
    run(&s, 99, bias, tilted);
    assert(!s.bias[1]);
    run(&s, 1, bias, tilted);
    for (int i = 0; i < 3; ++i) assert(s.bias[i] == bias[i]);
    run(&s, 700, bias, tilted);
    assert(abs(angle[1] - 3000) <= 1 && !angle[2]);

    s = (AX_Attitude){0};
    run(&s, 1, bias, level);
    run(&s, 100, bias, tilted);
    assert(s.moving && !s.bias[1]);
    s = (AX_Attitude){0};
    run(&s, 100, bias, (int16_t[]){0, 0, 20000});
    assert(s.moving && !s.bias[1]);

    s = (AX_Attitude){0};
    run(&s, 1200, (int16_t[]){0, 82, 0}, level);
    assert(s.moving && !s.bias[1]);
    assert(fabs(s.deg[1] - 5.0 * 0.5) < 0.001);
}

static void test_tilt(void)
{
    AX_Attitude s = {0};
    const double rad = 3.141592653589793 / 180;
    const double decay = pow(100.0 / 101.0, 100);
    run(&s, 1, zero, tilted);
    assert(abs(angle[1] - 3000) <= 1);
    run(&s, 100, zero, level);
    assert(fabs(s.deg[1] - 30 * decay) < 0.003);
    run(&s, 1000, zero, level);
    assert(!angle[1]);

    double error = -atan(0.5) / rad * (1 - decay);
    run(&s, 100, zero, (int16_t[]){8192, 0, 16384});
    assert(fabs(s.deg[1] - error) < 0.001);
    run(&s, 100, zero, level);
    assert(fabs(s.deg[1] - error * decay) < 0.001);

    for (int axis = 0; axis < 2; ++axis) {
        s = (AX_Attitude){0};
        run(&s, 100, zero, level);
        int16_t g[3] = {0};
        g[axis] = 656;
        for (int i = 1; i <= 200; ++i) {
            double t = 0.2 * i * rad;
            int16_t a[3] = {0, 0, lround(16384 * cos(t))};
            a[1-axis] = lround((axis ? -16384 : 16384) * sin(t));
            run(&s, 1, g, a);
            assert(abs(angle[axis] - 20*i) <= 1 && !angle[1-axis]);
        }
    }
    s = (AX_Attitude){0};
    run(&s, 400, (int16_t[]){0, 0, 1640}, level);
    assert(abs(angle[2] + 16000) <= 1);
    run(&s, 800, (int16_t[]){0, 0, -1640}, level);
    assert(abs(angle[2] - 16000) <= 1);
}

int main(void)
{
    test_chip();
    test_bias();
    test_tilt();
    puts("ICM42688 OK: power/retry, reset, 200 Hz LN, INT1, burst/axes/faults, bias, tilt, rotation, acceleration, yaw wrap");
    return 0;
}
