"""I compare a boot against the Rev A wiring table, ST pin data and RM0008."""
import json
from pathlib import Path
import sys

from decode import ST, remap

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hardware/mainboard/scripts"))
from check_netlist import BLUEPILL, FT
from contract import NETS, PARTS as COMPONENTS

PARTS = ("flash", "can", "current", "icm42688")
# "usb" is the build with every part, booted with the battery off: no module has a supply then.
# "link" is the identification build with every part, and a Bluetooth module set to 115200 baud.
CASES = {**{f"bus{i}": () for i in range(3)}, "timing": (), "sysid": (),
         **{p: (p,) for p in PARTS}, "three": PARTS[:3], "all": PARTS, "usb": PARTS, "link": PARTS}

HEADER = {f"U1.{i}": "P" + pin for i, pin in enumerate(BLUEPILL, 1) if pin[0] in "ABC"}
NET = {HEADER[p]: net for net, points in NETS.items() for p in points if p in HEADER}
FIVE = {"E1A", "E1B", "E2A", "E2B", "US_ECHO"}
# I use the MCU ends of R11 and R12 for the two series nets.
WIRES = dict(zip([f"P{p}{i}" for p in "AB" for i in range(16)] + ["PC13", "PC14", "PC15"],
    """VBAT_ADC IA_ADC BT_TX BT_TXD STBY SCK_MCU SPI_MISO MOSI_MCU
       PWMA UART_TX IMU_CS PWMB US_ECHO - - E1A
       US_TRIG IB_ADC - E1B PROBE IMU_INT E2A E2B
       CAN_RX CAN_TX I2C_SCL I2C_SDA AIN1 AIN2 BIN1 BIN2 FLASH_CS OLED_SCL OLED_SDA""".split(),
    strict=True))
INPUT = "floating pull-down pull-up"
BASE = dict(PA0="analog", PA2="af-pp", PA3=INPUT, PA4="pp", PA8="af-pp", PA9="af-pp",
            PA11="af-pp", PA12="floating", PA15="floating", PB0="pp", PB3="floating",
            PB6="floating", PB7="floating", PB12="pp", PB13="pp", PB14="pp", PB15="pp",
            PC14="od", PC15="od")
SIGNALS = dict(PA0="ADC1_IN0", PA1="ADC1_IN1", PB1="ADC1_IN9", PA2="USART2_TX", PA3="USART2_RX",
               PA5="SPI1_SCK", PA6="SPI1_MISO", PA7="SPI1_MOSI", PA8="TIM1_CH1", PA9="USART1_TX",
               PA11="TIM1_CH4", PA15="TIM2_CH1", PB3="TIM2_CH2", PB6="TIM4_CH1", PB7="TIM4_CH2",
               PB8="CAN_RX", PB9="CAN_TX", PB10="I2C2_SCL", PB11="I2C2_SDA")
# RM0008 DMA1 request mapping, indexed by channel.
REQUEST = {"1": ("0x4001244c", "ADC1"), "2": ("0x4001300c", "SPI1_RX"),
           "3": ("0x4001300c", "SPI1_TX"), "4": ("0x40005810", "I2C2_TX"),
           "5": ("0x40005810", "I2C2_RX"), "7": ("0x40004404", "USART2_TX")}


