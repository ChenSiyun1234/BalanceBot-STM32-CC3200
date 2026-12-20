#include "ax_board.h"
#if AX_USE_ICM42688

#include "ax_attitude.h"
#include <math.h>
#include <stdlib.h>

#define DT 0.005f
#define TAU 0.5f
#define DEG (180.0f / 3.14159265f)
#define BIAS_SAMPLES 100

/* Still for the first half second only. Assume <2 dps on each axis,
   within 5% of 1 g and <0.02 g change per axis even on a slow tilt.
   Detected motion leaves all biases zero. Slow steady yaw can pass this test. */
static void learn_bias(AX_Attitude *s, const int16_t gyro[3], const int16_t acc[3])
{
	uint32_t norm2 = 0;
	for (int i = 0; i < 3; ++i)
	{
		if (!s->samples) s->first[i] = acc[i];
		if (abs(gyro[i]) > 32 || abs(acc[i] - s->first[i]) > AX_ACCEL_1G / 50)
			s->moving = 1;
		norm2 += (uint32_t)(acc[i] * acc[i]);
		s->sum[i] += gyro[i];
	}
	if (norm2 < 15565u * 15565u || norm2 > 17203u * 17203u)
		s->moving = 1;
	if (++s->samples == BIAS_SAMPLES && !s->moving)
	{
		for (int i = 0; i < 3; ++i)
			s->bias[i] = s->sum[i] * (1.0f / BIAS_SAMPLES);
		s->deg[2] = 0.0f;
	}
}

static float wrap(float deg)
{
	if (deg >= 180.0f) return deg - 360.0f;
	if (deg < -180.0f) return deg + 360.0f;
	return deg;
}

/* Gravity gives roll and pitch at rest. Near upright the body rates
   approximate the Euler rates. For either tilt, integrate rate w and
   correct drift with (gravity angle a - estimate h) / tau.
   h' = w + (a-h)/tau gives low pass 1/(1+s*tau) on a and the complementary
   high pass s*tau/(1+s*tau) on integrated gyro. tau = 0.5 s (~0.32 Hz)
   keeps wheel transients mostly out but limits residual b dps to b*tau deg.
   Backward Euler gives h = p*(h_old + dt*w) + (1-p)*a, p = tau/(tau+dt).
   Level forward acceleration f adds +f on x. This looks like -atan(f/g)
   pitch, so after n samples the false tilt is -atan(f/g)*(1-p^n).
   It decays by p per sample afterwards. Yaw has no gravity correction. */
void AX_Attitude_Update(AX_Attitude *s, const int16_t gyro[3], const int16_t acc[3],
			int16_t angle[3])
{
	float x = acc[0], y = acc[1], z = acc[2];
	float tilt[2] = {
		(y || z) ? atan2f(y, z) * DEG : s->deg[0],
		atan2f(-x, sqrtf(y*y + z*z)) * DEG
	};

	uint8_t first = !s->samples;
	if (s->samples < BIAS_SAMPLES) learn_bias(s, gyro, acc);

	for (int i = 0; i < 3; ++i)
	{
		float predicted = s->deg[i] + (gyro[i] - s->bias[i]) * (DT / AX_GYRO_DPS);
		if (first && i < 2)
			predicted = tilt[i];
		else if (i < 2)
			predicted += (DT / (TAU + DT)) * wrap(tilt[i] - predicted);
		s->deg[i] = wrap(predicted);
		angle[i] = (int16_t)(s->deg[i] * 100.0f);
	}
}

#endif
