#include "ax_board.h"
#if AX_USE_FLASH || AX_USE_ICM42688
#include "ax_spi.h"
#include "ax_vin.h"
#include "ax_delay.h"

static uint16_t rate[2] = {SPI_BaudRatePrescaler_8, SPI_BaudRatePrescaler_8};
static uint8_t ready, remaining, depth, timeout;
static uint32_t saved;

static uint32_t mask_control(void)
{
	uint32_t old = __get_BASEPRI();
	__set_BASEPRI_MAX(6u << (8 - __NVIC_PRIO_BITS));
	__DSB();
	__ISB();
	return old;
}

static void pins(uint16_t a, uint16_t c, GPIOMode_TypeDef mode)
{
	GPIO_InitTypeDef pin = {a, GPIO_Speed_2MHz, mode};
	GPIO_Init(AX_SPI_PORT, &pin);
	pin.GPIO_Pin = c;
	GPIO_Init(AX_FLASH_CS_PORT, &pin);
}

static uint8_t powered(void)
{
	if (AX_VIN_BatteryPresent()) return 1;
	if (ready)
	{
		pins(AX_IMU_CS_PIN | AX_SPI_SCK | AX_SPI_MOSI, AX_FLASH_CS_PIN, GPIO_Mode_IN_FLOATING);
		ready = 0;
	}
	return 0;
}

uint8_t AX_SPI_Init(void)
{
	uint32_t old = mask_control();
	if (powered() && !ready)
	{
		GPIO_InitTypeDef pin = {AX_SPI_MISO, GPIO_Speed_50MHz, GPIO_Mode_IN_FLOATING};
		RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_GPIOC | RCC_APB2Periph_SPI1, ENABLE);
		GPIO_SetBits(AX_FLASH_CS_PORT, AX_FLASH_CS_PIN);
		GPIO_SetBits(AX_IMU_CS_PORT, AX_IMU_CS_PIN);
		pins(AX_IMU_CS_PIN, AX_FLASH_CS_PIN, GPIO_Mode_Out_PP);
		GPIO_Init(AX_SPI_PORT, &pin);
		SPI1->CR1 = SPI_Mode_Master | SPI_NSS_Soft | SPI_CPOL_High | SPI_CPHA_2Edge
			| SPI_BaudRatePrescaler_8 | SPI_CR1_SPE;
		pin.GPIO_Pin = AX_SPI_SCK | AX_SPI_MOSI;
		pin.GPIO_Mode = GPIO_Mode_AF_PP;
		GPIO_Init(AX_SPI_PORT, &pin);
		ready = 1;
	}
	__set_BASEPRI(old);
	return !ready;
}

void AX_SPI_SetSpeed(AX_SPI_Device dev, uint32_t max_hz)
{
	/* PCLK2 is 72 MHz. The F103 master tops out at 18 MHz. */
	uint32_t hz = 18000000;
	uint16_t br = SPI_BaudRatePrescaler_4;
	while (hz > max_hz && br <= SPI_BaudRatePrescaler_256)
	{
		br += SPI_CR1_BR_0;
		hz >>= 1;
	}
	rate[dev] = br;
}

void AX_SPI_Begin(AX_SPI_Device dev)
{
	uint32_t old = mask_control();
	if (depth++) return;   /* An inner pair cannot start another wire transaction. */
	saved = old;
	timeout = 0;
	remaining = 0;
	if (!powered() || !ready || rate[dev] > SPI_BaudRatePrescaler_256) return;

	uint16_t cr = SPI1->CR1;
	if ((cr & SPI_CR1_BR) != rate[dev])
	{
		SPI1->CR1 = cr & ~SPI_CR1_SPE;
		SPI1->CR1 = (cr & ~SPI_CR1_BR) | rate[dev];
	}
	remaining = AX_SPI_MAX_BYTES;
	if (dev == AX_SPI_FLASH) GPIO_ResetBits(AX_FLASH_CS_PORT, AX_FLASH_CS_PIN);
	else GPIO_ResetBits(AX_IMU_CS_PORT, AX_IMU_CS_PIN);
	AX_Delayus(1);   /* both selects are slow pins: let the edge finish before the first clock */
}

uint8_t AX_SPI_Transfer(const uint8_t *tx, uint8_t *rx, uint16_t len)
{
	if (depth != 1 || !remaining || len > remaining) return 1;
	remaining -= len;
	timeout = 1;
	while (len--)
	{
		unsigned n = 512;
		while (!(SPI1->SR & SPI_SR_TXE))
			if (!--n) return 1;
		SPI1->DR = tx ? *tx++ : 0xff;
		n = 512;
		while (!(SPI1->SR & SPI_SR_RXNE))
			if (!--n) return 1;
		uint8_t byte = SPI1->DR;
		if (rx) *rx++ = byte;
	}
	for (unsigned n = 512; n; --n)
		if (!(SPI1->SR & SPI_SR_BSY))
		{
			timeout = 0;
			return 0;
		}
	return 1;
}

void AX_SPI_End(AX_SPI_Device dev)
{
	if (!depth || --depth) return;
	if (ready)
	{
		if (dev == AX_SPI_FLASH) GPIO_SetBits(AX_FLASH_CS_PORT, AX_FLASH_CS_PIN);
		else GPIO_SetBits(AX_IMU_CS_PORT, AX_IMU_CS_PIN);
		if (timeout)
		{
			/* A late RXNE must not become the first byte of the next IMU read. */
			uint16_t cr = SPI1->CR1;
			SPI_I2S_DeInit(SPI1);
			SPI1->CR1 = cr;
		}
	}
	__set_BASEPRI(saved);
}
#endif
