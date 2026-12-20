#include "ax_board.h"
#if AX_USE_ICM42688

#include "ax_icm42688.h"
#include "ax_attitude.h"
#include "ax_spi.h"
#include <stddef.h>

/* DS-000347 rev 1.8, bank 0. */
enum {
	DEVICE_CONFIG = 0x11, INT_CONFIG = 0x14,             /* 14.1, 14.3 */
	ACCEL_DATA_X1 = 0x1f, INT_STATUS = 0x2d,             /* 14.7-14.21 */
	PWR_MGMT0 = 0x4e, GYRO_CONFIG0 = 0x4f,               /* 14.36-14.37 */
	ACCEL_CONFIG0 = 0x50, GYRO_ACCEL_CONFIG0 = 0x52,     /* 14.38, 14.40 */
	INT_CONFIG1 = 0x64, INT_SOURCE0 = 0x65,              /* 14.50-14.51 */
	WHO_AM_I = 0x75, REG_BANK_SEL = 0x76                /* 14.58-14.59 */
};

enum { WRITE, WAIT_MS, CHECK, CHECK_SET, CLEAR_STATUS };
static const struct {
	uint8_t op, reg, value;
} setup[] = {
	{WAIT_MS, 0, 2},                 /* 3.3, 1 ms from power to register access */
	{WRITE, REG_BANK_SEL, 0},
	{CHECK, WHO_AM_I, 0x47},
	{CLEAR_STATUS, INT_STATUS, 0},   /* 14.21, discard any old RESET_DONE */
	{WRITE, DEVICE_CONFIG, 1},
	{WAIT_MS, 0, 2},                 /* 14.1, no access for at least 1 ms */
	{CHECK_SET, INT_STATUS, 0x10},   /* RESET_DONE; other status bits may be up as well */

	/* 14.37-14.41, 200 Hz, +/-2000 dps and +/-2 g to keep the MPU scale.
	   Both UI filters stay second order, BW code 3 gives 47 Hz at -3 dB
	   and 8 ms group delay (5.5, pp. 32-33). */
	{WRITE, GYRO_CONFIG0, 0x07},
	{WRITE, ACCEL_CONFIG0, 0x67},
	{WRITE, GYRO_ACCEL_CONFIG0, 0x33},
	{CHECK, GYRO_CONFIG0, 0x07},
	{CHECK, ACCEL_CONFIG0, 0x67},
	{CHECK, GYRO_ACCEL_CONFIG0, 0x33},

	/* 14.3, 12.6 and 14.50, push-pull active low, 100 us pulse, no async reset. */
	{WRITE, INT_CONFIG, 0x02},
	{WRITE, INT_CONFIG1, 0},
	{CHECK, INT_CONFIG, 0x02},
	{CHECK, INT_CONFIG1, 0},

	/* 14.36, both low noise. No writes for 200 us, gyro on at least 45 ms.
	   Tables 1-2 give typical start times of 30 ms gyro and 10 ms accel. */
	{WRITE, PWR_MGMT0, 0x0f},
	{WAIT_MS, 0, 50},
	{CHECK, PWR_MGMT0, 0x0f},
	{CLEAR_STATUS, INT_STATUS, 0},
	{WRITE, INT_SOURCE0, 0x08},     /* 14.51, only data ready to INT1 */
	{CHECK, INT_SOURCE0, 0x08}
};

volatile uint8_t ax_icm_ready;
static AX_Attitude attitude;

/* 9.6, bit 7 reads. Keep CS low across the address and the whole burst. */
static uint8_t access_reg(uint8_t reg, uint8_t *data, uint16_t len, uint8_t read)
{
	if (!AX_ICM42688_Powered()) return 1;
	if (read) reg |= 0x80;
	AX_SPI_Begin(AX_SPI_IMU);
	uint8_t failed = AX_SPI_Transfer(&reg, NULL, 1) ||
		AX_SPI_Transfer(read ? NULL : data, read ? data : NULL, len);
	AX_SPI_End(AX_SPI_IMU);
	return failed;
}

uint8_t AX_ICM42688_Init(void)
{
	ax_icm_ready = 0;
	if (!AX_ICM42688_Powered() || AX_SPI_Init()) return 1;
	AX_SPI_SetSpeed(AX_SPI_IMU, AX_ICM42688_SPI_HZ);

	for (unsigned i = 0; i < sizeof setup / sizeof setup[0]; ++i)
	{
		uint8_t op = setup[i].op, value = setup[i].value;
		if (op == WAIT_MS)
			AX_ICM42688_Wait(value);
		else
		{
			if (access_reg(setup[i].reg, &value, 1, op != WRITE)) return 1;
			if (op == CHECK && value != setup[i].value) return 1;
			if (op == CHECK_SET && (value & setup[i].value) != setup[i].value) return 1;
		}
	}

	attitude = (AX_Attitude){0};
	AX_ICM42688_EnableIRQ();
	ax_icm_ready = 1;
	return 0;
}

static void to_cart(int16_t *out, const int16_t *in)
{
	static const int8_t mount[3][3] = AX_ICM42688_MOUNT;
	for (int i = 0; i < 3; ++i)
		out[i] = mount[i][0]*in[0] + mount[i][1]*in[1] + mount[i][2]*in[2];
}

static uint8_t read_sample(int16_t *gyro, int16_t *acc)
{
	/* 14.7-14.21, skip the two FSYNC bytes to include read-to-clear
	   DATA_RDY. A floating MISO stuck high also sets RESET_DONE. */
	uint8_t data[INT_STATUS - ACCEL_DATA_X1 + 1];
	int16_t raw[6];
	if (access_reg(ACCEL_DATA_X1, data, sizeof data, 1) ||
	    (data[14] & 0x18) != 0x08) return 0;

	/* 14.34, big endian by default, -32768 and -32767 aren't valid. */
	for (int i = 0; i < 6; ++i)
	{
		raw[i] = (int16_t)((data[2*i] << 8) | data[2*i+1]);
		if (raw[i] < -32766) return 0;
	}
	if (!raw[0] && !raw[1] && !raw[2]) return 0;

	to_cart(acc, raw);
	to_cart(gyro, raw + 3);
	return 1;
}

uint8_t AX_ICM42688_GetData(int16_t *gyro, int16_t *acc, int16_t *angle)
{
	if (!ax_icm_ready) return 0;
	if (!read_sample(gyro, acc))
	{
		/* A gap in the first half second spoils the stillness check. */
		attitude.moving = 1;
		return 0;
	}
	AX_Attitude_Update(&attitude, gyro, acc, angle);
	return 1;
}

#endif
