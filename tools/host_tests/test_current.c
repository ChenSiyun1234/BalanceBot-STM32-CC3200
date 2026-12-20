/* cc -O1 -ISTM32/Robot -ISTM32/Driver tools/host_tests/test_current.c -lm -o t && ./t */
#undef NDEBUG
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define AX_BOARD 1
#define AX_USE_CURRENT 1
#include "../../STM32/Driver/ax_current/ax_current.c"

static uint16_t ring[2][AX_CURRENT_WORDS];
static unsigned half, lap, waits, elapsed;
static uint32_t cycles;
static int rest_a = 2060, rest_b = 2030;
static int stopped, noisy, pins;

uint32_t AX_CURRENT_Cycles(void) { return cycles; }

static void check(unsigned status, int a, int b)
{
    int16_t x = -1, y = -1;
    assert(AX_CURRENT_Read(&x, &y) == status);
    assert(x == a && y == b);
}

uint8_t AX_CURRENT_DmaPending(void)
{
    if (!lap) return 0;
    /* Control reads the previous result while DMA comes back to this half. */
    check(AX_CURRENT_VALID, 161, -161);
    memset(ring[half], 0, sizeof ring[half]);
    half ^= 1;
    lap = 0;
    return 1;
}

static void fill(int vin, int a, int b)
{
    for (unsigned i = 0; i < AX_CURRENT_WORDS; i += 3) {
        ring[half][i] = vin;
        ring[half][i + 1] = a;
        ring[half][i + 2] = b;
    }
}

static void complete(void)
{
    cycles += 2898 * 72;
    AX_CURRENT_Window(ring[half], 1);
    half ^= 1;
}

static void window(int vin, int a, int b)
{
    fill(vin, a, b);
    complete();
}

void AX_CURRENT_WaitMs(void)
{
    ++waits;
    if (stopped) {
        cycles += 72000;
        return;
    }
    elapsed += 1000;
    if (elapsed < 2898) return;
    elapsed -= 2898;
    fill(900, rest_a, rest_b);
    for (unsigned i = 0; i < AX_CURRENT_WORDS; i += 3) {
        int noise = (i & 1) ? 2 : -2;
        ring[half][i + 1] += noise;
        ring[half][i + 2] -= noise;
    }
    if (noisy && waits > 40) ring[half][2] += 45;
    complete();
}

void AX_CURRENT_StartDMA(uint8_t with_motors)
{
    assert(with_motors && AX_VIN_BatteryPresent());
    ++pins;
    window(900, rest_a, rest_b);
}

static void battery(void)
{
    check(0, 0, 0);
    assert(AX_CURRENT_Calibrate() != 0);
    assert(AX_CURRENT_Init() != 0 && pins == 0);
    for (unsigned raw = 0; raw <= 4095; ++raw) {
        unsigned mv = (raw * 36300u + 2047u) / 4095u;
        fill(raw, raw, raw);
        cycles += 2898 * 72;
        AX_CURRENT_Window(ring[half], 0);
        assert(AX_VIN_ReadMillivolts() == mv);
        assert(AX_VIN_BatteryPresent() == (mv > 5000));
        if (raw == 564) assert(AX_CURRENT_Init() != 0 && pins == 0);
        if (raw == 565) assert(AX_CURRENT_Init() == 0 && pins == 1);
        window(raw, rest_a, rest_b);
        assert(AX_VIN_ReadMillivolts() == mv);
        assert(AX_VIN_BatteryPresent() == (mv > 5000));
    }
    check(0, 0, 0);
}

static void calibration(void)
{
    rest_a = 2400;
    assert(AX_CURRENT_Calibrate() != 0);
    check(0, 0, 0);
    rest_a = 2060;
    waits = 0;
    assert(AX_CURRENT_Calibrate() == 0);
    assert(waits >= 58 && waits < 80);
    check(AX_CURRENT_VALID, 0, 0);

    rest_a += 30;
    noisy = 1;
    waits = 0;
    assert(AX_CURRENT_Calibrate() != 0 && waits > 40);
    noisy = 0;
    rest_b = 1750;
    assert(AX_CURRENT_Calibrate() != 0);
    rest_a -= 30;
    rest_b = 2030;
    window(900, rest_a, rest_b);
    check(AX_CURRENT_VALID, 0, 0);

    uint32_t last = cycles;
    stopped = 1;
    waits = 0;
    assert(AX_CURRENT_Calibrate() != 0 && waits == 80);
    assert(AX_VIN_BatteryPresent());       /* 80 ms without a window: still held */
    cycles += 30 * 72000;
    assert(!AX_VIN_BatteryPresent());      /* 110 ms: the stream is dead */
    check(0, 0, 0);
    cycles = last + 100;  /* same low bits one counter period later */
    check(0, 0, 0);
    assert(!AX_VIN_BatteryPresent());
    stopped = 0;
    window(900, rest_a, rest_b);
    window(900, rest_a, rest_b);
    check(AX_CURRENT_VALID, 0, 0);
    rest_b = 2040;
    assert(AX_CURRENT_Calibrate() == 0);
    check(AX_CURRENT_VALID, 0, 0);
}

