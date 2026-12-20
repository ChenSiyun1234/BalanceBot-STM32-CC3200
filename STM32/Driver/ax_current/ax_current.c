#include "ax_board.h"
#if AX_USE_CURRENT
#include "ax_current.h"
#include "ax_vin.h"

/* STM32F103x8/B datasheet, 12-bit ADC characteristics: 239.5 + 12.5 cycles
   at 12 MHz = 21 us. Long acquisition for the VIN divider. The 1k/10 nF
   filters (10 us) run continuously and have 63 us between samples.
   46 scans take 2898 us (57.96 PWM periods). The phase walks by 13/50
   cycle per scan, nearly cancelling the fundamental over this window.
   Assume motor L/R = 0.3 to 1 ms. Shorter means more ripple and aliased
   harmonics: check against a meter across duty before relying on the mean. */
#define WINDOW_US (63u * AX_CURRENT_FRAMES)
#define LIMIT_WINDOWS ((100000u + WINDOW_US - 1u) / WINDOW_US)
#define ZERO_WINDOWS 20u
#define MAX_AGE_CYCLES (2u * WINDOW_US * 72u)

typedef struct
{
	uint32_t sum;
	uint16_t low, high;
} Samples;

typedef struct
{
	uint32_t stamp;
	int16_t a, b;
	uint16_t vin;
	uint8_t flags;
} Reading;

/* Control can preempt DMA. Write the other slot, publish its index last. */
static volatile Reading readings[2];
static volatile uint32_t sequence;

/* The battery reading outlives a spoiled window. Other drivers ask whether their modules have
   power before every access, and a late DMA interrupt must not look like the battery going away. */
#define VIN_HOLD_WINDOWS 35u                /* about 100 ms of spoiled windows */
#define VIN_HOLD_CYCLES  (100000u * 72u)    /* or 100 ms with no window at all */
static volatile uint16_t vin_hold;
static volatile uint8_t vin_spoiled, vin_dead = 1;
static volatile uint32_t vin_seen;

static uint16_t zero_a, zero_b;
static uint8_t over_a, over_b;
static volatile uint8_t requested, accepted;

static void add(Samples *s, uint16_t value)
{
	s->sum += value;
	if (value < s->low) s->low = value;
	if (value > s->high) s->high = value;
}

static uint16_t mean(uint32_t sum, unsigned count)
{
	return (sum + count / 2) / count;
}

static int16_t milliamps(int counts, int trim)
{
	/* 3.3 V / (20 * 25 mohm) = 6600 mA full span. Reduce before multiplying. */
	int n = counts * 44 * trim;
	return (n + (n < 0 ? -13650 : 13650)) / 27300;
}

static uint8_t sustained(int ma, uint8_t *windows)
{
	if (ma >= -AX_CURRENT_LIMIT_MA && ma <= AX_CURRENT_LIMIT_MA)
		*windows = 0;
	else if (*windows < LIMIT_WINDOWS)
		++*windows;
	return *windows == LIMIT_WINDOWS;
}

uint8_t AX_CURRENT_Init(void)
{
	if (!AX_VIN_BatteryPresent()) return 1;
	AX_CURRENT_StartDMA(1);
	return !AX_VIN_BatteryPresent();
}

uint8_t AX_CURRENT_Calibrate(void)
{
	if (!AX_VIN_BatteryPresent()) return 1;
	accepted = 0;
	requested = ZERO_WINDOWS + 1;
	for (unsigned ms = 0; requested && ms < 80; ++ms)
		AX_CURRENT_WaitMs();
	requested = 0;
	return !accepted;
}

static uint8_t quiet(Samples *total, Samples window)
{
	total->sum += window.sum;
	if (window.low < total->low) total->low = window.low;
	if (window.high > total->high) total->high = window.high;
	/* Bring-up limits: within 128 counts of midpoint, 32 counts peak to peak. */
	return total->low >= 1920 && total->high <= 2176 && total->high - total->low <= 32;
}

