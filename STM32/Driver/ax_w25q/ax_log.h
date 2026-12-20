#ifndef AX_LOG_H
#define AX_LOG_H

#include <stdint.h>

enum {
	AX_LOG_IO = -1, AX_LOG_ID = -2, AX_LOG_TIMEOUT = -3, AX_LOG_FORMAT = -4,
	AX_LOG_IDLE = 0, AX_LOG_PENDING = 1, AX_LOG_RECORD = 2
};

/* One task owns everything except Append. Start after the module supply settles.
   Service takes milliseconds, including wrap. Keep calling until idle or error.
   Mount starts a new session on the first write. Use the same size (1..48) until erased. */
int AX_LOG_Mount(unsigned size, uint32_t now);
unsigned AX_LOG_ServiceCost(void);   /* maximum chip selects for the next call */
int AX_LOG_Service(uint32_t now);

/* Single interrupt producer. 1 means queued, 0 means full or offline.
   Committed counts records read back and verified since mount. */
int AX_LOG_Append(const void *record);
uint32_t AX_LOG_Committed(void);
uint32_t AX_LOG_Dropped(void);

/* Stop feeding and drain to idle first. Don't service while iterating.
   Next returns RECORD, PENDING (skip), IDLE (end), or a negative error.
   EraseAll starts a resumable wipe. Keep servicing through completion. */
void AX_LOG_Rewind(void);
int AX_LOG_Next(uint32_t *session, void *record);
int AX_LOG_EraseAll(void);

#endif
