#include "ax_imu_bus.h"

#if AX_IMU_BUS != AX_IMU_BUS_SOFT
#include "ax_mpu6050.h"

#define SCL GPIO_Pin_10
#define SDA GPIO_Pin_11
/* Poll limit for one bus event: about 0.5 ms at 72 MHz. The longest normal wait is two
   bytes, 45 us at 400 kHz. */
#define POLLS 4096u
#define ERRORS (I2C_SR1_BERR | I2C_SR1_ARLO | I2C_SR1_AF | I2C_SR1_OVR | I2C_SR1_TIMEOUT)

volatile uint32_t g_imu_bus_errors, g_imu_bus_recoveries, g_imu_overruns;

/* Keep recovery independent of the system tick. */
static void settle(void)
{
    for (unsigned i = 0; i < 144; ++i)
        __NOP();
}

static void configure(void)
{
    I2C_InitTypeDef bus;
    GPIO_InitTypeDef pins = {SCL | SDA, GPIO_Speed_50MHz, GPIO_Mode_AF_OD};

    GPIO_Init(GPIOB, &pins);
    I2C_SoftwareResetCmd(I2C2, ENABLE);
    I2C_SoftwareResetCmd(I2C2, DISABLE);
    I2C_StructInit(&bus);
    bus.I2C_ClockSpeed = 400000;
    bus.I2C_Ack = I2C_Ack_Enable;
    I2C_Init(I2C2, &bus);
}

static void recover(void)
{
    GPIO_InitTypeDef pins = {SCL | SDA, GPIO_Speed_50MHz, GPIO_Mode_Out_OD};

    ++g_imu_bus_recoveries;
    I2C_Cmd(I2C2, DISABLE);
    GPIO_SetBits(GPIOB, SCL | SDA);
    GPIO_Init(GPIOB, &pins);
    settle();
    for (unsigned i = 0; i < 9 && !(GPIOB->IDR & SDA); ++i)
    {
        GPIO_ResetBits(GPIOB, SCL);
        settle();
        GPIO_SetBits(GPIOB, SCL);
        settle();
    }

    /* Toggle both lines even for a false BUSY, then make a STOP. */
    GPIO_ResetBits(GPIOB, SDA);
    settle();
    GPIO_ResetBits(GPIOB, SCL);
    settle();
    GPIO_SetBits(GPIOB, SCL);
    settle();
    GPIO_SetBits(GPIOB, SDA);
    settle();
    configure();
}

static uint8_t idle(void)
{
    for (unsigned i = 0; i < POLLS; ++i)
        if (!(I2C2->CR1 & I2C_CR1_STOP) && !(I2C2->SR2 & I2C_SR2_BUSY)
            && (GPIOB->IDR & (SCL | SDA)) == (SCL | SDA))
            return 1;
    return 0;
}

void AX_IMU_BusInit(void)
{
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_I2C2, ENABLE);
    configure();
    if (!idle())
        recover();

#if AX_IMU_BUS == AX_IMU_BUS_HW_DMA
    RCC_AHBPeriphClockCmd(RCC_AHBPeriph_DMA1, ENABLE);
    DMA_DeInit(DMA1_Channel5);
    NVIC_SetPriority(DMA1_Channel5_IRQn, 6);
    NVIC_EnableIRQ(DMA1_Channel5_IRQn);
#endif
}

static uint8_t recover_error(void)
{
    ++g_imu_bus_errors;
    I2C2->SR1 = (uint16_t)~ERRORS;
    (void)idle();
    recover();
    return 1;
}

static uint8_t failed(void)
{
    I2C_GenerateSTOP(I2C2, ENABLE);
    return recover_error();
}

static uint8_t finish(void)
{
    if (!idle() || (I2C2->SR1 & ERRORS))
        return recover_error();
    /* A late DMA interrupt lets the master clock in a byte or two past the packet. */
    for (unsigned i = 0; i < 2 && (I2C2->SR1 & I2C_SR1_RXNE); ++i)
        (void)I2C2->DR;
    I2C_NACKPositionConfig(I2C2, I2C_NACKPosition_Current);
    I2C_AcknowledgeConfig(I2C2, ENABLE);
    return 0;
}

/* Reading SR2 here would release ADDR before the receiver is ready. */
static uint8_t wait_sr1(uint16_t flag)
{
    for (unsigned i = 0; i < POLLS; ++i)
    {
        uint16_t sr = I2C2->SR1;
        if (sr & ERRORS)
            return 0;
        if (sr & flag)
            return 1;
    }
    return 0;
}

static uint8_t address(uint8_t dev, uint8_t direction)
{
    I2C_GenerateSTART(I2C2, ENABLE);
    if (!wait_sr1(I2C_SR1_SB))
        return 0;
    I2C_Send7bitAddress(I2C2, dev << 1, direction);
    return wait_sr1(I2C_SR1_ADDR);
}

static void clear_addr(void)
{
    (void)I2C2->SR1;
    (void)I2C2->SR2;
}

static uint8_t select_reg(uint8_t dev, uint8_t reg)
{
    if (!idle() || !address(dev, I2C_Direction_Transmitter))
        return 0;
    clear_addr();
    I2C_SendData(I2C2, reg);
    return wait_sr1(I2C_SR1_BTF);
}

