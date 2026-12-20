#ifndef AX_ATTITUDE_H
#define AX_ATTITUDE_H

#include <stdint.h>

/* DS-000347 rev 1.8, Tables 1 and 2, +/-2000 dps and +/-2 g. */
#define AX_ACCEL_1G 16384
#define AX_GYRO_DPS 16.4f

typedef struct {
	float deg[3], bias[3];
	int32_t sum[3];
	int16_t first[3];
	uint8_t samples, moving;
} AX_Attitude;

/* Start with zeroed state. One sample per 5 ms in cart axes. */
void AX_Attitude_Update(AX_Attitude *s, const int16_t gyro[3], const int16_t acc[3],
			int16_t angle[3]);

#endif
