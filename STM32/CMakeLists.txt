cmake_minimum_required(VERSION 3.20)
project(balancebot LANGUAGES C ASM)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS ON)

# Source groups and include paths from the Keil project; one executable per Keil target.
set(MPU_SOURCES
    Driver/ax_mpu6050/ax_imu_bus.c
    Driver/ax_mpu6050/ax_mpu6050.c
    Driver/ax_mpu6050/ax_mpu6050_dmp.c
    Driver/ax_mpu6050/eMPL/inv_mpu.c
    Driver/ax_mpu6050/eMPL/inv_mpu_dmp_motion_driver.c
)

set(AX_BOARD 0 CACHE STRING "Board: 0 breadboard, 1 Rev A")
if(NOT AX_BOARD MATCHES "^[01]$")
    message(FATAL_ERROR "AX_BOARD must be 0 or 1")
endif()

foreach(part IN ITEMS FLASH CAN CURRENT ICM42688)
    set(AX_USE_${part} 0 CACHE STRING "Enable Rev A ${part} (0 or 1)")
    if(NOT AX_USE_${part} MATCHES "^[01]$")
        message(FATAL_ERROR "AX_USE_${part} must be 0 or 1")
    endif()
    list(APPEND PART_DEFINES AX_USE_${part}=${AX_USE_${part}})
endforeach()

# How the MPU-6050 is read: 0 bit-banged I2C, 1 I2C2 blocking, 2 I2C2 with DMA (see ax_imu_bus.h)
set(AX_IMU_BUS 0 CACHE STRING "IMU bus mode: 0, 1 or 2")

# The Bluetooth link: baud rate of the HC-05, and 1 or 0 to force the two-way link on or off
# (by default only balancebot_sysid has it, see ax_robot.h)
set(AX_BT_BAUD 9600 CACHE STRING "HC-05 baud rate")
set(AX_BT_LINK "" CACHE STRING "Two-way Bluetooth link: empty for the default, 0 or 1")
list(APPEND PART_DEFINES AX_BT_BAUD=${AX_BT_BAUD})
if(NOT AX_BT_LINK STREQUAL "")
    list(APPEND PART_DEFINES AX_BT_LINK=${AX_BT_LINK})
endif()

set(STDPERIPH Libraries/STM32F10x_StdPeriph_Driver)
set(CMSIS Libraries/CMSIS/CM3)
set(SOURCES
    Robot/main.c
    Robot/stm32f10x_it.c
    Robot/system_stm32f10x.c
    Robot/ax_robot.c
    Robot/ax_balance.c
    Robot/ax_task.c
    Robot/ax_control.c
    Robot/ax_link.c
    Robot/ax_avoid.c
    Driver/ax_delay.c
    Driver/ax_led.c
    Driver/ax_sys.c
    Driver/ax_motor.c
    Driver/ax_encoder.c
    Driver/OLED.c
    Driver/ax_uart1.c
    Driver/ax_uart2.c
    ${MPU_SOURCES}
    Driver/ax_ursc.c
    FreeRTOS/src/croutine.c
    FreeRTOS/src/event_groups.c
    FreeRTOS/src/list.c
    FreeRTOS/src/queue.c
    FreeRTOS/src/tasks.c
    FreeRTOS/src/timers.c
    FreeRTOS/port/MemMang/heap_4.c
    FreeRTOS/port/GCC/ARM_CM3/port.c
    ${STDPERIPH}/src/misc.c
    ${STDPERIPH}/src/stm32f10x_adc.c
    ${STDPERIPH}/src/stm32f10x_bkp.c
    ${STDPERIPH}/src/stm32f10x_can.c
    ${STDPERIPH}/src/stm32f10x_cec.c
    ${STDPERIPH}/src/stm32f10x_crc.c
    ${STDPERIPH}/src/stm32f10x_dac.c
    ${STDPERIPH}/src/stm32f10x_dbgmcu.c
    ${STDPERIPH}/src/stm32f10x_dma.c
    ${STDPERIPH}/src/stm32f10x_exti.c
    ${STDPERIPH}/src/stm32f10x_flash.c
    ${STDPERIPH}/src/stm32f10x_fsmc.c
    ${STDPERIPH}/src/stm32f10x_gpio.c
    ${STDPERIPH}/src/stm32f10x_i2c.c
    ${STDPERIPH}/src/stm32f10x_iwdg.c
    ${STDPERIPH}/src/stm32f10x_pwr.c
    ${STDPERIPH}/src/stm32f10x_rcc.c
    ${STDPERIPH}/src/stm32f10x_rtc.c
    ${STDPERIPH}/src/stm32f10x_sdio.c
    ${STDPERIPH}/src/stm32f10x_spi.c
    ${STDPERIPH}/src/stm32f10x_tim.c
    ${STDPERIPH}/src/stm32f10x_usart.c
    ${STDPERIPH}/src/stm32f10x_wwdg.c
    ${CMSIS}/DeviceSupport/ST/STM32F10x/startup/gcc_ride7/startup_stm32f10x_md.s
    cmake/gcc_syscalls.c
)

