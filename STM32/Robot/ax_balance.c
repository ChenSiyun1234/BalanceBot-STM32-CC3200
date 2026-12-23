/* ax_balance.c - self-balancing control (STM32F103C8T6)
 *
 * My control design:
 * a cascaded angle-PD + velocity-PI + turn-PD loop running inside the MPU6050
 * interrupt (DMP, EXTI line 5), 200 times a second (measured 199.8 Hz). For this cart in particular:
 *
 *   1. IMU axis: this cart's forward/back tilt is rotation about the Y axis, so
 *      the balance angle/rate use the DMP PITCH outputs angle[1] / gyro[1].
 *      Yaw stays gyro[2].
 *   2. Motors: route the wheel PWM values to the TB6612 through
 *      AX_MOTOR_A/B_SetSpeed. As on the
 *      CC3200 build (same R3T chassis), a forward lean must spin BOTH wheels
 *      forward - if a wheel runs the wrong way, swap that motor's AIN1/AIN2 (or
 *      BIN1/BIN2) wires, or flip the sign in the SetSpeed call below.
 *
 * Gains live in ax_robot.c (angle kp1200/kd80 [user-tuned], velocity kp8000/ki4000,
 * turn kp1000/kd5000).
 *
 * BRING-UP (both outer loops default OFF = angle loop alone): tune the angle loop
 * first (ANGL). Then bring the VELOCITY loop up alone (BT 'V') and the TURN loop up
 * alone (BT 'T') - NEVER both at once - so a sign/windup fault in one can't hide
 * behind the other. Do it WHEELS OFF THE GROUND:
 *   - angle loop: a forward lean must spin both wheels the "catch the fall" way and
 *     reverse with the lean; fix a wrong wheel by swapping its AIN1/AIN2 (or BIN1/2).
 *   - encoders (CRITICAL sign): push each wheel PHYSICALLY FORWARD; with our motors
 *     (SetSpeed + = forward) the velocity loop is stabilizing ONLY if ax_wheel_vel
 *     reads NEGATIVE for forward (plot ch3/ch4 go negative). If one reads positive,
 *     flip ONLY that encoder line's sign below. Getting this backwards makes the
 *     velocity loop POSITIVE feedback -> the cart charges off at full power.
 */
#include "ax_balance.h"
#include "ax_robot.h"
#include "../Driver/ax_mpu6050/ax_imu_bus.h"
#define AX_TIMING_IMPLEMENTATION
#include "ax_timing.h"
#if AX_USE_CAN
#include "ax_can.h"
#endif
#if AX_USE_CURRENT || AX_USE_ICM42688
#include "ax_vin.h"
#endif
#if AX_USE_CURRENT
#include "ax_current.h"
#endif
#if AX_USE_ICM42688
#include "ax_icm42688.h"
#endif
#if AX_USE_ICM42688 || AX_IMU_BUS != AX_IMU_BUS_SOFT
static volatile uint8_t imu_age_ms;
#if AX_USE_ICM42688
static volatile uint8_t imu_lost;
#define AX_IMU_STALE (imu_lost || imu_age_ms >= 100)
#else
#define AX_IMU_STALE (imu_age_ms >= 100)
#endif
#else
#define AX_IMU_STALE 0
#endif
#define AX_SYSID_IMPLEMENTATION
#include "ax_sysid.h"

#if AX_CMD_SHAPE
#include "ax_avoid.h"
static float ramp, v_ref;   /* drive reference: the command after the slew limit, and after smoothing (m/s) */
#endif

volatile uint32_t g_balance_isr_cnt = 0;   /* DEBUG: increments each data-ready balance ISR */

/* Bring-up safety caps on each OUTER loop's contribution (PWM counts; rail = +/-3600).
   Conservative so a wrong sign or integral wind-up can't slam the cart at full power;
   raise these once it balances reliably in full cascade. */
#define VEL_OUT_LIMIT    3000   /* velocity-loop authority cap. Raised to 3000 (leaves ~600 headroom for
                                   the angle loop below the +/-3600 rail) so the velocity loop finally has
                                   enough authority to STOP and RETURN a pushed cart. The old 1800 was
                                   throttling the WHOLE velocity output, which is why vKp=9800 did nothing. */
#define TURN_OUT_LIMIT   1500

int16_t Balance_AngleCtl(int16_t target, float angle, float gyro);
int16_t Balance_VelocityCtl(int16_t t_vx, float r_vx);
int16_t Balance_TurnCtl(int16_t t_vw, float r_vw);
void Balance_FallProtect(void);
void Balance_PutDown(void);
void Balance_AutoMidpoint(void);

