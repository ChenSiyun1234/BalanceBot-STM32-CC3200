"""I replay writes in bus order, including fields the peripheral models discard."""
from collections import defaultdict
import json
from pathlib import Path

ST = json.loads(Path(__file__).with_name("stm32f103c8_pins.json").read_text())
RCC, AFIO, GPIO, ADC, DMA = 0x40021000, 0x40010000, 0x40010800, 0x40012400, 0x40020000
# Peripheral base, enable register offset, enable bit.
CLOCKS = {
    0x40000000: ("TIM2", 28, 0), 0x40000400: ("TIM3", 28, 1), 0x40000800: ("TIM4", 28, 2),
    0x40003800: ("SPI2", 28, 14), 0x40004400: ("USART2", 28, 17),
    0x40004800: ("USART3", 28, 18), 0x40005400: ("I2C1", 28, 21),
    0x40005800: ("I2C2", 28, 22), 0x40005c00: ("USB", 28, 23), 0x40006400: ("CAN1", 28, 25),
    AFIO: ("AFIO", 24, 0), ADC: ("ADC1", 24, 9), 0x40012c00: ("TIM1", 24, 11),
    0x40013000: ("SPI1", 24, 12), 0x40013800: ("USART1", 24, 14), DMA: ("DMA1", 20, 0),
    **{GPIO + i * 1024: ("GPIO" + p, 24, i + 2) for i, p in enumerate("ABCD")},
}
IRQS = {11: "DMA1_Channel1", 15: "DMA1_Channel5", 20: "CAN_RX0", 23: "EXTI9_5", 38: "USART2"}


def pin_mode(nibble, level):
    speed, kind = nibble & 3, nibble >> 2
    if not speed:
        return {"mode": ("analog", "floating", "pull-up" if level else "pull-down", "reserved")[kind]}
    return dict(mode=("pp", "od", "af-pp", "af-od")[kind], MHz=(0, 10, 2, 50)[speed],
                initial=level, level=level, edges=0)


def remap(value):
    return {name: (value >> bit) & mask for name, bit, mask in (
        ("SPI1", 0, 1), ("I2C1", 1, 1), ("USART1", 2, 1), ("USART2", 3, 1),
        ("USART3", 4, 3), ("TIM1", 6, 3), ("TIM2", 8, 3), ("TIM3", 10, 3),
        ("TIM4", 12, 1), ("CAN", 13, 3), ("SWJ", 24, 7))}


