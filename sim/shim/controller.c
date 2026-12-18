#include "sil.h"
#include "ax_cfg.h"
/* Share the logging translation unit so we can drain SL records before formatting. */
#include "ax_balance.c"

uint16_t flash_page[512];
static uint16_t a, b;
static int16_t left, right;

uint16_t AX_ENCODER_A_GetCounter(void) { return a; }
uint16_t AX_ENCODER_B_GetCounter(void) { return b; }
void AX_ENCODER_A_SetCounter(uint16_t count) { a = count; }
void AX_ENCODER_B_SetCounter(uint16_t count) { b = count; }
void AX_MOTOR_A_SetSpeed(int16_t speed) { left = speed; }
void AX_MOTOR_B_SetSpeed(int16_t speed) { right = speed; }
uint8_t AX_MPU6050_DMP_GetData(int16_t *gyro, int16_t *acc, int16_t *angle) { return 0; }

API int load_settings(uint16_t magic, uint16_t vkp)
{
    AX_CFG_Save();
    flash_page[0] = magic;
    flash_page[3] = vkp;
    AX_CFG_Load();
    return ax_velocity_kp;
}

API void control(trace_t *row, int side)
{
    int fresh = row->flags & 1;
    if (fresh) {
        ax_angle_data[0] = side ? 9000 : 0;
        ax_angle_data[1] = row->tilt;
        ax_gyro_data[1] = row->gyro;
        ax_gyro_data[2] = 0;
    }
    a = row->enc_a;
    b = row->enc_b;
    row->flags |= ax_robot_move_enable << 1;
    Balance_ControlStep(fresh);
    row->left = ax_wheel_vel_l;
    row->right = ax_wheel_vel_r;
    row->pwm_l = left;
    row->pwm_r = right;
    row->tilt = ax_balance_angle;
    row->gyro = ax_balance_gyro;
#if AX_SYSID_LOG
    AX_SYSID_Sample record = ax_sysid_samples[ax_sysid_tail++ % AX_SYSID_CAPACITY];
    row->seq = record.seq;
    row->flags = record.flags;
    row->tilt = record.tilt;
    row->gyro = record.gyro;
    row->enc_a = record.enc_a;
    row->enc_b = record.enc_b;
    if (left != record.pwm_l || right != record.pwm_r) abort();
#endif
}
