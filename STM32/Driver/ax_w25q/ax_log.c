#include "ax_board.h"
#if AX_USE_FLASH
#include "ax_log.h"
#include "ax_w25q.h"
#include <stdatomic.h>
#include <string.h>

#define SECTOR AX_W25Q_SECTOR
#define MAGIC 0x31474f4cu

/* Four independent programs per page. The first piece of a sector also
   carries its generation, so an empty boot never consumes a sector. */
typedef struct
{
	union {
		uint8_t bytes[60];
		struct { uint32_t magic, generation, session; } header;
	} data;
	uint8_t count, size;
	uint16_t zeros;
} Piece;

_Static_assert(sizeof(Piece) == 64, "four pieces per page");
#define HEADER sizeof(((Piece *)0)->data.header)

static struct
{
	uint8_t queue[1020];
	uint16_t limit;
	_Atomic uint16_t head, tail;
	uint32_t committed;
	volatile uint32_t dropped;
	uint32_t mask, generation, session, scan, started, since;
	unsigned offset, checked, wipe_left;
	uint8_t size, found, spare, wiping, batching;
	enum { WAKE, SCAN, READY, ERASING, CHECK, PROGRAMMING } phase;
	int error;
	Piece piece;
} logbook;

static _Atomic uint8_t online;

static uint16_t advance(uint16_t pos)
{
	pos += logbook.size;
	return pos == logbook.limit ? 0 : pos;
}

int AX_LOG_Append(const void *record)
{
	if (!online) return 0;
	uint16_t pos = logbook.head, next = advance(pos);
	if (next == logbook.tail)
	{
		++logbook.dropped;
		return 0;
	}
	memcpy(logbook.queue + pos, record, logbook.size);
	logbook.head = next;
	return 1;
}

uint32_t AX_LOG_Committed(void) { return logbook.committed; }
uint32_t AX_LOG_Dropped(void) { return logbook.dropped; }

/* A torn NOR program leaves extra ones. That lowers the expected zero
   count but can only raise its stored value. Erase works in reverse. */
static unsigned zeros(const Piece *p)
{
	unsigned n = 0;
	const uint8_t *bytes = (const uint8_t *)p;
	for (unsigned i = 0; i < sizeof(*p) - 2; ++i)
		for (unsigned b = 0; b < 8; ++b)
			n += 1 ^ ((bytes[i] >> b) & 1);
	return n;
}

static uint32_t base(uint32_t generation)
{
	return generation * SECTOR & logbook.mask;
}

static int header_at(const Piece *p, uint32_t addr)
{
	return p->data.header.magic == MAGIC && base(p->data.header.generation) == addr
		&& p->zeros == zeros(p);
}

static int fail(int error)
{
	online = 0;
	return logbook.error = error;
}

int AX_LOG_Mount(unsigned size, uint32_t now)
{
	online = 0;
	memset(&logbook, 0, sizeof logbook);
	if (!size || size > 60 - HEADER) return fail(AX_LOG_FORMAT);
	logbook.size = size;
	logbook.limit = sizeof logbook.queue / size * size;
	logbook.started = now;
	logbook.offset = SECTOR;
	logbook.generation = UINT32_MAX;
	if (AX_W25Q_Release()) return fail(AX_LOG_IO);
	return AX_LOG_PENDING;
}

static void start_wipe(void)
{
	logbook.wiping = 1;
	logbook.wipe_left = (logbook.mask + 1) / SECTOR;
	logbook.spare = 0;
}

static int scan_header(void)
{
	Piece *p = &logbook.piece;
	uint32_t addr = logbook.scan;
	if (AX_W25Q_Read(addr, p, sizeof *p)) return fail(AX_LOG_IO);
	if (header_at(p, addr))
	{
		if (p->size != logbook.size) return fail(AX_LOG_FORMAT);
		uint32_t gen = p->data.header.generation;
		if (!logbook.found || (int32_t)(gen - logbook.generation) > 0)
		{
			logbook.found = 1;
			logbook.generation = gen;
			logbook.session = p->data.header.session;
			logbook.wiping = !p->count;
		}
	}
	logbook.scan += SECTOR;
	if (logbook.scan <= logbook.mask) return AX_LOG_PENDING;
	++logbook.session;
	logbook.phase = READY;
	if (logbook.wiping)
	{
		start_wipe();
		return AX_LOG_PENDING;
	}
	online = 1;
	return AX_LOG_IDLE;
}

static uint32_t spare_addr(void)
{
	return base(logbook.generation + 1);
}

static int write_piece(uint32_t now)
{
	Piece *p = &logbook.piece;
	unsigned first = logbook.offset == SECTOR;
	unsigned i = first ? HEADER : 0;
	uint16_t pos = logbook.tail;
	unsigned count = 0;
	memset(p, 0xff, sizeof *p);
	if (first)
	{
		p->data.header.magic = MAGIC;
		p->data.header.generation = logbook.generation + 1;
		p->data.header.session = logbook.session;
	}
	while (i + logbook.size <= 60 && pos != logbook.head)
	{
		memcpy(p->data.bytes + i, logbook.queue + pos, logbook.size);
		i += logbook.size;
		++count;
		pos = advance(pos);
	}
	/* At 200 Hz leave time for three samples, but flush a short tail too. */
	if (!logbook.wiping && i + logbook.size <= 60)
	{
		if (!logbook.batching) logbook.since = now;
		logbook.batching = 1;
		if (now - logbook.since < 12) return AX_LOG_PENDING;
	}
	logbook.batching = 0;
	p->count = count;
	p->size = logbook.size;
	p->zeros = zeros(p);
	uint32_t addr = first ? spare_addr() : base(logbook.generation) + logbook.offset;
	if (AX_W25Q_Program(addr, p, sizeof *p)) return fail(AX_LOG_IO);
	logbook.started = now;
	logbook.phase = PROGRAMMING;
	return AX_LOG_PENDING;
}

