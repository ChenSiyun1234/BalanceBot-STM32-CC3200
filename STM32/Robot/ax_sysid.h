/* System-identification build.
 *
 * AX_SYSID_LOG=1 records every control step and prints it on USART1 as
 *   SL <seq> <tilt> <gyro> <encA> <encB> <pwmL> <pwmR> <flags> <vx> <vw>
 * seq   step counter (wraps at 65536), so the PC can see gaps
 * tilt  pitch in 0.01 deg, gyro raw pitch rate (0.061 deg/s per count)
 * encA, encB  encoder counts in this 5 ms step as read from TIM2 / TIM3, TIM4 on Rev A (B counts the other way)
 * pwmL, pwmR  what was sent to the motor driver, -3600..3600 (0 while the motors are off)
 * flags 1 new IMU sample, 2 motors on, 4 test signal active, 8 motor test, 16 drive test, 32 command shaping on
 * vx, vw  forward (mm/s) and turn targets used by this step
 * SD <n> counts steps dropped because the buffer was full.
 *
 * AX_SYSID_EXCITE=1 also applies a known test signal, so the response can be fitted to a model:
 *  - cart balancing for 10 s: a +/- square PRBS is added to both motor commands for 60 s
 *    (three amplitudes, 20 s each);
 *  - cart lying on its side for 3 s (wheels free): the balance output is replaced by PWM steps
 *    and two slow ramps, to measure the motors on their own.
 * The automatic tests are one-shot. While balancing before or after them, send G for
 * +250, 0, -250, 0 mm/s (3 s each). This skips any pending automatic test. S cancels.
 * Over the Bluetooth link, test=0 cancels the automatic tests and test=1 makes them due again.
 * Flash recording uses the same sample without requiring live serial output.
 */
#ifndef AX_SYSID_H
#define AX_SYSID_H

#ifndef AX_SYSID_LOG
#error "include ax_robot.h first: it sets the AX_SYSID_LOG, AX_SYSID_EXCITE and AX_CMD_SHAPE defaults"
#endif
#if AX_SYSID_EXCITE && !AX_SYSID_LOG
#error "AX_SYSID_EXCITE needs AX_SYSID_LOG"
#endif

#include "ax_board.h"
#if AX_SYSID_LOG || AX_USE_FLASH
#include <stdint.h>

typedef struct
{
    uint16_t seq;
    int16_t tilt, gyro, enc_a, enc_b, pwm_l, pwm_r;
    uint16_t flags;
    int16_t vx, vw;
} AX_SYSID_Sample;

#if AX_USE_FLASH
#include "ax_log.h"
#include "ax_task.h"
_Static_assert(sizeof(AX_SYSID_Sample) == 20, "flash record size");
#endif

#if AX_SYSID_EXCITE
extern volatile char ax_sysid_request;
extern volatile int16_t ax_sysid_test;   /* 1 = an automatic test is due or running */
#endif
#if AX_SYSID_LOG
void AX_SYSID_PrintSamples(void);
#define AX_SYSID_Drain() AX_SYSID_PrintSamples();
#if AX_BT_LINK
/* The Bluetooth link takes samples here instead of having them printed. One consumer at a time. */
uint8_t AX_SYSID_Take(AX_SYSID_Sample *sample);   /* 0 = none waiting */
uint16_t AX_SYSID_Dropped(void);
#endif
#else
#define AX_SYSID_Drain()
#endif

/* Instantiate once, in the balance loop's translation unit. */
#ifdef AX_SYSID_IMPLEMENTATION
#include <stdio.h>

#define AX_SYSID_CAPACITY       128u
#define AX_SYSID_FLAG_FRESH     1u
#define AX_SYSID_FLAG_MOTORS    2u
#define AX_SYSID_FLAG_SIGNAL    4u
#define AX_SYSID_FLAG_MOTORTEST 8u
#define AX_SYSID_FLAG_DRIVE    16u
#define AX_SYSID_FLAG_SHAPE    32u

