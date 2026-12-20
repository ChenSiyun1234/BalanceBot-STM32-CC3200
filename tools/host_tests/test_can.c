/* cc -O1 -ISTM32/Robot tools/host_tests/test_can.c -lm -o t */
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#define AX_BOARD 1
#define AX_USE_CAN 1
#include "../../STM32/Driver/ax_can/ax_can_msg.c"

/* Three mailboxes. A transmission may finish later, fail, or never start. */
static struct {
    uint16_t id;
    uint8_t data[8];
} box[3];
static unsigned busy, failed, bus_off;

uint8_t AX_CAN_PollTx(uint8_t cancel, uint16_t *dropped)
{
    uint8_t available = 7 & ~busy;
    for (unsigned i = 0; i < 3; ++i)
        if (failed & (1u << i)) ++*dropped;
    failed = 0;
    if (cancel) {
        failed = busy;
        busy = 0;
    }
    return bus_off ? 0 : available;
}

void AX_CAN_StartTx(unsigned i, uint16_t id, const uint8_t *p)
{
    assert(i < 3 && !(busy & (1u << i)));
    busy |= 1u << i;
    box[i].id = id;
    memcpy(box[i].data, p, 8);
}

void AX_CAN_ReadErrors(AX_CAN_Heartbeat *m)
{
    m->tec = 128;
    m->rec = 17;
    m->lec = 3;
    m->bus_off = bus_off;
}

/* In the DBC check, send the packed bytes out and replace them with the reference bytes. */
static void exchange(unsigned id, uint8_t *p)
{
#ifdef CAN_DBC
    printf("%u ", id);
    for (int i = 0; i < 8; ++i) printf("%02x", p[i]);
    putchar('\n');
    for (int i = 0; i < 8; ++i) {
        unsigned b;
        assert(scanf("%2x", &b) == 1);
        p[i] = (uint8_t)b;
    }
#else
    (void)id;
    (void)p;
#endif
}

static void frames(void)
{
    uint8_t p[8];
    const AX_CAN_Motion motion[] = {
        {-32768, 32767, -32768, 32767}, {32767, -32768, 32767, -32768}, {-1234, 567, -12, 34}
    };
    const AX_CAN_Motors motors[] = {
        {-3600, 3600, 1, 0, 0}, {3600, -3600, 0, 1, 0}, {123, -456, 0, 0, 1}
    };
    const AX_CAN_Power power[] = {
        {0, -32768, 32767}, {65535, 32767, -32768}, {7812, -567, 901}
    };
    const AX_CAN_Heartbeat heart[] = {
        {0, 0, 0, 0, 0, 0}, {0xffffff, 255, 255, 7, 1, 65535}, {0x123456, 128, 17, 3, 0, 9876}
    };
    const AX_CAN_Drive drive[] = {
        {-700, 60, 0}, {700, -60, 255}, {250, -37, 123}
    };
    for (int i = 0; i < 3; ++i) {
        AX_CAN_Motion a;
        AX_CAN_PackMotion(p, &motion[i]);
        exchange(AX_CAN_MOTION, p);
        AX_CAN_UnpackMotion(p, &a);
        assert(a.tilt == motion[i].tilt && a.gyro == motion[i].gyro);
        assert(a.enc_a == motion[i].enc_a && a.enc_b == motion[i].enc_b);

        AX_CAN_Motors b;
        AX_CAN_PackMotors(p, &motors[i]);
        exchange(AX_CAN_MOTORS, p);
        AX_CAN_UnpackMotors(p, &b);
        assert(b.left == motors[i].left && b.right == motors[i].right);
        assert(b.armed == motors[i].armed && b.fell == motors[i].fell && b.test == motors[i].test);

        AX_CAN_Power c;
        AX_CAN_PackPower(p, &power[i]);
        exchange(AX_CAN_POWER, p);
        AX_CAN_UnpackPower(p, &c);
        assert(c.mv == power[i].mv && c.ma_a == power[i].ma_a && c.ma_b == power[i].ma_b);

        AX_CAN_Heartbeat d;
        AX_CAN_PackHeartbeat(p, &heart[i]);
        exchange(AX_CAN_HEARTBEAT, p);
        AX_CAN_UnpackHeartbeat(p, &d);
        assert(d.seconds == heart[i].seconds && d.dropped == heart[i].dropped);
        assert(d.tec == heart[i].tec && d.rec == heart[i].rec);
        assert(d.lec == heart[i].lec && d.bus_off == heart[i].bus_off);

        AX_CAN_Drive e;
        AX_CAN_PackDrive(p, &drive[i]);
        exchange(AX_CAN_DRIVE, p);
        AX_CAN_UnpackDrive(p, &e);
        assert(e.forward == drive[i].forward && e.turn == drive[i].turn && e.counter == drive[i].counter);
    }
}

