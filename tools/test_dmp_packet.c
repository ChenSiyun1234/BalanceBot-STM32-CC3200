/* Host check of the DMA packet path: compiles the firmware's own conversion code on a PC.
   Run from the repo root:
   cc -I tools/host_stubs -I STM32/Driver -I STM32/Driver/ax_mpu6050 -I STM32/Driver/ax_mpu6050/eMPL \
      tools/test_dmp_packet.c -lm -o dmp_packet && ./dmp_packet */
#undef NDEBUG
#include <assert.h>
#include <string.h>
#include <stdint.h>

/* Drop the two entry points that depend on the rest of the sensor firmware. */
static void AX_MPU6050_DMP_Init(void);
static uint8_t AX_MPU6050_DMP_GetData(int16_t *, int16_t *, int16_t *);
#define AX_IMU_BUS AX_IMU_BUS_HW_DMA
#include "../STM32/Driver/ax_mpu6050/ax_mpu6050_dmp.c"

static unsigned resets;
static uint8_t busy, overflow, failed, reset_failed;
static uint16_t count;

int mpu_reset_fifo(void)
{
    ++resets;
    return reset_failed;
}

uint8_t MPU6050_I2C_Read(uint8_t dev, uint8_t reg, uint8_t len, uint8_t *data)
{
    assert(dev == MPU6050_ADDR);
    if (reg == MPU6050_FIFO_CNTH_REG)
    {
        assert(len == 2);
        data[0] = count >> 8;
        data[1] = count;
    }
    else
    {
        assert(reg == MPU6050_INT_STA_REG && len == 1 && count > 512);
        data[0] = overflow;
    }
    return 0;
}

uint8_t AX_IMU_DMAActive(void) { return busy; }
uint8_t AX_IMU_DMAStart(uint8_t *dst, uint8_t len)
{
    assert(dst == packet && len == 28 && !busy);
    busy = 1;
    return 0;
}

uint8_t AX_IMU_DMAFinish(uint8_t abort)
{
    assert(busy);
    busy = 0;
    return abort || failed;
}

int main(void)
{
    int16_t gyro[3], acc[3], angle[3];
    const int16_t axes[] = {-32768, 1234, -1, 32767, -3210, 42};
    /* Compose Z-Y-X rotations independently, then recover the input angles. */
    const double r = -0.42, p = 0.57, y = -1.45;
    double cr = cos(r/2), sr = sin(r/2), cp = cos(p/2), sp = sin(p/2);
    double cy = cos(y/2), sy = sin(y/2);
    double q[] = {cr*cp*cy + sr*sp*sy, sr*cp*cy - cr*sp*sy,
                  cr*sp*cy + sr*cp*sy, cr*cp*sy - sr*sp*cy};
    for (int i = 0; i < 4; ++i)
    {
        uint32_t bits = (uint32_t)lround(q[i] * (1u << 30));
        for (int j = 0; j < 4; ++j)
            packet[4*i+j] = bits >> (24-8*j);
    }
    for (int i = 0; i < 6; ++i)
    {
        packet[16+2*i] = (uint16_t)axes[i] >> 8;
        packet[17+2*i] = axes[i];
    }
    count = 27;
    assert(!AX_MPU6050_DMP_Start() && !busy);
    count = 28;
    assert(AX_MPU6050_DMP_Start());
    assert(AX_MPU6050_DMP_Finish(gyro, acc, angle));
    assert(fabs(angle[0] - r * 5730) <= 1 && fabs(angle[1] - p * 5730) <= 1);
    assert(fabs(angle[2] - y * 5730) <= 1 && g_dmp_data_cnt == 1);
    int16_t saved[3];
    memcpy(saved, angle, sizeof saved);

    memset(packet, 0, sizeof packet);
    count = 513;
    assert(AX_MPU6050_DMP_Start());
    assert(!AX_MPU6050_DMP_Finish(gyro, acc, angle) && resets == 1);
    overflow = MPU_INT_STATUS_FIFO_OVERFLOW;
    assert(!AX_MPU6050_DMP_Start() && resets == 2);
    count = 512;
    assert(AX_MPU6050_DMP_Start());
    assert(!AX_MPU6050_DMP_Start() && resets == 3 && !busy);
    failed = reset_failed = 1;
    assert(AX_MPU6050_DMP_Start());
    assert(!AX_MPU6050_DMP_Finish(gyro, acc, angle) && resets == 4);
    reset_failed = 0;
    assert(!AX_MPU6050_DMP_Start() && resets == 5 && !busy);
    assert(!memcmp(saved, angle, sizeof saved) && g_dmp_data_cnt == 1);
    assert(!memcmp(acc, axes, sizeof acc) && !memcmp(gyro, axes+3, sizeof gyro));
    printf("DMP packet passed: roll=%d pitch=%d yaw=%d\n", angle[0], angle[1], angle[2]);
    return 0;
}