#if AX_SYSID_LOG
static volatile AX_SYSID_Sample ax_sysid_samples[AX_SYSID_CAPACITY];
static volatile uint32_t ax_sysid_head, ax_sysid_tail, ax_sysid_dropped;
#endif
static uint16_t ax_sysid_seq;
static uint16_t ax_sysid_signal_flags;   /* set by the test signal for the step being recorded */

#if AX_SYSID_EXCITE
#define AX_SYSID_SETTLE_STEPS  2000u   /* 10 s of balancing before the test signal starts */
#define AX_SYSID_CHIP_STEPS      20u   /* one PRBS bit lasts 100 ms */
#define AX_SYSID_LEVEL_STEPS   4000u   /* 20 s at each amplitude */
#define AX_SYSID_SIDE_ROLL     6000    /* |roll| above 60 deg means the cart lies on its side */
#define AX_SYSID_SIDE_STEPS     600u   /* ... for 3 s */

#define AX_SYSID_LEG_STEPS      600u

volatile char ax_sysid_request;
volatile int16_t ax_sysid_test = 1;
static uint8_t ax_sysid_mode;   /* 0 waiting, 1 motor test, 2 PRBS, 3 automatic tests finished */

static void AX_SYSID_Finish(void)
{
    ax_sysid_mode = 3;
    ax_sysid_test = 0;
}

/* Apply the target before the velocity loop. Leave any intervening stop alone. */
static void AX_SYSID_Drive(uint8_t fresh)
{
    static const int16_t target[] = { 250, 0, -250, 0 };
    static uint16_t step;
    static uint8_t missed = 20;
    int dev = ax_balance_angle - ax_middle_angle;
    char request = ax_sysid_request;
    ax_sysid_request = 0;
    ax_sysid_signal_flags = 0;

    /* The software bus has no age watchdog. Allow the normal held samples. */
    if (fresh)
        missed = 0;
    else if (missed < 20)
        ++missed;

    if (step && ax_robot_vx != target[(step - 1u) / AX_SYSID_LEG_STEPS])
    {
        step = 0;
        return;
    }
    if (request == 'S' || !ax_robot_move_enable || AX_IMU_STALE || missed >= 20
        || dev > 4500 || dev < -4500 || abs(ax_angle_data[0]) > AX_SYSID_SIDE_ROLL)
    {
        if (step)
            ax_robot_vx = 0;
        step = 0;
        return;
    }
    if (!step)
    {
        if (request != 'G' || abs(dev) >= 1000 || (ax_sysid_mode != 0 && ax_sysid_mode != 3))
            return;
        AX_SYSID_Finish();
    }
    if (step % AX_SYSID_LEG_STEPS == 0u)
        ax_robot_vx = target[step / AX_SYSID_LEG_STEPS];
    ax_robot_vw = 0;
    ax_sysid_signal_flags = AX_SYSID_FLAG_DRIVE;
    if (++step == 4u * AX_SYSID_LEG_STEPS)
        step = 0;
}

/* Motor test: +level 0.6 s, off 0.4 s, -level 0.6 s, off 0.4 s for each level, then a slow ramp
   each way to find where the wheels start to turn. */
static int16_t AX_SYSID_MotorTestPwm(uint32_t n, uint8_t *done)
{
    static const int16_t level[8] = { 300, 600, 900, 1200, 1800, 2400, 3000, 3600 };
    uint32_t phase;

    if (n < 8u * 400u)
    {
        phase = n % 400u;
        if (phase < 120u)
            return level[n / 400u];
        if (phase >= 200u && phase < 320u)
            return (int16_t)-level[n / 400u];
        return 0;
    }
    n -= 8u * 400u;
    if (n < 1400u)
        return (int16_t)(n / 2u);                       /* 0 -> +700 over 7 s */
    if (n < 1500u)
        return 0;
    if (n < 2900u)
        return (int16_t)-(int16_t)((n - 1500u) / 2u);   /* 0 -> -700 over 7 s */
    *done = 1;
    return 0;
}

/* Adjust (balancing) or replace (motor test) this step's motor commands.
   roll and tilt_dev in 0.01 deg; *motors_on is the balance loop's enable and may be forced on. */
