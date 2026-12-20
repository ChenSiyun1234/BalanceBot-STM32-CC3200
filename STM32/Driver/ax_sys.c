/* ax_sys.c - STM32 self-balancing cart firmware (adapted from XTARK OpenCTR). */


#include "ax_sys.h"
#include "ax_board.h"


void AX_JTAG_Set(uint8_t mode)
{
	uint32_t temp;
	
	temp=mode;
	temp<<=25;
	RCC->APB2ENR|=1<<0;
#if AX_BOARD == AX_BOARD_REVA
	/* SWJ_CFG is write-only and reads back undefined, so set it in one write.
	   Rev A drives PB4 as an output, which needs NJTRST really released. */
	AFIO->MAPR = (AFIO->MAPR & ~AFIO_MAPR_SWJ_CFG) | temp;
#else
	AFIO->MAPR&=0XF8FFFFFF;
	AFIO->MAPR|=temp;
#endif
} 