def check(d):
    case = d["case"]
    parts = CASES[case]
    live, mpu, hw = case != "usb", "icm42688" not in parts, case in ("bus1", "bus2")
    icm, current, can = (live and p in parts for p in ("icm42688", "current", "can"))
    spi = live and ("flash" in parts or icm)
    link = case in ("sysid", "link")    # the builds that answer over Bluetooth
    bad = []
    for pin, net in WIRES.items():
        if net != "-" and NET.get(pin) != net:
            bad.append(f"{pin}: board {NET.get(pin)}, expected {net}")
    for pin, net in NET.items():
        if net in FIVE and pin[1:] not in FT | {"B2"}:
            bad.append(f"{pin}: {net} requires 5 V tolerance")
    for ref, net, far in [("R11", "SCK_MCU", "SPI_SCK"), ("R12", "MOSI_MCU", "SPI_MOSI")]:
        if (ref + ".1" not in NETS.get(net, ()) or ref + ".2" not in NETS.get(far, ())
                or COMPONENTS[ref][0] != "33R"):
            bad.append(f"{ref}: expected {net} to {far} through 33 ohms")

    want = dict(BASE)
    if mpu or icm:
        want["PB5"] = "pull-up" if mpu else "floating"
    allowed = {} if spi else dict(PC13=INPUT, PA10=INPUT)
    if current:
        want.update(PA1="analog", PB1="analog")
    if case == "timing":
        want["PB4"] = "pp"
    if spi:
        want.update(PA5="af-pp", PA6="floating", PA7="af-pp", PA10="pp", PC13="pp")
        # The bus pins float while the battery is off.
        allowed.update(PA5="floating", PA7="floating", PA10="floating", PC13="floating")
    if can:
        want.update(PB8=INPUT, PB9="af-pp")
        allowed["PB9"] = "floating"
    if hw:
        want.update(PB10="af-od", PB11="af-od")
        allowed.update(PB10="od", PB11="od")
    elif mpu:
        want.update(PB10="pp", PB11="pp")
        # I keep both writes of the SDA direction change, including the cleared nibble.
        allowed["PB11"] = "analog " + INPUT

    for pin in sorted(want.keys() | d["pins"].keys()):
        history = d["pins"].get(pin, [])
        modes = {s["mode"] for s in history}
        required = set(want.get(pin, "").split())
        if required and not modes & required:
            bad.append(f"{pin}: missing {want[pin]}")
        extra = modes - required - set(allowed.get(pin, "").split())
        if extra:
            bad.append(f"{pin}: unexpected {', '.join(sorted(extra))}")
        if pin in ("PC13", "PC14", "PC15") and any(s.get("MHz", 2) != 2 for s in history):
            bad.append(f"{pin}: expected 2 MHz")
        if pin in ("PC13", "PA10") and any(s["mode"] == "pp" and
                (s["initial"] != 1 or s["level"] != 1) for s in history):
            bad.append(f"{pin}: select must idle high")
        if history and hw and pin in ("PB10", "PB11") and history[-1]["mode"] != "af-od":
            bad.append(f"{pin}: I2C2 recovery did not restore af-od")
        if not history or pin not in SIGNALS or (pin in ("PB10", "PB11") and not hw):
            continue
        signal = SIGNALS[pin]
        if signal not in ST.get(pin, {}):
            bad.append(f"{pin}: ST lacks {signal}")
            continue
        choices = ST[pin][signal]
        if signal.startswith("ADC1_IN") or signal.startswith("I2C2_"):
            continue
        if not choices:
            bad.append(f"{pin}: missing ST mapping for {signal}")
        else:
            device = signal.split("_")[0]
            expected = {"TIM2": 1, "CAN": 2}.get(device, 0)
            label = {"TIM2": "TIM2_PARTIAL_1", "CAN": "CAN1_2"}.get(device, "DEFAULT")
            # I check all MAPR changes while the signal is assigned.
            start = history[0]["step"]
            before = [m for m in d["mapr"] if m["step"] <= start]
            active = [before[-1] if before else remap(0)] + [m for m in d["mapr"] if m["step"] > start]
            if label not in choices or any(m[device] != expected for m in active):
                bad.append(f"{pin}: {signal} requires {device}_REMAP={expected} ({label})")
    if not hw and mpu and not any(s["mode"] in INPUT.split() for s in d["pins"].get("PB11", [])):
        bad.append("PB11: missing SDA input")
    swj = [m["SWJ"] for m in d["mapr"] if m["SWJ"] != 7]
    if not swj or swj[-1] != 2:
        bad.append("SWJ: expected JTAG off, SWD on")

    used = {"GPIOA", "GPIOB", "GPIOC", "AFIO", "TIM1", "TIM2", "TIM4", "ADC1", "USART1", "USART2"}
    used.update(name for name, on in d["enabled"].items() if on)
    if "current" in parts or case == "bus2" or link:
        used.add("DMA1")
    for name in sorted(used - d["first"].keys()):
        bad.append(f"{name}: missing first write")
    for name, access in d["first"].items():
        if not access["clock"] or name not in d["clocks"]:
            bad.append(f"{name}: clock off at first write {access['address']}")
    for name in sorted(set(d["clocks"]) & {"TIM3", "USB", "SPI2", "I2C1", "USART3", "LSE"}):
        bad.append(f"{name}: forbidden clock")
    if d["adc_div"] != 6:
        bad.append("ADC1: expected PCLK2/6")
    expected = [0, 1, 9] if current else [0]
    if expected not in d["adc"] or any(seq not in ([0], expected) for seq in d["adc"]):
        bad.append(f"ADC1: sequences {d['adc']}, expected {expected}")
    interrupts = dict(USART2=2)
    if mpu or icm:
        interrupts["EXTI9_5"] = 6
        if d["exti"] != {"5": dict(port="B", rising=False, falling=True)}:
            bad.append("EXTI5: expected PB5 falling only")
    elif d["exti"]:
        bad.append(f"EXTI: expected no line, found {sorted(d['exti'])}")
    if "current" in parts:   # the battery is read through this channel as well
        interrupts["DMA1_Channel1"] = 7
    if case == "bus2":
        interrupts["DMA1_Channel5"] = 6
    if can:
        interrupts["CAN_RX0"] = 7
    for irq, priority in interrupts.items():
        if d["nvic"].get(irq) != priority:
            bad.append(f"{irq}: expected enabled at priority {priority}")
    for irq in sorted(d["nvic"].keys() - interrupts.keys()):
        bad.append(f"{irq}: unexpected interrupt")
    for ch, addresses in d["dma"].items():
        for address in addresses:
            if ch not in REQUEST or address != REQUEST[ch][0]:
                bad.append(f"DMA1_Channel{ch}: unexpected peripheral {address}")
    for transfer in d["transfers"]:
        ch = transfer["channel"]
        if ch not in REQUEST:
            bad.append(f"DMA1_Channel{ch}: unexpected transfer")
        else:
            address, source = REQUEST[ch]
            if transfer["address"] != address or transfer["direction"] != ("TX" if source.endswith("TX") else "RX"):
                bad.append(f"DMA1_Channel{ch}: expected {source} transfer")
    # Channel 5 is programmed once the MPU-6050 has answered, which the emulated board never does.
    if "current" in parts and REQUEST["1"][0] not in d["dma"]["1"]:
        bad.append(f"DMA1_Channel1: missing ADC1 DR {REQUEST['1'][0]}")
    if link != any(t["channel"] == "7" for t in d["transfers"]):
        bad.append(f"DMA1_Channel7: expected USART2_TX transfers={link}")
    pwm = d["timers"]["TIM1"]
    if not (pwm["enabled"] and pwm["moe"] and pwm["pwm"] == [1, 4] and
            pwm["psc"] == 0 and pwm["arr"] == 3599):
        bad.append("TIM1: expected 20 kHz PWM on CH1 and CH4")
    for name in ("TIM2", "TIM4"):
        t = d["timers"][name]
        if not t["enabled"] or t["encoder"] != 3 or t["inputs"] != [1, 2]:
            bad.append(f"{name}: expected encoder mode 3 on CH1 and CH2")
    # The cart starts at 9600 and follows a module that runs at 115200.
    for name, baud, rx in [("USART1", 230400, False), ("USART2", 115200 if case == "link" else 9600, True)]:
        u = d["uart"][name]
        if not u["enabled"] or not u["tx"] or u["rx"] != rx or abs(u["baud"] - baud) > baud / 100:
            bad.append(f"{name}: expected TX, RX={rx}, {baud} baud")
    for device, needed in dict(SPI1=spi, I2C2=hw, CAN1=can).items():
        if d["enabled"][device] != needed:
            bad.append(f"{device}: expected enabled={needed}")
    for driver in ("scheduler", *(parts if live else ())):
        if not d["drivers"].get(driver):
            bad.append(f"{driver}: missing success evidence")
    return bad


if __name__ == "__main__":
    errors = check(json.loads(Path(sys.argv[1]).read_text()))
    for error in errors:
        print(error)
    sys.exit(bool(errors))
