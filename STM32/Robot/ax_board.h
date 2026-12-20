#ifndef AX_BOARD_H
#define AX_BOARD_H

#define AX_BOARD_BREADBOARD  0   /* the hand-wired cart, as it runs today */
#define AX_BOARD_REVA        1   /* main board Rev A */
#ifndef AX_BOARD
#define AX_BOARD AX_BOARD_BREADBOARD
#endif

_Static_assert(AX_BOARD == AX_BOARD_BREADBOARD || AX_BOARD == AX_BOARD_REVA,
               "AX_BOARD must be 0 or 1");

#if AX_BOARD == AX_BOARD_BREADBOARD
#define AX_ENC_B_TIM       TIM3
#define AX_ENC_B_CLOCK     RCC_APB1Periph_TIM3
#define AX_ENC_B_REMAP     GPIO_PartialRemap_TIM3
#define AX_ENC_B_CH1       GPIO_Pin_4   /* PB4 E2A */
#define AX_ENC_B_CH2       GPIO_Pin_5   /* PB5 E2B */

#define AX_IMU_INT_PORT    GPIOA        /* PA5 */
#define AX_IMU_INT_CLOCK   RCC_APB2Periph_GPIOA
#define AX_IMU_INT_SOURCE  GPIO_PortSourceGPIOA
#define AX_IMU_ROTATED     0

#define AX_OLED_PORT       GPIOB
#define AX_OLED_CLOCK      RCC_APB2Periph_GPIOB
#define AX_OLED_GND        GPIO_Pin_6
#define AX_OLED_VCC        GPIO_Pin_7
#define AX_OLED_SCL        GPIO_Pin_8
#define AX_OLED_SDA        GPIO_Pin_9
#define AX_OLED_SPEED      GPIO_Speed_50MHz
#define AX_OLED_SEG        0xA1
#define AX_OLED_COM        0xC8

#define AX_PROBE_PORT      GPIOA
#define AX_PROBE_CLOCK     RCC_APB2Periph_GPIOA
#define AX_PROBE_PIN       GPIO_Pin_0
#define AX_LED_PIN         GPIO_Pin_13  /* PC13 */
#define AX_UART1_RX_PIN    GPIO_Pin_10  /* PA10 */

#else /* Rev A */
#define AX_ENC_B_TIM       TIM4
#define AX_ENC_B_CLOCK     RCC_APB1Periph_TIM4
#define AX_ENC_B_CH1       GPIO_Pin_6   /* PB6 E2A */
#define AX_ENC_B_CH2       GPIO_Pin_7   /* PB7 E2B */

#define AX_IMU_INT_PORT    GPIOB        /* PB5 */
#define AX_IMU_INT_CLOCK   RCC_APB2Periph_GPIOB
#define AX_IMU_INT_SOURCE  GPIO_PortSourceGPIOB
#define AX_IMU_ROTATED     1

#define AX_OLED_PORT       GPIOC        /* 3.3 V rail */
#define AX_OLED_CLOCK      RCC_APB2Periph_GPIOC
#define AX_OLED_SCL        GPIO_Pin_14
#define AX_OLED_SDA        GPIO_Pin_15
#define AX_OLED_SPEED      GPIO_Speed_2MHz
#define AX_OLED_SEG        0xA0
#define AX_OLED_COM        0xC0

#define AX_PROBE_PORT      GPIOB
#define AX_PROBE_CLOCK     RCC_APB2Periph_GPIOB
#define AX_PROBE_PIN       GPIO_Pin_4
/* PC13 and PA10 are chip selects. Leave both as inputs. */
#define AX_VIN_PIN         GPIO_Pin_0   /* PA0 */
#define AX_VIN_CHANNEL     ADC_Channel_0
#endif

#endif