unsigned AX_LOG_ServiceCost(void)
{
	/* Keep write enable, its status check and the write together. Each releases SPI. */
	if (logbook.phase == READY) return 3;
	if (logbook.phase == WAKE || logbook.phase == PROGRAMMING) return 2;
	return 1;
}

int AX_LOG_Service(uint32_t now)
{
	Piece readback;
	Piece *p = &logbook.piece;
	uint32_t elapsed = now - logbook.started;
	if (logbook.error) return logbook.error;
	if (logbook.phase == SCAN) return scan_header();
	if (logbook.phase == READY)
	{
		if (!logbook.wiping && logbook.tail == logbook.head) return AX_LOG_IDLE;
		/* Drain the backlog after the first erase before preparing the next sector. */
		if (!logbook.wipe_left && (logbook.spare || logbook.offset < SECTOR / 2))
			return write_piece(now);
		if (AX_W25Q_Erase(spare_addr())) return fail(AX_LOG_IO);
		logbook.started = now;
		logbook.phase = ERASING;
		return AX_LOG_PENDING;
	}
	if (logbook.phase == CHECK)
	{
		if (AX_W25Q_Read(spare_addr() + logbook.checked, &readback, sizeof readback))
			return fail(AX_LOG_IO);
		for (unsigned i = 0; i < sizeof readback; ++i)
			if (((uint8_t *)&readback)[i] != 0xff) return fail(AX_LOG_IO);
		logbook.checked += sizeof readback;
		if (logbook.checked == SECTOR)
		{
			logbook.phase = READY;
			logbook.spare = 1;
			if (logbook.wipe_left)
			{
				++logbook.generation;
				if (!--logbook.wipe_left)
				{
					logbook.wiping = logbook.found = logbook.spare = 0;
					logbook.generation = UINT32_MAX;
					logbook.offset = SECTOR;
					online = 1;
				}
			}
		}
		return AX_LOG_PENDING;
	}

	if (logbook.phase == WAKE && elapsed < 5) return AX_LOG_PENDING;
	int busy = AX_W25Q_Busy();
	if (busy < 0) return fail(AX_LOG_IO);
	if (busy)
	{
		/* Twice the datasheet maximum: the chip on the module may not be the one I read about. */
		unsigned max = 2u * (logbook.phase == PROGRAMMING ? AX_W25Q_PP_MS : AX_W25Q_SE_MS);
		return elapsed > max ? fail(AX_LOG_TIMEOUT) : AX_LOG_PENDING;
	}
	if (logbook.phase == WAKE)
	{
		int32_t bytes = AX_W25Q_Probe();
		if (bytes <= 0) return fail(bytes ? AX_LOG_IO : AX_LOG_ID);
		logbook.mask = bytes - 1;
		logbook.phase = SCAN;
	}
	else if (logbook.phase == ERASING)
	{
		logbook.checked = 0;
		logbook.phase = CHECK;
	}
	else
	{
		if (logbook.offset == SECTOR)
		{
			++logbook.generation;
			logbook.offset = 0;
			logbook.found = 1;
			logbook.spare = 0;
		}
		uint32_t addr = base(logbook.generation) + logbook.offset;
		if (AX_W25Q_Read(addr, &readback, sizeof readback) || memcmp(&readback, p, sizeof *p))
			return fail(AX_LOG_IO);
		for (unsigned i = 0; i < p->count; ++i) logbook.tail = advance(logbook.tail);
		logbook.committed += p->count;
		if (logbook.wiping) start_wipe();
		else logbook.offset += sizeof *p;
		logbook.phase = READY;
	}
	return AX_LOG_PENDING;
}

int AX_LOG_EraseAll(void)
{
	if (!online || logbook.phase != READY || logbook.head != logbook.tail) return AX_LOG_IO;
	online = 0;
	/* A zero-count head hides all older sectors until it is erased last. */
	logbook.wiping = 1;
	logbook.offset = SECTOR;
	return AX_LOG_PENDING;
}

static uint32_t cursor, reading_session;
static unsigned offset, index_in_piece;

void AX_LOG_Rewind(void)
{
	/* The sector just past the newest head may be anywhere in an erase. */
	cursor = logbook.generation + 2 - (logbook.mask + 1) / SECTOR;
	offset = index_in_piece = 0;
}

int AX_LOG_Next(uint32_t *session, void *record)
{
	Piece *p = &logbook.piece;
	if (!online || logbook.phase != READY) return AX_LOG_IO;
	if (!logbook.found || cursor == logbook.generation + 1) return AX_LOG_IDLE;
	unsigned start = offset ? 0 : HEADER;
	if (!index_in_piece)
	{
		uint32_t addr = base(cursor) + offset;
		if (AX_W25Q_Read(addr, p, sizeof *p)) return AX_LOG_IO;
		if (!p->count || p->size != logbook.size || start + p->count * p->size > 60
			|| (offset ? p->zeros != zeros(p) :
				(!header_at(p, addr) || p->data.header.generation != cursor)))
		{
			++cursor;
			offset = 0;
			return AX_LOG_PENDING;
		}
		if (!offset) reading_session = p->data.header.session;
	}
	*session = reading_session;
	memcpy(record, p->data.bytes + start + index_in_piece * p->size, p->size);
	if (++index_in_piece == p->count)
	{
		index_in_piece = 0;
		offset += sizeof *p;
		if (offset == SECTOR)
		{
			++cursor;
			offset = 0;
		}
	}
	return AX_LOG_RECORD;
}
#endif