def timer(r, base):
    ccer = r[base + 32]
    pwm = []
    for i in range(4):
        field = r[base + 24 + 4 * (i // 2)] >> (8 * (i % 2))
        if field & 0x63 == 0x60 and ccer & (1 << (4 * i)):
            pwm.append(i + 1)
    return dict(enabled=bool(r[base] & 1), psc=r[base + 40], arr=r[base + 44],
                pwm=pwm, moe=bool(r[base + 68] & 32768), encoder=r[base + 8] & 7,
                inputs=[i + 1 for i in range(2) if r[base + 24] >> (8 * i) & 3])


def decode(lines, snapshot):
    pins = {pin: [] for pin in ST}
    r = defaultdict(int)
    masks, first, clocks, mapr, scans, frames = {}, {}, set(), [], [], []
    dma = {str(i): [] for i in range(1, 8)}
    transfers = []
    events = dict(half=0, full=0, erase=0, program=0, sample=0, mpu=0)
    for step, line in enumerate(lines, 1):
        key, *values = line.split()
        if key in ("mpu", "sample"):
            events[key] += 1
            continue
        if key == "mask":
            base, mask = map(int, values)
            masks[base], masks[base + 4] = mask & 255, mask >> 8
            continue
        if key == "irq":
            flags = int(values[1]) & 14
            events["half"] += flags == 4
            events["full"] += flags == 2
            continue
        if key == "flash":
            events["program" if values[0] == "2" else "erase"] += 1
            continue
        if key == "can":
            ident, size, lo, hi = map(int, values)
            data = (lo | hi << 32).to_bytes(8, "little")
            frames.append(dict(id=ident, data=data[:size & 15].hex()))
            continue
        addr, v = int(key), int(values[0])
        base, off = addr & ~1023, addr & 1023
        if base in CLOCKS:
            name, reg, bit = CLOCKS[base]
            if name not in first:
                first[name] = dict(step=step, address=hex(addr), clock=bool(r[RCC + reg] & (1 << bit)))
        if GPIO <= base <= GPIO + 3072:
            port = "P" + "ABCD"[(base - GPIO) // 1024]
            odr = base + 12
            old = r[odr]
            if off in (0, 4):
                changed = r.get(addr, 0x44444444) ^ v
                mask = masks.pop(addr, 0)
                for i in range(8):
                    if changed >> (4*i) & 15 or mask >> i & 1:
                        n = i + 2*off
                        state = pin_mode(v >> (4*i) & 15, old >> n & 1)
                        pins.setdefault(port + str(n), []).append(dict(step=step, **state))
            elif off in (12, 16, 20):
                if off == 16:
                    v = (old & ~(v >> 16)) | (v & 65535)
                elif off == 20:
                    v = old & ~v
                addr = odr
                diff = (old ^ v) & 65535
                while diff:
                    n = diff.bit_length() - 1
                    diff ^= 1 << n
                    history = pins.get(port + str(n))
                    if history:
                        last, level = history[-1], v >> n & 1
                        if "level" in last:
                            last["level"] = level
                            last["edges"] += 1
                        elif last["mode"].startswith("pull"):
                            history.append(dict(step=step, **pin_mode(8, level)))
        elif base == RCC:
            clocks.update(name for name, reg, bit in CLOCKS.values() if reg == off and v >> bit & 1)
            if off == 32 and v & 1:
                clocks.add("LSE")
        elif addr == AFIO + 4:
            mapr.append(dict(step=step, raw=hex(v), **remap(v)))
        elif addr == ADC + 8 and v & 0x400000:
            count = 1 + (r[ADC + 44] >> 20 & 15)
            seq = [r[ADC + 52 - 4*(i//6)] >> (5*(i%6)) & 31 for i in range(count)]
            if not scans or scans[-1] != seq:
                scans.append(seq)
        elif base == DMA and off >= 8 and (off - 8) % 20 == 0 and v & 1:
            transfers.append(dict(channel=str(1 + (off - 8) // 20), address=hex(r[addr + 8]),
                                  direction="TX" if v & 16 else "RX"))
        elif base == DMA and off >= 16 and (off - 16) % 20 == 0 and v:
            history = dma[str(1 + (off - 16) // 20)]
            if hex(v) not in history:
                history.append(hex(v))
        r[addr] = v

    exti = {}
    for i in range(16):
        if r[0x40010400] & (1 << i):
            port = r[AFIO + 8 + 4*(i//4)] >> (4*(i%4)) & 15
            exti[str(i)] = dict(port=chr(65 + port), rising=bool(r[0x40010408] >> i & 1),
                                falling=bool(r[0x4001040c] >> i & 1))
    nvic, fw = {}, {}
    for line in snapshot:
        key, value = line.split()
        if key.startswith("irq"):
            nvic[IRQS.get(int(key[3:]), key)] = int(value)
        else:
            fw[key] = int(value)
    uart = {}
    for name, base, hz in [("USART1", 0x40013800, 72000000), ("USART2", 0x40004400, 36000000)]:
        cr, brr = r[base + 12], r[base + 8]
        uart[name] = dict(enabled=bool(cr & 8192), tx=bool(cr & 8), rx=bool(cr & 4),
                          brr=brr, baud=round(hz / brr) if brr else 0)
    timers = {name: timer(r, base) for base, (name, _, _) in CLOCKS.items() if name.startswith("TIM")}
    enabled = dict(SPI1=bool(r[0x40013000] & 64), I2C2=bool(r[0x40005800] & 1),
                   CAN1=bool(r[RCC + 28] & (1 << 25) and not r[0x40006400] & 3))
    drivers = dict(scheduler=bool(fw["xSchedulerRunning"] and fw["xTickCount"]))
    if "ax_log_state" in fw:
        drivers["flash"] = fw["ax_log_state"] == 3
    if "zeroed" in fw:
        drivers["current"] = bool(fw["zeroed"] and events["half"] and events["full"])
    if "ax_icm_ready" in fw:
        drivers["icm42688"] = bool(fw["ax_icm_ready"] and fw["g_balance_isr_cnt"] and events["sample"])
    if "g_dmp_data_cnt" in fw:
        drivers["mpu6050"] = bool(fw.get("ax_dmp_ready") or fw["g_dmp_data_cnt"])
    if "CAN1" in first:
        drivers["can"] = enabled["CAN1"] and bool(frames)
    return dict(pins=pins, mapr=mapr, exti=exti, nvic=nvic, clocks=sorted(clocks), first=first,
                adc_div=2 + 2*(r[RCC + 4] >> 14 & 3), adc=scans, dma=dma, transfers=transfers, timers=timers,
                uart=uart, enabled=enabled, frames=frames, events=events, firmware=fw, drivers=drivers)
