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

/* Parts that only this board has. Their drivers are switched on one at a time, see below. */
#define AX_SPI_PORT          GPIOA        /* SPI1: PA5 SCK, PA6 MISO, PA7 MOSI */
#define AX_SPI_SCK           GPIO_Pin_5
#define AX_SPI_MISO          GPIO_Pin_6
#define AX_SPI_MOSI          GPIO_Pin_7
#define AX_FLASH_CS_PORT     GPIOC        /* PC13, 100k pull-up on the board */
#define AX_FLASH_CS_PIN      GPIO_Pin_13
#define AX_IMU_CS_PORT       GPIOA        /* PA10, 10k pull-up on the board */
#define AX_IMU_CS_PIN        GPIO_Pin_10
#define AX_CAN_PORT          GPIOB        /* CAN1 remap 1: PB8 RX, PB9 TX */
#define AX_CAN_RX            GPIO_Pin_8
#define AX_CAN_TX            GPIO_Pin_9
#define AX_CURRENT_A_PORT    GPIOA        /* PA1: motor A current, 0.5 V/A around half the supply */
#define AX_CURRENT_A_PIN     GPIO_Pin_1
#define AX_CURRENT_A_CHANNEL ADC_Channel_1
#define AX_CURRENT_B_PORT    GPIOB        /* PB1: motor B current */
#define AX_CURRENT_B_PIN     GPIO_Pin_1
#define AX_CURRENT_B_CHANNEL ADC_Channel_9
#endif

/* The Rev A extras. Each is brought up on its own, so each has a switch: 1 builds its driver in. */
#ifndef AX_USE_FLASH
#define AX_USE_FLASH     0   /* W25Q64 on SPI1, the flight recorder */
#endif
#ifndef AX_USE_CAN
#define AX_USE_CAN       0   /* CAN1 through the SN65HVD230 */
#endif
#ifndef AX_USE_CURRENT
#define AX_USE_CURRENT   0   /* motor currents from the two INA240 */
#endif
#ifndef AX_USE_ICM42688
#define AX_USE_ICM42688  0   /* ICM-42688-P on SPI1 in place of the MPU-6050 */
#endif
#define AX_USE_EXTRAS (AX_USE_FLASH || AX_USE_CAN || AX_USE_CURRENT || AX_USE_ICM42688)
#if AX_BOARD != AX_BOARD_REVA && AX_USE_EXTRAS
#error "These parts exist on Rev A only"
#endif

#endif