static void AX_SYSID_Signal(int16_t roll, int16_t tilt_dev, int32_t *pwm_l, int32_t *pwm_r, uint8_t *motors_on, uint8_t imu_stale)
{
    static uint32_t side_steps, balance_steps, n;
    static uint16_t lfsr = 0xACE1u;
    uint8_t done = 0;
    int16_t pwm;

    if (imu_stale)
    {
        AX_SYSID_Finish();   /* Never force the motors on after losing the IMU. */
        return;
    }
    if (!ax_sysid_test)
        ax_sysid_mode = 3;
    else if (ax_sysid_mode == 3 && !ax_sysid_signal_flags)   /* asked for again, and no drive test running */
    {
        ax_sysid_mode = 0;
        side_steps = balance_steps = 0;
        lfsr = 0xACE1u;
    }
    switch (ax_sysid_mode)
    {
    case 0:
        side_steps = (roll > AX_SYSID_SIDE_ROLL || roll < -AX_SYSID_SIDE_ROLL) ? side_steps + 1u : 0u;
        balance_steps = (*motors_on && tilt_dev < 1000 && tilt_dev > -1000) ? balance_steps + 1u : 0u;
        if (side_steps >= AX_SYSID_SIDE_STEPS)
        {
            ax_sysid_mode = 1;
            n = 0;
        }
        else if (balance_steps >= AX_SYSID_SETTLE_STEPS)
        {
            ax_sysid_mode = 2;
            n = 0;
        }
        break;

    case 1:
        if (roll < AX_SYSID_SIDE_ROLL && roll > -AX_SYSID_SIDE_ROLL)
        {
            AX_SYSID_Finish();           /* picked up: the balance loop takes over */
            break;
        }
        pwm = AX_SYSID_MotorTestPwm(n++, &done);
        *pwm_l = pwm;
        *pwm_r = pwm;
        *motors_on = 1;
        ax_sysid_signal_flags = AX_SYSID_FLAG_SIGNAL | AX_SYSID_FLAG_MOTORTEST;
        if (done)
            AX_SYSID_Finish();
        break;

    case 2:
        if (!*motors_on)
        {
            AX_SYSID_Finish();           /* fell or was picked up */
            break;
        }
        if (n % AX_SYSID_CHIP_STEPS == 0u)
            lfsr = (uint16_t)((lfsr >> 1) ^ (uint16_t)(-(int16_t)(lfsr & 1u) & 0xB400));
        {
            static const int16_t level[3] = { 250, 400, 550 };
            pwm = level[n / AX_SYSID_LEVEL_STEPS];
        }
        if (!(lfsr & 1u))
            pwm = (int16_t)-pwm;
        *pwm_l += pwm;
        *pwm_r += pwm;
        ax_sysid_signal_flags = AX_SYSID_FLAG_SIGNAL;
        if (++n >= 3u * AX_SYSID_LEVEL_STEPS)
            AX_SYSID_Finish();
        break;

    default:
        break;
    }
}
#define AX_SYSID_SIGNAL(roll, tilt_dev, pwm_l, pwm_r, motors_on) \
    AX_SYSID_Signal((roll), (tilt_dev), &(pwm_l), &(pwm_r), &(motors_on), AX_IMU_STALE);
#define AX_SYSID_DRIVE(fresh) AX_SYSID_Drive(fresh);
#else
#define AX_SYSID_SIGNAL(roll, tilt_dev, pwm_l, pwm_r, motors_on)
#define AX_SYSID_DRIVE(fresh)
#endif

