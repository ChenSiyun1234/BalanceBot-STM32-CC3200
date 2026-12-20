#include "ax_board.h"
#if AX_USE_CAN
#include "stm32f10x.h"
#include "ax_can.h"
#include "ax_vin.h"
#include <string.h>

static uint8_t ready;
static volatile uint16_t overruns;

static void stop(void)
{
	GPIO_InitTypeDef pins = {AX_CAN_RX | AX_CAN_TX, GPIO_Speed_2MHz, GPIO_Mode_IN_FLOATING};
	NVIC_DisableIRQ(USB_LP_CAN1_RX0_IRQn);
	GPIO_Init(AX_CAN_PORT, &pins);
	CAN_DeInit(CAN1);
	RCC_APB1PeriphClockCmd(RCC_APB1Periph_CAN1, DISABLE);
	NVIC_ClearPendingIRQ(USB_LP_CAN1_RX0_IRQn);
	AX_CAN_Flush();
	ready = 0;
}

uint8_t AX_CAN_Init(uint8_t loopback)
{
	AX_CAN_Timing t;
	CAN_InitTypeDef can = {0};
	CAN_FilterInitTypeDef filter = {0};
	GPIO_InitTypeDef pin = {AX_CAN_RX, GPIO_Speed_10MHz, GPIO_Mode_IN_FLOATING};
	NVIC_InitTypeDef irq = {USB_LP_CAN1_RX0_IRQn, 7, 0, ENABLE};

	if (!AX_VIN_BatteryPresent())
	{
		if (ready) stop();
		return 1;
	}
	if (ready) return 0;
	if (!AX_CAN_BitTiming(500000, &t)) return 1;

	RCC_APB2PeriphClockCmd(RCC_APB2Periph_AFIO | RCC_APB2Periph_GPIOB, ENABLE);
	/* SWJ_CFG reads back undefined. Keep PB3 and PB4 free for the encoder and probe. */
	AFIO->MAPR = (AFIO->MAPR & ~(AFIO_MAPR_SWJ_CFG | AFIO_MAPR_CAN_REMAP))
		| AFIO_MAPR_SWJ_CFG_JTAGDISABLE | AFIO_MAPR_CAN_REMAP_REMAP2;
	RCC_APB1PeriphClockCmd(RCC_APB1Periph_CAN1, ENABLE);
	CAN_DeInit(CAN1);
	GPIO_Init(AX_CAN_PORT, &pin);
	pin.GPIO_Pin = AX_CAN_TX;
	pin.GPIO_Mode = GPIO_Mode_AF_PP;
	GPIO_Init(AX_CAN_PORT, &pin);

	can.CAN_Mode = loopback ? CAN_Mode_Silent_LoopBack : CAN_Mode_Normal;
	can.CAN_Prescaler = t.prescaler;
	can.CAN_SJW = CAN_SJW_1tq;
	can.CAN_BS1 = t.bs1 - 1;
	can.CAN_BS2 = t.bs2 - 1;
	can.CAN_ABOM = ENABLE;
	can.CAN_NART = ENABLE;   /* no endless retries on a bus with no other node */
	if (CAN_Init(CAN1, &can) != CAN_InitStatus_Success)
	{
		stop();
		return 1;
	}

	filter.CAN_FilterMode = CAN_FilterMode_IdMask;
	filter.CAN_FilterScale = CAN_FilterScale_32bit;
	filter.CAN_FilterIdHigh = AX_CAN_DRIVE << 5;
	filter.CAN_FilterMaskIdHigh = 0x7ffu << 5;
	filter.CAN_FilterMaskIdLow = CAN_RI0R_IDE | CAN_RI0R_RTR;
	filter.CAN_FilterFIFOAssignment = CAN_Filter_FIFO0;
	filter.CAN_FilterActivation = ENABLE;
	CAN_FilterInit(&filter);
	CAN_ITConfig(CAN1, CAN_IT_FMP0, ENABLE);
	NVIC_Init(&irq);
	ready = 1;
	return 0;
}

void USB_LP_CAN1_RX0_IRQHandler(void)
{
	CanRxMsg msg;
	uint32_t fifo = CAN1->RF0R;
	if (fifo & CAN_RF0R_FOVR0)
	{
		++overruns;
		CAN1->RF0R = CAN_RF0R_FOVR0;   /* write one to clear, or every later frame counts again */
	}
	/* Release one entry. A nonempty FIFO will request the interrupt again. */
	if (fifo & CAN_RF0R_FMP0)
	{
		CAN_Receive(CAN1, CAN_FIFO0, &msg);
		if (!msg.IDE && !msg.RTR && msg.StdId == AX_CAN_DRIVE)
			AX_CAN_Receive(msg.Data, msg.DLC);
	}
}

uint8_t AX_CAN_PollTx(uint8_t cancel, uint16_t *dropped)
{
	if (!ready) return 0;
	uint32_t status = CAN1->TSR;
	uint32_t clear = 0;
	uint8_t free = (status >> 26) & 7u;

	for (unsigned i = 0; i < 3; ++i)
	{
		uint32_t done = CAN_TSR_RQCP0 << (8 * i);
		if (status & done)
		{
			if (!(status & (CAN_TSR_TXOK0 << (8 * i)))) ++*dropped;
			clear |= done;
		}
		else if (cancel && !(free & (1u << i)))
			clear |= CAN_TSR_ABRQ0 << (8 * i);
	}
	/* RQCP is write-one-to-clear. Leave any later completions for the next poll. */
	CAN1->TSR = clear;
	return (CAN1->ESR & CAN_ESR_BOFF) ? 0 : free;
}

void AX_CAN_StartTx(unsigned i, uint16_t id, const uint8_t *p)
{
	/* Reuse only a mailbox seen empty in PollTx. A new request clears its old result. */
	CAN_TxMailBox_TypeDef *box = &CAN1->sTxMailBox[i];
	uint32_t lo, hi;
	memcpy(&lo, p, 4);
	memcpy(&hi, p + 4, 4);
	box->TDTR = 8;
	box->TDLR = lo;
	box->TDHR = hi;
	box->TIR = ((uint32_t)id << 21) | CAN_TI0R_TXRQ;
}

void AX_CAN_ReadErrors(AX_CAN_Heartbeat *m)
{
	uint32_t esr = ready ? CAN1->ESR : 0;
	m->tec = (uint8_t)(esr >> 16);
	m->rec = (uint8_t)(esr >> 24);
	m->lec = (esr & CAN_ESR_LEC) >> 4;
	m->bus_off = !!(esr & CAN_ESR_BOFF);
	m->dropped += overruns;
}
#endif