uint8_t MPU6050_I2C_Write(uint8_t dev, uint8_t reg, uint8_t len, const uint8_t *data)
{
    if (!select_reg(dev, reg))
        return failed();
    for (unsigned i = 0; i < len; ++i)
    {
        I2C_SendData(I2C2, data[i]);
        if (!wait_sr1(I2C_SR1_BTF))
            return failed();
    }
    I2C_GenerateSTOP(I2C2, ENABLE);
    return finish();
}

uint8_t MPU6050_I2C_Read(uint8_t dev, uint8_t reg, uint8_t len, uint8_t *data)
{
    uint32_t mask = __get_PRIMASK();

    if (!len || !select_reg(dev, reg))
        return failed();
    if (len == 2)
        I2C_NACKPositionConfig(I2C2, I2C_NACKPosition_Next);
    if (!address(dev, I2C_Direction_Receiver))
        return failed();

    if (len == 1)                       /* AN2824: NACK the only byte. */
    {
        I2C_AcknowledgeConfig(I2C2, DISABLE);
        __disable_irq();
        clear_addr();
        I2C_GenerateSTOP(I2C2, ENABLE);
        __set_PRIMASK(mask);
    }
    else if (len == 2)                  /* AN2824: POS moves the NACK to byte two. */
    {
        __disable_irq();
        clear_addr();
        I2C_AcknowledgeConfig(I2C2, DISABLE);
        __set_PRIMASK(mask);
        if (!wait_sr1(I2C_SR1_BTF))
            return failed();
        __disable_irq();
        I2C_GenerateSTOP(I2C2, ENABLE);
        *data++ = I2C_ReceiveData(I2C2);
        __set_PRIMASK(mask);
    }
    else                                /* AN2824: hold SCL at BTF with three left. */
    {
        clear_addr();
        while (len > 3)
        {
            if (!wait_sr1(I2C_SR1_RXNE))
                return failed();
            *data++ = I2C_ReceiveData(I2C2);
            --len;
        }
        if (!wait_sr1(I2C_SR1_BTF))
            return failed();
        I2C_AcknowledgeConfig(I2C2, DISABLE);
        *data++ = I2C_ReceiveData(I2C2);
        if (!wait_sr1(I2C_SR1_BTF))
            return failed();
        __disable_irq();
        I2C_GenerateSTOP(I2C2, ENABLE);
        *data++ = I2C_ReceiveData(I2C2);
        __set_PRIMASK(mask);
    }
    if (!wait_sr1(I2C_SR1_RXNE))
        return recover_error();
    *data = I2C_ReceiveData(I2C2);
    return finish();
}

#if AX_IMU_BUS == AX_IMU_BUS_HW_DMA
static volatile uint8_t dma_ticks;   /* 0 idle, 1 at launch, 7 after six 1 ms ticks */

uint8_t AX_IMU_DMAActive(void)
{
    return dma_ticks != 0;
}

/* Backstop if PA5 stops too. Cleanup runs at the same priority as EXTI. */
void AX_IMU_DMATick(void)
{
    if (dma_ticks && dma_ticks < 7 && ++dma_ticks == 7)
        NVIC_SetPendingIRQ(DMA1_Channel5_IRQn);
}

uint8_t AX_IMU_DMAStart(uint8_t *packet, uint8_t len)
{
    DMA_InitTypeDef rx;

    if (!select_reg(MPU6050_ADDR, MPU6050_FIFO_RW_REG)
        || !address(MPU6050_ADDR, I2C_Direction_Receiver))
        return failed();

    DMA_StructInit(&rx);
    rx.DMA_PeripheralBaseAddr = (uint32_t)&I2C2->DR;
    rx.DMA_MemoryBaseAddr = (uint32_t)packet;
    rx.DMA_MemoryInc = DMA_MemoryInc_Enable;
    rx.DMA_BufferSize = len;
    rx.DMA_Priority = DMA_Priority_High;
    DMA_Init(DMA1_Channel5, &rx);
    DMA_ClearFlag(DMA1_FLAG_GL5);
    DMA_ITConfig(DMA1_Channel5, DMA_IT_TC | DMA_IT_TE, ENABLE);
    I2C_DMALastTransferCmd(I2C2, ENABLE);
    DMA_Cmd(DMA1_Channel5, ENABLE);
    I2C_DMACmd(I2C2, ENABLE);
    dma_ticks = 1;
    clear_addr();
    return 0;
}

/* Check SR1 at completion or the next EXTI, including errors that stall DMA. */
uint8_t AX_IMU_DMAFinish(uint8_t abort)
{
    uint32_t flags = DMA1->ISR;
    uint16_t errors = I2C2->SR1 & ERRORS;
    uint8_t expired = dma_ticks == 7;

    I2C_GenerateSTOP(I2C2, ENABLE);
    I2C_DMACmd(I2C2, DISABLE);
    I2C_DMALastTransferCmd(I2C2, DISABLE);
    DMA_Cmd(DMA1_Channel5, DISABLE);
    DMA_ClearFlag(DMA1_FLAG_GL5);
    NVIC_ClearPendingIRQ(DMA1_Channel5_IRQn);
    dma_ticks = 0;
    if (abort)
        ++g_imu_overruns;
    if (abort || expired || errors || !(flags & DMA1_FLAG_TC5) || (flags & DMA1_FLAG_TE5))
        return recover_error();
    return finish();
}
#endif
#endif