static void AX_SYSID_Record(uint8_t fresh, int16_t tilt, int16_t gyro, int16_t enc_a, int16_t enc_b,
                            int16_t pwm_l, int16_t pwm_r, uint8_t motors_on)
{
#if AX_SYSID_LOG
    uint32_t head = ax_sysid_head, slot;
#endif
    uint16_t seq = ax_sysid_seq++;
    uint16_t flags = (fresh ? AX_SYSID_FLAG_FRESH : 0u)
                   | (motors_on ? AX_SYSID_FLAG_MOTORS : 0u) | ax_sysid_signal_flags;
#if AX_CMD_SHAPE
    if (ax_cmd_shape) flags |= AX_SYSID_FLAG_SHAPE;
#endif
#if AX_USE_FLASH
    AX_SYSID_Sample sample = {
        seq, tilt, gyro, enc_a, enc_b, pwm_l, pwm_r,
        flags, ax_robot_vx, ax_robot_vw
    };
    if (ax_log_state == LOG_RECORDING) AX_LOG_Append(&sample);
    if (ax_log_state == LOG_DUMPING) return;   /* keep live SL out of the replay */
#endif
#if AX_SYSID_LOG

    if (head - ax_sysid_tail == AX_SYSID_CAPACITY)
    {
        ++ax_sysid_dropped;
        return;
    }
    slot = head & (AX_SYSID_CAPACITY - 1u);
#if AX_USE_FLASH
    ax_sysid_samples[slot] = sample;
#else
    ax_sysid_samples[slot].seq = seq;
    ax_sysid_samples[slot].tilt = tilt;
    ax_sysid_samples[slot].gyro = gyro;
    ax_sysid_samples[slot].enc_a = enc_a;
    ax_sysid_samples[slot].enc_b = enc_b;
    ax_sysid_samples[slot].pwm_l = pwm_l;
    ax_sysid_samples[slot].pwm_r = pwm_r;
    ax_sysid_samples[slot].flags = flags;
    ax_sysid_samples[slot].vx = ax_robot_vx;
    ax_sysid_samples[slot].vw = ax_robot_vw;
#endif
    ax_sysid_head = head + 1u;           /* publish after the slot is complete */
#endif
}
#define AX_SYSID_RECORD(fresh, tilt, gyro, enc_a, enc_b, pwm_l, pwm_r, motors_on) \
    AX_SYSID_Record((fresh), (tilt), (gyro), (enc_a), (enc_b), (int16_t)(pwm_l), (int16_t)(pwm_r), (motors_on));

#if AX_SYSID_LOG
#if AX_BT_LINK
uint8_t AX_SYSID_Take(AX_SYSID_Sample *sample)
{
    uint32_t tail = ax_sysid_tail;

    if (tail == ax_sysid_head) return 0;
    *sample = ax_sysid_samples[tail & (AX_SYSID_CAPACITY - 1u)];
    ax_sysid_tail = tail + 1u;
    return 1;
}

uint16_t AX_SYSID_Dropped(void) { return (uint16_t)ax_sysid_dropped; }
#endif

void AX_SYSID_PrintSamples(void)
{
    static uint32_t reported_drops;
    uint32_t tail, slot, dropped;

#if AX_USE_EXTRAS
    for (unsigned i = 0; i < 5 && (tail = ax_sysid_tail) != ax_sysid_head; ++i)
#else
    while ((tail = ax_sysid_tail) != ax_sysid_head)
#endif
    {
        slot = tail & (AX_SYSID_CAPACITY - 1u);
        printf("SL %u %d %d %d %d %d %d %u %d %d\r\n",
               (unsigned)ax_sysid_samples[slot].seq,
               (int)ax_sysid_samples[slot].tilt, (int)ax_sysid_samples[slot].gyro,
               (int)ax_sysid_samples[slot].enc_a, (int)ax_sysid_samples[slot].enc_b,
               (int)ax_sysid_samples[slot].pwm_l, (int)ax_sysid_samples[slot].pwm_r,
               (unsigned)ax_sysid_samples[slot].flags,
               (int)ax_sysid_samples[slot].vx, (int)ax_sysid_samples[slot].vw);
        ax_sysid_tail = tail + 1u;
    }
    dropped = ax_sysid_dropped;
    if (dropped != reported_drops)
    {
        printf("SD %lu\r\n", (unsigned long)dropped);
        reported_drops = dropped;
    }
}
#endif
#endif /* AX_SYSID_IMPLEMENTATION */

#else
#define AX_SYSID_Drain()
#define AX_SYSID_SIGNAL(roll, tilt_dev, pwm_l, pwm_r, motors_on)
#define AX_SYSID_DRIVE(fresh)
#define AX_SYSID_RECORD(fresh, tilt, gyro, enc_a, enc_b, pwm_l, pwm_r, motors_on)
#endif

#endif