#ifndef CAN_DBC
static void timing(void)
{
    AX_CAN_Timing t;
    for (unsigned rate = 125000; rate <= 1000000; rate *= 2) {
        assert(AX_CAN_BitTiming(rate, &t));
        assert(t.prescaler >= 1 && t.prescaler <= 1024);
        assert(t.bs1 >= 1 && t.bs1 <= 16 && t.bs2 >= 1 && t.bs2 <= 8);
        unsigned tq = 1 + t.bs1 + t.bs2;
        assert(rate * tq * t.prescaler == 36000000);
        unsigned point = 1000 * (1 + t.bs1) / tq;
        assert(point >= 770 && point <= 830);
    }
    assert(!AX_CAN_BitTiming(0, &t) && !AX_CAN_BitTiming(1000, &t));
    assert(!AX_CAN_BitTiming(333333, &t) && !AX_CAN_BitTiming(2000000, &t));
}

static int16_t vx, vw;

static void tick(unsigned n)
{
    while (n--) AX_CAN_Tick1ms(&vx, &vw);
}

static void receive(int16_t forward, int16_t turn, uint8_t counter)
{
    uint8_t p[8];
    AX_CAN_Drive d = {forward, turn, counter};
    AX_CAN_PackDrive(p, &d);
    AX_CAN_Receive(p, 8);
}

static void commands(void)
{
    ms = UINT32_MAX - 100;
    receive(700, -60, 255);
    tick(15);
    AX_CAN_Control(1, &vx, &vw);
    assert(vx == 700 && vw == -60);
    tick(184);
    receive(0, 0, 255);
    receive(0, 0, 254);
    receive(0, 0, 127);
    receive(701, 0, 0);
    receive(0, -61, 0);
    uint8_t bad[8] = {0};
    AX_CAN_Receive(bad, 7);
    bad[7] = 1;
    AX_CAN_Receive(bad, 8);
    AX_CAN_Control(1, &vx, &vw);
    assert(vx == 700 && vw == -60);
    tick(1);
    assert(!vx && !vw);

    receive(700, 60, 255);
    AX_CAN_Control(1, &vx, &vw);
    assert(!vx && !vw);
    receive(-700, 60, 0);
    AX_CAN_Control(1, &vx, &vw);
    assert(vx == -700 && vw == 60);
    tick(100);
    receive(250, -60, 3);
    AX_CAN_Control(1, &vx, &vw);
    AX_CAN_Release(AX_CAN_FORWARD);
    vx = 250;  /* same numerical target from Bluetooth */
    tick(199);
    assert(vx == 250 && vw == -60);
    tick(1);
    assert(vx == 250 && !vw);
    receive(-100, 25, 4);
    AX_CAN_Control(1, &vx, &vw);
    AX_CAN_Release(AX_CAN_TURN);
    vw = -60;
    tick(200);
    assert(!vx && vw == -60);

    receive(1, 1, 5);
    tick(200);
    AX_CAN_Control(1, &vx, &vw);
    assert(!vx && vw == -60);
    receive(1, 1, 6);
    AX_CAN_Control(0, &vx, &vw);
    AX_CAN_Control(1, &vx, &vw);
    assert(!vx && vw == -60);
    receive(1, 1, 7);
    AX_CAN_Flush();
    AX_CAN_Control(1, &vx, &vw);
    assert(!vx && vw == -60);
    for (int i = 0; i < 9; ++i) receive(i, -i, 8 + i);
    AX_CAN_Control(1, &vx, &vw);
    assert(vx == 7 && vw == -7);
}

static void transmit(void)
{
    AX_CAN_Heartbeat h;
    AX_CAN_GetStatus(&h);
    assert(h.dropped == 1);
    AX_CAN_Record((AX_CAN_Motion){-1234, 7, 8, 9}, (AX_CAN_Motors){3600, -3600, 1, 0, 1});
    AX_CAN_SendState();
    AX_CAN_SendPower(7600, 0, 0);
    assert(busy == 7 && box[0].id == AX_CAN_MOTION && box[1].id == AX_CAN_MOTORS);
    assert(box[2].id == AX_CAN_POWER && get16(box[2].data) == 7600);
    assert((int16_t)get16(box[0].data) == -1234 && box[1].data[4] == 5);
    AX_CAN_SendHeartbeat();  /* full */
    failed = 5;              /* two unacknowledged, one successful */
    busy = 0;
    tick(1000);
    AX_CAN_SendHeartbeat();
    assert(box[0].id == AX_CAN_HEARTBEAT);
    AX_CAN_UnpackHeartbeat(box[0].data, &h);
    assert(h.dropped == 4 && h.tec == 128 && h.rec == 17 && h.lec == 3 && h.seconds == 1);
    AX_CAN_SendState();      /* abort the stuck heartbeat */
    AX_CAN_GetStatus(&h);
    assert(h.dropped == 5);
    busy = 0;
    bus_off = 1;
    AX_CAN_SendState();
    AX_CAN_GetStatus(&h);
    assert(!busy && h.bus_off && h.dropped == 7);
    bus_off = 0;
    AX_CAN_SendState();
    assert(busy == 3);
}
#endif

int main(void)
{
    frames();
#ifndef CAN_DBC
    timing();
    commands();
    transmit();
    puts("CAN OK: 5 codecs, 4 bit rates, counter/timeout/BT, RX queue, TX faults and recovery");
#endif
    return 0;
}