#if AX_USE_ICM42688 || AX_IMU_BUS != AX_IMU_BUS_SOFT
/* If the interrupt line goes quiet, no control step will clear the last PWM. */
void Balance_IMUTick(void)
{
#if !AX_USE_ICM42688 && AX_IMU_BUS == AX_IMU_BUS_HW_DMA
    AX_IMU_DMATick();
#endif
#if AX_USE_ICM42688
    if (ax_icm_ready && (!AX_VIN_BatteryPresent() || ++imu_age_ms >= 100))
    {
        ax_icm_ready = 0;
        imu_age_ms = 0;
        imu_lost = 1;   /* cancel any forced motor test even if the interrupt went silent */
#else
    if (ax_dmp_ready && imu_age_ms < 100 && ++imu_age_ms == 100)
    {
#endif
        ax_robot_move_enable = 0;
        AX_MOTOR_A_SetSpeed(0);
        AX_MOTOR_B_SetSpeed(0);
#if AX_BT_LINK
        ax_pwm_l = ax_pwm_r = 0;
#endif
#if AX_USE_CURRENT
        ax_motors_on = 0;
        ax_current_ma_a = ax_current_ma_b = ax_current_flags = 0;
#endif
#if AX_USE_CAN
        AX_CAN_Record((AX_CAN_Motion){ax_balance_angle, ax_balance_gyro, 0, 0},
                      (AX_CAN_Motors){0, 0, 0, abs(ax_balance_angle - ax_middle_angle) > 4500, 0});
#endif
    }
}

static void Balance_IMUStep(uint8_t fresh)
{
    static uint32_t last_fresh;
    if (!fresh && g_balance_isr_cnt - last_fresh >= 20)
        imu_age_ms = 100;

    if (AX_IMU_STALE)
        ax_robot_move_enable = 0;
    Balance_ControlStep(fresh);
    if (AX_IMU_STALE)
        ax_robot_move_enable = 0;   /* PutDown can re-arm on a stale angle. */
    if (fresh)
    {
#if AX_USE_ICM42688
        imu_lost = 0;
#endif
        last_fresh = g_balance_isr_cnt;
        imu_age_ms = 0;
    }
}
#endif

/* IMU data-ready on EXTI line 5 (PA5 on the breadboard, PB5 on Rev A), every 5 ms (measured
   199.8 Hz with the MPU6050). The DMP has a new quaternion on every other interrupt, so half the
   runs reuse the previous angle; the ICM-42688 delivers a sample each time. */
void EXTI9_5_IRQHandler(void)
{
    uint8_t fresh;

    if (EXTI_GetITStatus(EXTI_Line5) != RESET)
    {
        EXTI_ClearITPendingBit(EXTI_Line5);
#if AX_USE_ICM42688
        if (!ax_icm_ready) return;
#elif AX_IMU_BUS != AX_IMU_BUS_SOFT
        if (!ax_dmp_ready)   /* Configuration still owns I2C2. */
            return;
#endif
        AX_TIMING_ISR_BEGIN()
        g_balance_isr_cnt++;   /* DEBUG: count data-ready events to measure the loop rate */

#if AX_USE_ICM42688
        fresh = AX_ICM42688_GetData(ax_gyro_data, ax_acc_data, ax_angle_data);
#elif AX_IMU_BUS == AX_IMU_BUS_HW_DMA
        if (AX_MPU6050_DMP_Start())
        {
            AX_TIMING_ISR_PAUSE()
            return;
        }
        fresh = 0;
#else
        fresh = AX_MPU6050_DMP_GetData(ax_gyro_data, ax_acc_data, ax_angle_data);
#endif
#if !AX_USE_ICM42688 && AX_IMU_BUS == AX_IMU_BUS_SOFT
        Balance_ControlStep(fresh);
#else
        Balance_IMUStep(fresh);
#endif
        AX_TIMING_ISR_END()
    }
}

#if !AX_USE_ICM42688 && AX_IMU_BUS == AX_IMU_BUS_HW_DMA
void DMA1_Channel5_IRQHandler(void)
{
    if (!AX_IMU_DMAActive())
        return;
    AX_TIMING_ISR_RESUME()
    Balance_IMUStep(AX_MPU6050_DMP_Finish(ax_gyro_data, ax_acc_data, ax_angle_data));
    AX_TIMING_ISR_END()
}
#endif

/* One control step: the three loops, the motor mix and the safety checks. Call it once per IMU
   interrupt, after ax_gyro_data / ax_angle_data hold the latest sample (fresh = 1 when the DMP
   delivered a new one for this step). It reads the encoders and drives the motors. The PC-side
   simulation calls this same function. */
void Balance_ControlStep(uint8_t fresh)
{
    static float balance_angle, balance_gyro, turn_gyro;
    static float wheel_vel;
    int32_t wheel_pwm_l, wheel_pwm_r;   /* int32 so the mix + dead-zone offset can never overflow
                                           int16 and sign-flip into a full-reverse spike (the value is
                                           clamped to +/-3600 below before it reaches the motor). */
    int16_t enc_a, enc_b;
    uint8_t motors_on;

#if AX_USE_CURRENT
    int16_t ma_a, ma_b;
    ax_current_flags = AX_CURRENT_Read(&ma_a, &ma_b);
    ax_current_ma_a = ma_a;
    ax_current_ma_b = ma_b;
#endif
    (void)fresh;

    ax_balance_angle = ax_angle_data[1];   /* PITCH (rotation about Y), 0.01 deg */
    ax_balance_gyro  = ax_gyro_data[1];    /* Y-axis rate, raw +/-2000 dps */
    ax_turn_gyro     = ax_gyro_data[2];    /* Z-axis (yaw) rate, raw +/-2000 dps */

    balance_angle = 0.01f  * ax_balance_angle;   /* deg */
    balance_gyro  = 0.061f * ax_balance_gyro;    /* deg/s (2000/32768) */
    turn_gyro     = 0.061f * ax_turn_gyro;       /* deg/s */

    /* wheel speeds from the encoders (m/s).
       SIGN — set EMPIRICALLY by the brake test, NOT from theory (the theory assumed a
       motor direction that turned out reversed on this cart). The only rule that
       matters: in velocity-ONLY mode (BT 'V' on, 'T' off, vKi=0) push a wheel by hand
       -> the motor must FIGHT you (brake) and ch5 (velocity_out) must OPPOSE the push.
       If instead the wheel runs AWAY in the direction you push (positive feedback),
       flip BOTH lines below together (they stay mirror-opposite, left vs right).
       These signs were confirmed by that test to BRAKE on this cart. */
    enc_a = (int16_t)AX_ENCODER_A_GetCounter();
    AX_ENCODER_A_SetCounter(0);
    enc_b = (int16_t)AX_ENCODER_B_GetCounter();
    AX_ENCODER_B_SetCounter(0);
    ax_wheel_vel_l = (float) (enc_a * WHEEL_SCALE);
    ax_wheel_vel_r = (float)-(enc_b * WHEEL_SCALE);
    wheel_vel = (ax_wheel_vel_l + ax_wheel_vel_r) / 2;

    /* system-identification builds can change the drive target here, for a repeatable drive test */
    AX_SYSID_DRIVE(fresh)
    /* the three cascaded PID loops */
    ax_balance_out  = Balance_AngleCtl(ax_middle_angle, balance_angle, balance_gyro);
    ax_velocity_out = ax_vel_sign * Balance_VelocityCtl(ax_robot_vx, wheel_vel);  /* 'Y' flips sign live */
    ax_turn_out     = Balance_TurnCtl(ax_robot_vw, turn_gyro);

    /* bring the outer loops up INDEPENDENTLY (BT 'V' velocity, 'T' turn) */
    if (!ax_velocity_enable) ax_velocity_out = 0;
    if (!ax_turn_enable)     ax_turn_out     = 0;

    /* BRING-UP SAFETY: cap each outer loop so neither can overpower the angle loop
       or peg the motor rail if its sign/windup is still wrong */
    if (ax_velocity_out >  VEL_OUT_LIMIT)  ax_velocity_out =  VEL_OUT_LIMIT;
    if (ax_velocity_out < -VEL_OUT_LIMIT)  ax_velocity_out = -VEL_OUT_LIMIT;
    if (ax_turn_out     >  TURN_OUT_LIMIT) ax_turn_out     =  TURN_OUT_LIMIT;
    if (ax_turn_out     < -TURN_OUT_LIMIT) ax_turn_out     = -TURN_OUT_LIMIT;

    /* mix into left/right PWM */
    wheel_pwm_l = ax_balance_out + ax_velocity_out - ax_turn_out;
    wheel_pwm_r = ax_balance_out + ax_velocity_out + ax_turn_out;

    /* MOTOR DEAD-ZONE COMPENSATION: below ~a few hundred counts the motor makes no torque
       (static friction), so tiny balance corrections don't move the wheel and the cart
       settles into a slow limit-cycle wobble Kp/Kd cannot remove. Shove every NON-zero
       command past the dead-band so the wheel responds from the first count; leave 0
       untouched so it can rest. ax_deadzone is live-tunable (BT '5') - raise until the
       slow rock just stops (too high -> buzzy chatter at rest). */
    if      (wheel_pwm_l > 0) wheel_pwm_l += ax_deadzone;
    else if (wheel_pwm_l < 0) wheel_pwm_l -= ax_deadzone;
    if      (wheel_pwm_r > 0) wheel_pwm_r += ax_deadzone;
    else if (wheel_pwm_r < 0) wheel_pwm_r -= ax_deadzone;

    motors_on = (ax_robot_move_enable == 1);
    /* system-identification builds add or substitute a known test signal here */
#if AX_USE_CURRENT && AX_SYSID_EXCITE
    if (!ax_zeroing && AX_VIN_BatteryPresent())
#endif
    AX_SYSID_SIGNAL(ax_angle_data[0], (int16_t)(ax_balance_angle - ax_middle_angle),
                    wheel_pwm_l, wheel_pwm_r, motors_on)

    if (wheel_pwm_l >  3600) wheel_pwm_l =  3600;   /* re-clamp to the rail AFTER the offset */
    if (wheel_pwm_l < -3600) wheel_pwm_l = -3600;
    if (wheel_pwm_r >  3600) wheel_pwm_r =  3600;
    if (wheel_pwm_r < -3600) wheel_pwm_r = -3600;
    if (!motors_on)
    {
        wheel_pwm_l = 0;
        wheel_pwm_r = 0;
    }

    AX_MOTOR_A_SetSpeed((int16_t)wheel_pwm_l);    /* motor directions follow this cart's wiring: wheels */
    AX_MOTOR_B_SetSpeed((int16_t)wheel_pwm_r);    /* co-rotate AND a forward lean drives them forward (catch) */
#if AX_USE_CURRENT
    ax_motors_on = motors_on;
#endif
#if AX_BT_LINK
    ax_pwm_l = (int16_t)wheel_pwm_l;
    ax_pwm_r = (int16_t)wheel_pwm_r;
#endif
    AX_SYSID_RECORD(fresh, ax_balance_angle, ax_balance_gyro, enc_a, enc_b, wheel_pwm_l, wheel_pwm_r, motors_on)

    Balance_AutoMidpoint();   /* gated auto-midpoint (BT 'C') - safe: tracks the center of a
                                 small steady oscillation only, freezes during any disturbance */

#if AX_USE_ICM42688
    if (fresh && !AX_IMU_STALE)
#endif
    Balance_PutDown();      /* auto-restart when set near the midpoint and nudged */
    Balance_FallProtect();  /* kill motors if tilt > 45 deg from the midpoint */
#if AX_USE_CAN
    uint8_t test = 0;
#if AX_SYSID_EXCITE
    test = ax_sysid_signal_flags != 0;
#endif
    AX_CAN_Record((AX_CAN_Motion){ax_balance_angle, ax_balance_gyro, enc_a, enc_b},
                  (AX_CAN_Motors){wheel_pwm_l, wheel_pwm_r, ax_robot_move_enable,
                                  abs(ax_balance_angle - ax_middle_angle) > 4500, test});
#endif
}

/* Angle loop - PD on tilt + gyro */
int16_t Balance_AngleCtl(int16_t target, float angle, float gyro)
{
    float angle_bias, gyro_bias;
    int16_t p_out, d_out, out;

    /* target (ax_middle_angle) is raw 0.01deg; angle is in deg -> scale target to match.
       WITHOUT this *0.01f the angle loop read the midpoint as DEGREES (100x too big), so
       pressing 'M' set a huge tilt target and the cart bolted. FallProtect/PutDown already
       use 0.01deg, so now all three agree. */
    angle_bias = (target * 0.01f) - angle;
    gyro_bias  = 0 - gyro;

    p_out = ax_balance_kp * angle_bias * 0.1f;
    d_out = ax_balance_kd * gyro_bias  * 0.1f;
    out = p_out + d_out;

    return out;
}

/* Velocity loop - PI on wheel speed (encoders); target vx in mm/s, 0..700 */
int16_t Balance_VelocityCtl(int16_t t_vx, float r_vx)
{
    static float velocity_bias = 0, velocity_bias_update;
    static float velocity_integral = 0;
    float velocity_target;
    int16_t p_out, i_out, out;

    if (t_vx >  700) t_vx =  700;
    else if (t_vx < -700) t_vx = -700;

    velocity_bias_update = 0 - r_vx;
    velocity_bias = (velocity_bias * 0.6f) + (velocity_bias_update * 0.4f);   /* low-pass */

    velocity_integral += velocity_bias * CONTROL_DT;           /* metres per ISR step */
    velocity_target = t_vx * 0.001f * CONTROL_DT;              /* mm/s target -> metres per step */
#if AX_CMD_SHAPE
    float cmd = t_vx * 0.001f;
    int16_t feed_forward = 0;
    /* an avoidance manoeuvre keeps the plain command: its brake and reverse times were set for that response */
    if (ax_cmd_shape && ax_robot_move_enable && !AX_AVOID_IsActive())
    {
        float step = ax_cmd_accel * 0.001f * CONTROL_DT;
        float tau = (ax_cmd_tau_ms < 10 ? 10 : ax_cmd_tau_ms) * 0.001f;
        float a_ref, ff;

        if (step <= 0) ramp = cmd;
        else if (cmd > ramp + step) ramp += step;
        else if (cmd < ramp - step) ramp -= step;
        else ramp = cmd;

        a_ref = (ramp - v_ref) / tau;
        v_ref += a_ref * CONTROL_DT;
        /* I end the exponential tail below 0.001 mm/s so auto-midpoint can resume. */
        if (ramp == 0 && fabsf(v_ref) < 1e-6f) v_ref = 0;
        velocity_target = v_ref * CONTROL_DT;

        ff = ax_ff_accel * a_ref + ax_ff_vel * v_ref;
        if (ff > VEL_OUT_LIMIT) ff = VEL_OUT_LIMIT;
        else if (ff < -VEL_OUT_LIMIT) ff = -VEL_OUT_LIMIT;
        feed_forward = (int16_t)ff;
    }
    else
        ramp = v_ref = ax_robot_move_enable ? cmd : 0;
#endif
    velocity_integral += velocity_target;

    /* hold the integral at 0 whenever disarmed OR while vKi==0 (the whole P-only
       bring-up), so the first time you raise vKi it starts clean (no wind-up jolt) */
    if (ax_robot_move_enable == 0 || ax_velocity_ki == 0)
        velocity_integral = 0;

    /* clamp below the PWM rail: i_out = vKi*integral, so keep vKi*clamp < 3600
       (e.g. vKi=4000 * 0.8 = 3200) so the integral alone can never peg the motors */
    if (velocity_integral >  0.8f) velocity_integral =  0.8f;
    else if (velocity_integral < -0.8f) velocity_integral = -0.8f;

    p_out = -ax_velocity_kp * velocity_bias;
    i_out = -ax_velocity_ki * velocity_integral;
    out = p_out + i_out;
#if AX_CMD_SHAPE
    if (feed_forward) out -= feed_forward;
#endif

    return out;
}

/* Turn loop - PD on yaw rate (accumulating output) */
int16_t Balance_TurnCtl(int16_t t_vw, float r_vw)
{
    static float bias = 0, bias_last = 0;
    static int16_t p_out = 0, d_out = 0, out = 0;

    /* reset the accumulator whenever the cart is disarmed OR the turn loop is off, so a
       standing yaw-rate bias can't wind it up (out += ... integrates forever otherwise) */
    if (ax_robot_move_enable == 0 || ax_turn_enable == 0)
    {
        out = 0;
        bias_last = 0;
    }

    bias = t_vw - r_vw;

    /* deadband: when NOT commanding a turn, ignore small yaw readings (gyro drift) so
       they don't slowly integrate the accumulator into an unwanted spin */
    if (t_vw == 0 && bias < 2.0f && bias > -2.0f)
        bias = 0;

    p_out = ax_turn_kp * bias * 0.001f;
    d_out = ax_turn_kd * (bias - bias_last) * 0.001f;
    out += p_out + d_out;
    bias_last = bias;

    /* hard clamp the accumulator so it can never alone saturate the motors */
    if (out >  TURN_OUT_LIMIT) out =  TURN_OUT_LIMIT;
    if (out < -TURN_OUT_LIMIT) out = -TURN_OUT_LIMIT;

    return out;
}

/* Auto-restart: while disabled, if set upright (<5 deg) and a wheel is nudged, re-enable */
void Balance_PutDown(void)
{
    static uint16_t cont;
    int16_t wheel_l, wheel_r;

#if AX_USE_CURRENT
    if (ax_zeroing || !AX_VIN_BatteryPresent())
    {
        cont = 0;
        return;
    }
#endif
    wheel_l = (int16_t)(ax_wheel_vel_l * 1000);
    wheel_r = (int16_t)(ax_wheel_vel_r * 1000);

    if (ax_robot_move_enable == 0)
    {
        if (cont == 0)
        {
            if ((ax_balance_angle - ax_middle_angle) < 500 && (ax_balance_angle - ax_middle_angle) > -500 && wheel_l == 0 && wheel_r == 0)
                cont++;   /* within +/-5 deg of the balance MIDPOINT (not absolute 0) */
        }
        else
        {
            if (cont < 50)
            {
                cont++;
                if (wheel_l > 1 || wheel_l < -1 || wheel_r > 1 || wheel_r < -1)
                {
                    ax_robot_vx = 0;
                    ax_robot_vw = 0;
                    ax_robot_move_enable = 1;
                    cont = 0;
                }
            }
            else
            {
                cont = 0;
            }
        }
    }
}

/* Fall protection: tilt more than 45 deg FROM THE MIDPOINT -> kill the motors */
void Balance_FallProtect(void)
{
    if (((ax_balance_angle - ax_middle_angle) > 4500) || ((ax_balance_angle - ax_middle_angle) < -4500))
        ax_robot_move_enable = 0;
}

/* Gated auto-midpoint (BT 'C'): when the cart sits in a SMALL, steady, uncommanded oscillation,
   slowly move ax_middle_angle toward the CENTER of that swing (the true balance point), cancelling
   the standing-bias wobble. It tracks the center of a BOUNDED min/max window - NOT a free
   integrator - so it cannot drift off during a fall the way the old removed version did. Every
   gate must hold or it freezes AND resets, so it never updates while the cart is pushed/falling.
   All angles in raw 0.01 deg. */
void Balance_AutoMidpoint(void)
{
    static int16_t  wmin = 32767, wmax = -32768;
    static uint16_t wcnt = 0;
    int16_t dev, center, step;

    dev = ax_balance_angle - ax_middle_angle;

    /* GATES: armed + feature on + not commanded + near-upright + slow + not rolling + vel not railed */
    if ( ax_robot_move_enable == 0
      || ax_midcal_enable     == 0
      || ax_robot_vx != 0 || ax_robot_vw != 0
#if AX_CMD_SHAPE
      || v_ref != 0
#endif
      || dev > 500 || dev < -500
      || ax_balance_gyro > 500 || ax_balance_gyro < -500
      || ax_wheel_vel_l > 0.06 || ax_wheel_vel_l < -0.06      /* 4+ encoder counts per step, */
      || ax_wheel_vel_r > 0.06 || ax_wheel_vel_r < -0.06      /* the same gate as before the 200 Hz fix */
      || ax_velocity_out >= VEL_OUT_LIMIT || ax_velocity_out <= -VEL_OUT_LIMIT )
    {
        wmin = 32767; wmax = -32768; wcnt = 0;          /* reset the window */
        return;
    }

    if (ax_balance_angle < wmin) wmin = ax_balance_angle;
    if (ax_balance_angle > wmax) wmax = ax_balance_angle;
    wcnt++;

    if ((wmax - wmin) > 400)                            /* swing too big to be a small limit cycle */
    {
        wmin = 32767; wmax = -32768; wcnt = 0;
        return;
    }

    if (wcnt >= 150)                                   /* 150 ISR steps, ~0.75 s of clean small oscillation */
    {
        center = (int16_t)(((int32_t)wmin + wmax) / 2);
        step   = (int16_t)((center - ax_middle_angle) / 4);        /* slew 1/4 of the way... */
        if (step == 0 && center != ax_middle_angle)
            step = (center > ax_middle_angle) ? 1 : -1;            /* ...at least 1 count, so it converges */
        ax_middle_angle += step;
        if (ax_middle_angle >  300) ax_middle_angle =  300;        /* hard clamp +/-3 deg, safety */
        if (ax_middle_angle < -300) ax_middle_angle = -300;
        wmin = 32767; wmax = -32768; wcnt = 0;
    }
}
