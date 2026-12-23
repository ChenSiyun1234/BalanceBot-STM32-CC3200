/* ax_link.h - two-way Bluetooth link for tools/cart_link.py (AX_BT_LINK=1).
 *
 * The HC-05 also carries the single-letter commands of ax_control.c. A '$' starts a request here
 * and a newline ends it, so the letters inside a request never act as commands.
 *
 * Every message is one line of ASCII in both directions:  <body>*<CRC>\n
 * Bytes above 127 are ignored. The PC puts some in front of a request: at the wrong baud rate they
 * arrive as framing errors, and until those stop for a second no letter but S is obeyed.
 * The CRC is CRC-16/CCITT (0x1021, start 0xFFFF) of the body, as four upper-case hex digits.
 *
 * To the cart:
 *   $?           list the parameters, then one I line
 *   $vKp         read one parameter
 *   $vKp=2400    set it. Out-of-range values are refused, not clamped
 *   $state=10    send state lines, this many per second (0 stops them)
 *   $log=1       send every control step (needs 115200 baud), $log=2 reads the flash recorder (Rev A)
 * Both streams stop 5 s after the last good request, so the PC repeats its request while it listens.
 *
 * From the cart:
 *   P <name> <value> <lowest> <highest>
 *   I <key>=<value> ...
 *   E <name> <reason>
 *   T<base64>    state, AX_LINK_State below
 *   S<base64>    one control step: the 20 bytes of AX_SYSID_Sample, the fields of an SL line
 *   F <session>  a recorded session starts,  L <records> <dropped>  the recorder is read out
 * Multi-byte fields are little-endian. The base64 has no padding.
 */
#ifndef AX_LINK_H
#define AX_LINK_H

#include <stdint.h>

/* HC-05 in AT mode (button held while the power comes on): switch it between 9600 and 115200 baud,
   save the rate for the next start, show the result on the OLED and wait for a power cycle. Returns at once in normal use. */
void AX_LINK_SetupModule(void);

uint8_t AX_LINK_Byte(uint8_t c);       /* 1 = the byte belongs to a request, 0 = treat it as a command */
void AX_LINK_Tick(uint16_t vin_mv);    /* every 20 ms from Control_Task, vin_mv 0 = not measured */
uint8_t AX_LINK_TakesLog(void);        /* live samples go to the link instead of USART1 */
uint8_t AX_LINK_Fetching(void);        /* the link reads the flash recorder, not USART1 */

enum
{
	AX_LINK_ARMED = 1, AX_LINK_VELOCITY = 2, AX_LINK_TURN = 4, AX_LINK_MIDCAL = 8,
	AX_LINK_AVOIDING = 16, AX_LINK_SHAPING = 32,
	AX_LINK_CONFIG = 6,     /* two bits: g_cfg_state */
	AX_LINK_RECORDER = 8    /* three bits: ax_log_state */
};

typedef struct
{
	uint16_t ms;                       /* tick count, wraps */
	int16_t tilt, gyro;                /* 0.01 deg, 0.061 deg/s */
	int16_t vel_l, vel_r;              /* mm/s */
	int16_t pwm_l, pwm_r;              /* -3600..3600 */
	uint16_t vin_mv;                   /* battery, 0 = not measured */
	int16_t mid;                       /* balance midpoint, 0.01 deg */
	uint16_t flags;
	int16_t vx, vw;                    /* drive targets */
	uint16_t distance;                 /* cm */
	uint16_t dropped;                  /* control steps lost because the buffer was full */
} AX_LINK_State;

#endif
