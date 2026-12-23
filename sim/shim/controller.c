#include "sil.h"
#include <string.h>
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

API void command(int16_t vx, int16_t vw)
{
    ax_robot_vx = vx;
    ax_robot_vw = vw;
}

static uint8_t pending;

uint8_t AX_UART2_GetCmd(void)
{
    uint8_t c = pending;
    pending = 0;
    return c;
}
/* O marks an avoidance manoeuvre as running, so a test can see what the control step does during one. */
static uint8_t avoiding;
uint8_t AX_AVOID_IsActive(void) { return avoiding; }
void AX_AVOID_Toggle(void) { avoiding = !avoiding; }
#include "ax_control.c"

API void letter(uint8_t c)
{
    pending = c;
    AX_CTL_Cmd();
}

static int16_t *gain(const char *name)
{
    if (!strcmp(name, "ax_balance_kp")) return &ax_balance_kp;
    if (!strcmp(name, "ax_balance_kd")) return &ax_balance_kd;
    if (!strcmp(name, "ax_velocity_kp")) return &ax_velocity_kp;
    if (!strcmp(name, "ax_velocity_ki")) return &ax_velocity_ki;
    if (!strcmp(name, "ax_deadzone")) return &ax_deadzone;
#if AX_CMD_SHAPE
    if (!strcmp(name, "ax_cmd_shape")) return &ax_cmd_shape;
    if (!strcmp(name, "ax_cmd_accel")) return &ax_cmd_accel;
    if (!strcmp(name, "ax_cmd_tau_ms")) return &ax_cmd_tau_ms;
    if (!strcmp(name, "ax_ff_accel")) return &ax_ff_accel;
    if (!strcmp(name, "ax_ff_vel")) return &ax_ff_vel;
#endif
#if AX_SYSID_EXCITE
    if (!strcmp(name, "ax_sysid_test")) return (int16_t *)&ax_sysid_test;
#endif
    return NULL;
}

API int get_gain(const char *name)
{
    int16_t *value = gain(name);
    return value ? *value : -1;
}

API int set_gain(const char *name, int16_t value)
{
    int16_t *setting = gain(name);
    if (!setting) return -1;
    *setting = value;
    return 0;
}

#if AX_CMD_SHAPE && !AX_SYSID_LOG
/* I compare reaching laws only in the normal simulation module, outside the firmware. */
enum { INPUTS = 5, HIDDEN = 12 };
static float policy[HIDDEN*INPUTS + HIDDEN], delta;
static int law;
static float slope, root_gain, integral_gain, integral;

API void set_law(int which, float kd, float k1, float k2)
{
    delta = 0;
    law = which;
    slope = kd;
    root_gain = k1;
    integral_gain = k2;
    integral = 0;
}

API void set_policy(const float *weights)
{
    memcpy(policy, weights, sizeof policy);
    set_law(3, 0, 0, 0);
}

static float correction(float linear, float previous)
{
    float x[INPUTS] = {
        0.01f * (ax_balance_angle - ax_middle_angle) / 30,
        0.061f * ax_balance_gyro / 300,
        0.5f * (ax_wheel_vel_l + ax_wheel_vel_r),
        linear / 3600, previous / 3600
    };
    float sum = 0;
    for (int j = 0; j < HIDDEN; ++j) {
        float h = 0;
        for (int i = 0; i < INPUTS; ++i)
            h += policy[j*INPUTS + i] * x[i];
        sum += policy[HIDDEN*INPUTS + j] * tanhf(h);
    }
    return 3600 * tanhf(sum);
}

static void apply_law(void)
{
    if (!ax_robot_move_enable) {
        integral = delta = 0;
        return;
    }
    float linear = ax_balance_out + ax_velocity_out;
    float u;
    if (law == 3) {
        delta = correction(linear, delta);
        u = linear + delta;
    } else {
        float s = linear / slope;
        float sign = (s > 0) - (s < 0);
        integral += integral_gain * sign * CONTROL_DT;
        integral = fmaxf(-3000, fminf(3000, integral));
        u = root_gain * sqrtf(fabsf(s)) * sign + integral;
        if (law == 2) u += linear;
    }
    if (u > 0) u += ax_deadzone;
    else if (u < 0) u -= ax_deadzone;
    left = right = (int16_t)fmaxf(-3600, fminf(3600, u));
}
#endif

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
    row->vx = ax_robot_vx;
    row->vw = ax_robot_vw;
    Balance_ControlStep(fresh);
#if AX_CMD_SHAPE && !AX_SYSID_LOG
    if (law) apply_law();
#endif
    row->balance_out = ax_balance_out;
    row->velocity_out = ax_velocity_out;
#if AX_CMD_SHAPE
    row->ref = (int16_t)roundf(v_ref * 1000);
#endif
    row->left = ax_wheel_vel_l;
    row->right = ax_wheel_vel_r;
    row->pwm_l = left;
    row->pwm_r = right;
    row->tilt = ax_balance_angle;
    row->gyro = ax_balance_gyro;
#if AX_SYSID_LOG
    AX_SYSID_Sample record = ax_sysid_samples[ax_sysid_tail++ % AX_SYSID_CAPACITY];
    row->vx = record.vx;
    row->vw = record.vw;
    row->seq = record.seq;
    row->flags = record.flags;
    row->tilt = record.tilt;
    row->gyro = record.gyro;
    row->enc_a = record.enc_a;
    row->enc_b = record.enc_b;
    if (left != record.pwm_l || right != record.pwm_r) abort();
#endif
}
