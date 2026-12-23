/* ax_uart2.c - HC-05 Bluetooth on USART2 (PA2=TX, PA3=RX).
 *
 * Simple character-command link: the RX interrupt drops each received byte into a
 * small ring buffer; AX_UART2_GetCmd() pops one. The command set (F/B/L/R/S /
 * O / E / Q ...) is interpreted in ax_control.c. (The OpenCTR X-protocol frame
 * parser + live-PID-tuning path was replaced by this for the simple-app build.)
 *
 * With AX_BT_LINK=1 it also sends (ax_link.c). DMA1 channel 7 does the sending and nothing waits for
 * it or takes an interrupt, so the balance loop never sees it.
 */
#include "ax_robot.h"
#include "ax_uart2.h"

#if AX_BT_LINK
#define U2_RXBUF 128                     /* a request arrives in one burst */
#define U2_TXBUF 224                     /* 19 ms at 115200, so each 20 ms tick can start the next half */
static uint8_t  u2_tx[2][U2_TXBUF];      /* one half fills while the DMA sends the other */
static uint8_t  u2_half;
static uint16_t u2_used;
volatile uint8_t ax_uart2_errors;
#else
#define U2_RXBUF 16                      /* power-of-two-ish small ring buffer */
#endif
static volatile uint8_t u2_buf[U2_RXBUF];
static volatile uint8_t u2_head = 0;     /* ISR writes here */
static volatile uint8_t u2_tail = 0;     /* GetCmd reads here */

void AX_UART2_Init(uint32_t baud)
{
	GPIO_InitTypeDef GPIO_InitStructure;
	USART_InitTypeDef USART_InitStructure;
	NVIC_InitTypeDef NVIC_InitStructure;

	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);   /* HC-05 on USART2: PA2=TX, PA3=RX */

	GPIO_InitStructure.GPIO_Pin = GPIO_Pin_2;
	GPIO_InitStructure.GPIO_Mode = GPIO_Mode_AF_PP;
	GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(GPIOA, &GPIO_InitStructure);

	GPIO_InitStructure.GPIO_Pin = GPIO_Pin_3;
	GPIO_InitStructure.GPIO_Mode = GPIO_Mode_IN_FLOATING;
	GPIO_Init(GPIOA, &GPIO_InitStructure);

	RCC_APB1PeriphClockCmd(RCC_APB1Periph_USART2, ENABLE);

	USART_InitStructure.USART_BaudRate = baud;
	USART_InitStructure.USART_WordLength = USART_WordLength_8b;
	USART_InitStructure.USART_StopBits = USART_StopBits_1;
	USART_InitStructure.USART_Parity = USART_Parity_No;
	USART_InitStructure.USART_HardwareFlowControl = USART_HardwareFlowControl_None;
	USART_InitStructure.USART_Mode = USART_Mode_Rx | USART_Mode_Tx;
	USART_Init(USART2, &USART_InitStructure);

	NVIC_InitStructure.NVIC_IRQChannel = USART2_IRQn;
	NVIC_InitStructure.NVIC_IRQChannelPreemptionPriority = 2;
	NVIC_InitStructure.NVIC_IRQChannelSubPriority = 1;
	NVIC_InitStructure.NVIC_IRQChannelCmd = ENABLE;
	NVIC_Init(&NVIC_InitStructure);

	USART_ITConfig(USART2, USART_IT_RXNE, ENABLE);
	USART_Cmd(USART2, ENABLE);

#if AX_BT_LINK
	RCC_AHBPeriphClockCmd(RCC_AHBPeriph_DMA1, ENABLE);
	DMA1_Channel7->CPAR = (uint32_t)&USART2->DR;
	DMA1_Channel7->CCR = DMA_DIR_PeripheralDST | DMA_MemoryInc_Enable;   /* bytes, one shot, no interrupt */
	USART_DMACmd(USART2, USART_DMAReq_Tx, ENABLE);
#endif
}

#if AX_BT_LINK
uint16_t AX_UART2_Room(void)
{
	return (uint16_t)(U2_TXBUF - u2_used);
}

void AX_UART2_Write(const void *data, uint16_t len)
{
	if (len > AX_UART2_Room()) return;
	memcpy(u2_tx[u2_half] + u2_used, data, len);
	u2_used = (uint16_t)(u2_used + len);
}

void AX_UART2_Send(void)
{
	if (!u2_used || DMA1_Channel7->CNDTR) return;
	DMA_Cmd(DMA1_Channel7, DISABLE);          /* the address and count only load while it is off */
	DMA1_Channel7->CMAR = (uint32_t)u2_tx[u2_half];
	DMA1_Channel7->CNDTR = u2_used;
	DMA_Cmd(DMA1_Channel7, ENABLE);
	u2_half ^= 1;
	u2_used = 0;
}

void AX_UART2_SetBaud(uint32_t baud)
{
	RCC_ClocksTypeDef clocks;

	RCC_GetClocksFreq(&clocks);
	DMA_Cmd(DMA1_Channel7, DISABLE);
	DMA1_Channel7->CNDTR = 0;
	u2_used = 0;
	USART2->BRR = (uint16_t)((clocks.PCLK1_Frequency + baud / 2) / baud);
	u2_tail = u2_head;
	ax_uart2_errors = 0;
}
#endif

void USART2_IRQHandler(void)
{
	uint8_t res, next;

#if AX_BT_LINK
	/* Status, then data: that clears an overrun too, which would otherwise raise this interrupt for ever. */
	uint16_t status = USART2->SR;
	res = (uint8_t)USART2->DR;
	if (status & USART_FLAG_RXNE)
	{
		/* Framing errors mean the module talks at another baud rate. Every message is ASCII. */
		if ((status & USART_FLAG_FE) && ax_uart2_errors < 255) ++ax_uart2_errors;
		if ((status & USART_FLAG_FE) || (res & 0x80)) res = 0;
#else
	if (USART_GetITStatus(USART2, USART_IT_RXNE) != RESET)
	{
		res = (uint8_t)USART_ReceiveData(USART2);
#endif

		/* Drop NUL: GetCmd() returns 0 to mean "empty", and no command is 0x00,
		   so never buffering a NUL keeps that contract unambiguous. */
		if (res != 0)
		{
			next = (uint8_t)((u2_head + 1) % U2_RXBUF);
			if (next != u2_tail)          /* drop the byte if the buffer is full */
			{
				u2_buf[u2_head] = res;
				u2_head = next;
			}
		}
	}
}

uint8_t AX_UART2_GetCmd(void)
{
	uint8_t c;

	if (u2_head == u2_tail)
		return 0;                         /* empty */

	c = u2_buf[u2_tail];
	u2_tail = (uint8_t)((u2_tail + 1) % U2_RXBUF);
	return c;
}