static void calibrate(Samples a, Samples b)
{
	static Samples total_a, total_b;

	/* Ignore the half that was already filling when asked. */
	if (requested == ZERO_WINDOWS + 1)
	{
		total_a = total_b = (Samples){0, 4095, 0};
		--requested;
		return;
	}

	if (!quiet(&total_a, a) || !quiet(&total_b, b))
	{
		requested = 0;
		return;
	}
	if (--requested == 0)
	{
		zero_a = mean(total_a.sum, ZERO_WINDOWS * AX_CURRENT_FRAMES);
		zero_b = mean(total_b.sum, ZERO_WINDOWS * AX_CURRENT_FRAMES);
		accepted = 1;
	}
}

/* Only the DMA interrupt writes the result. A second boundary while summing
   means the writer may have lapped us, even if it came back to the same half. */
void AX_CURRENT_Window(const volatile uint16_t *raw, uint8_t motors)
{
	Samples a = {0, 4095, 0}, b = a;
	uint32_t sum = 0;
	Reading next = {.stamp = AX_CURRENT_Cycles()};

	vin_seen = next.stamp;
	vin_dead = 0;
	if (!raw) goto spoiled;
	for (unsigned i = 0; i < AX_CURRENT_WORDS; )
	{
		sum += raw[i++];
		if (motors)
		{
			add(&a, raw[i++]);
			add(&b, raw[i++]);
		}
	}
	if (AX_CURRENT_DmaPending()) goto spoiled;
	next.vin = AX_VIN_Convert(mean(sum, motors ? AX_CURRENT_FRAMES : AX_CURRENT_WORDS));
	vin_hold = next.vin;
	vin_spoiled = 0;
	/* A battery reading far above any pack means the three inputs have slipped in the buffer. */
	if (!motors || next.vin <= AX_VIN_PRESENT_MV || next.vin > AX_VIN_MAX_MV ||
	    a.high <= 16 || a.low >= 4079 || b.high <= 16 || b.low >= 4079)
		goto invalid;

	if (next.stamp - readings[sequence & 1].stamp > MAX_AGE_CYCLES)
		goto invalid;
	if (requested) calibrate(a, b);
	if (!zero_a) goto publish;

	next.a = milliamps((int)mean(a.sum, AX_CURRENT_FRAMES) - zero_a, AX_CURRENT_TRIM_A_PER_MILLE);
	next.b = milliamps((int)mean(b.sum, AX_CURRENT_FRAMES) - zero_b, AX_CURRENT_TRIM_B_PER_MILLE);
	next.flags = AX_CURRENT_VALID;
	if (sustained(next.a, &over_a)) next.flags |= AX_CURRENT_OVER_A;
	if (sustained(next.b, &over_b)) next.flags |= AX_CURRENT_OVER_B;
	goto publish;

spoiled:
	if (vin_spoiled < VIN_HOLD_WINDOWS) ++vin_spoiled;
invalid:
	over_a = over_b = 0;
	requested = 0;
publish:
	readings[(sequence + 1) & 1] = next;
	++sequence;
}

static Reading latest(void)
{
	static volatile uint32_t expired;
	uint32_t n = sequence;
	Reading r = readings[n & 1];
	/* A task could have been switched out during the copy. Once more, then give up. */
	if (n != sequence)
	{
		n = sequence;
		r = readings[n & 1];
	}
	if (n != sequence || n == expired) return (Reading){0};
	if (AX_CURRENT_Cycles() - r.stamp > MAX_AGE_CYCLES)
	{
		expired = n;  /* don't revive a stopped stream when CYCCNT wraps */
		return (Reading){0};
	}
	return r;
}

uint16_t AX_VIN_ReadMillivolts(void)
{
	uint32_t seen = vin_seen;   /* read before the clock, so the difference cannot go negative */

	if (vin_dead) return 0;
	if (AX_CURRENT_Cycles() - seen > VIN_HOLD_CYCLES)
	{
		vin_dead = 1;   /* stays so when CYCCNT comes round again; the next window clears it */
		return 0;
	}
	return vin_spoiled < VIN_HOLD_WINDOWS ? vin_hold : 0;
}

uint8_t AX_VIN_BatteryPresent(void)
{
	return AX_VIN_ReadMillivolts() > AX_VIN_PRESENT_MV;
}

uint8_t AX_CURRENT_Read(int16_t *ma_a, int16_t *ma_b)
{
	Reading r = latest();
	*ma_a = r.a;
	*ma_b = r.b;
	return r.flags;
}
#endif