if(AX_BOARD STREQUAL "1")
    list(APPEND SOURCES
        Driver/ax_vin.c
        Driver/ax_spi.c
        Driver/ax_w25q/ax_log.c
        Driver/ax_w25q/ax_w25q.c
        Driver/ax_can/ax_can.c
        Driver/ax_can/ax_can_msg.c
        Driver/ax_current/ax_current.c
        Driver/ax_current/ax_current_port.c
        Driver/ax_icm42688/ax_attitude.c
        Driver/ax_icm42688/ax_icm42688.c
        Driver/ax_icm42688/ax_icm42688_port.c
    )
    set(REVA_INCLUDES Driver/ax_w25q Driver/ax_can Driver/ax_current Driver/ax_icm42688)
endif()

set(LINKER_SCRIPT "${CMAKE_CURRENT_SOURCE_DIR}/cmake/stm32f103c8.ld")
foreach(target IN ITEMS balancebot balancebot_timing balancebot_sysid)
    add_executable(${target} ${SOURCES})
    set_target_properties(${target} PROPERTIES SUFFIX ".elf" LINK_DEPENDS "${LINKER_SCRIPT}")
    target_include_directories(${target} PRIVATE
        Robot
        ${STDPERIPH}/inc
        ${CMSIS}/CoreSupport
        ${CMSIS}/DeviceSupport/ST/STM32F10x
        Driver
        ${REVA_INCLUDES}
        FreeRTOS/include
        FreeRTOS/port/GCC/ARM_CM3
        Driver/ax_oled
        Driver/ax_mpu6050
        Driver/ax_mpu6050/eMPL
    )
    target_compile_definitions(${target} PRIVATE USE_STDPERIPH_DRIVER STM32F10X_MD AX_IMU_BUS=${AX_IMU_BUS} AX_BOARD=${AX_BOARD} ${PART_DEFINES})
    target_compile_options(${target} PRIVATE
        -mcpu=cortex-m3 -mthumb
        $<$<COMPILE_LANGUAGE:C>:-Os;-ffunction-sections;-fdata-sections;-Wall;-Wextra;--specs=nano.specs>
    )
    target_link_options(${target} PRIVATE
        -mcpu=cortex-m3 -mthumb -nostartfiles --specs=nano.specs
        "-T${LINKER_SCRIPT}"
        "-Wl,--gc-sections,-Map=${target}.map"
    )
    target_link_libraries(${target} PRIVATE m)
    add_custom_command(TARGET ${target} POST_BUILD
        COMMAND "${CMAKE_OBJCOPY}" -O binary "$<TARGET_FILE:${target}>" "${target}.bin"
        COMMAND "${CMAKE_OBJCOPY}" -O ihex "$<TARGET_FILE:${target}>" "${target}.hex"
        COMMAND "${CMAKE_SIZE}" "$<TARGET_FILE:${target}>"
        BYPRODUCTS "${target}.bin" "${target}.hex"
        VERBATIM
    )
endforeach()
target_compile_definitions(balancebot_timing PRIVATE AX_TIMING_PROBE=1)
target_compile_definitions(balancebot_sysid PRIVATE AX_SYSID_LOG=1 AX_SYSID_EXCITE=1)