static int sample(int zero, int ma, double us, int noise)
{
    double ripple = 300 * sin(2 * 3.141592653589793 * us / 50);
    return zero + (int)lround((ma + ripple) * 4095 / 6600) + noise;
}

static void ripple(void)
{
    unsigned seed = 1;
    for (int phase = 0; phase < 50; ++phase) {
        for (unsigned j = 0; j < AX_CURRENT_FRAMES; ++j) {
            double us = phase + j * 63;
            seed = 1664525u * seed + 1013904223u;
            int noise = (int)((seed >> 16) % 7) - 3;
            ring[half][3*j] = 900;
            ring[half][3*j+1] = sample(rest_a, 1175, us, noise);
            ring[half][3*j+2] = sample(rest_b, -825, us + 21, -noise);
        }
        complete();
        int16_t a, b;
        assert(AX_CURRENT_Read(&a, &b) == AX_CURRENT_VALID);
        assert(abs(a - 1175) <= 5 && abs(b + 825) <= 5);
    }
}

static void faults(void)
{
    window(900, rest_a + 100, rest_b - 100);
    lap = 1;
    window(900, 3000, 1000);
    check(0, 0, 0);
    assert(AX_VIN_BatteryPresent());       /* one spoiled window does not take the battery away */
    for (int i = 0; i < 33; ++i) AX_CURRENT_Window(NULL, 1);
    assert(AX_VIN_BatteryPresent());
    AX_CURRENT_Window(NULL, 1);
    assert(!AX_VIN_BatteryPresent());      /* 35 in a row do */
    window(900, rest_a, rest_b);
    assert(AX_VIN_BatteryPresent());
    window(1700, rest_a, rest_b);          /* 15.07 V: the inputs must have slipped */
    check(0, 0, 0);
    assert(AX_VIN_ReadMillivolts() == 15070);
    window(1692, rest_a, rest_b);          /* 14.999 V is still a battery */
    check(AX_CURRENT_VALID, 0, 0);
    window(900, rest_a, rest_b);
    check(AX_CURRENT_VALID, 0, 0);
    AX_CURRENT_Window(NULL, 1);
    check(0, 0, 0);
    for (int rail = 0; rail <= 4095; rail += 4095) {
        window(900, rail, rest_b);
        check(0, 0, 0);
        assert(AX_VIN_BatteryPresent());
        window(900, rest_a, rail);
        check(0, 0, 0);
    }
    window(0, 4000, 250);
    check(0, 0, 0);
    assert(!AX_VIN_BatteryPresent());
    window(900, 17, 4078);
    check(AX_CURRENT_VALID, -3293, 3285);
    window(900, rest_a, rest_b);
    check(AX_CURRENT_VALID, 0, 0);
}

static void limit(void)
{
    /* 34 windows = 98.532 ms, 35 = 101.430 ms. Reads don't advance the timer. */
    for (int i = 0; i < 34; ++i) {
        window(900, rest_a + 1900, rest_b - 1900);
        check(AX_CURRENT_VALID, 3062, -3062);
        check(AX_CURRENT_VALID, 3062, -3062);
    }
    window(900, rest_a + 1900, rest_b);
    check(AX_CURRENT_VALID | AX_CURRENT_OVER_A, 3062, 0);
    window(900, rest_a, rest_b);
    check(AX_CURRENT_VALID, 0, 0);
    for (int i = 0; i < 34; ++i) window(900, rest_a, rest_b - 1900);
    window(0, rest_a, rest_b - 1900);
    for (int i = 0; i < 34; ++i) window(900, rest_a, rest_b - 1900);
    check(AX_CURRENT_VALID, 0, -3062);
    window(900, rest_a, rest_b - 1900);
    check(AX_CURRENT_VALID | AX_CURRENT_OVER_B, 0, -3062);
    for (int i = 0; i < 300; ++i) window(900, rest_a, rest_b - 1900);
    check(AX_CURRENT_VALID | AX_CURRENT_OVER_B, 0, -3062);
    window(900, rest_a, rest_b);
    check(AX_CURRENT_VALID, 0, 0);
}

int main(void)
{
    assert(milliamps(4095, 1000) == 6600 && milliamps(-4095, 1000) == -6600);
    assert(milliamps(1365, 1050) == 2310 && milliamps(-1365, 950) == -2090);
    battery();
    calibration();
    ripple();
    faults();
    limit();
    puts("current OK: power retry, VIN 4096 codes, zero/refusal, 20 kHz x 50 phases +/-5 mA, wrap, scale, rails, timeout, 100 ms");
    return 0;
}
