"""I decode a compact F1 write sequence and break one expectation per test."""
import pytest

from decode import ADC, AFIO, DMA, GPIO, RCC, decode
from pins import NET, ST, check


@pytest.fixture
def good():
    a, b, c = GPIO, GPIO + 1024, GPIO + 2048
    tim = 0x40012c00
    writes = [
        (RCC + 24, 0x5a1d), (RCC + 28, 0x2020005), (RCC + 20, 1), (RCC + 4, 0x8000),
        (AFIO + 4, 4 << 24), (AFIO + 4, 2 << 24), (AFIO + 4, 0x7000100),
        (AFIO + 4, 0x2004100), (AFIO + 12, 16), (AFIO + 1024, 32), (AFIO + 1036, 32),
        (a + 16, 1024), (c + 16, 8192), ("mask", a, 0x9fff), (a, 0xb4b34b00),
        (a + 4, 0x4444b2bb), (a + 16, 16), ("mask", b, 0xf3eb), (b, 0x44444403),
        (b + 4, 0x33334494), (c + 4, 0x66244444),
        (ADC + 44, 2 << 20), (ADC + 52, 0x2420), (ADC + 8, 0x5e0103),
        (DMA + 16, ADC + 76), (DMA + 8, 0x5a7), ("irq", 11, 5), ("irq", 11, 3),
        (tim, 1), (tim + 24, 0x68), (tim + 28, 0x6800), (tim + 32, 0x1001),
        (tim + 44, 3599), (tim + 68, 0x8000),
        (0x40013808, 312), (0x4001380c, 0x2008), (0x40004408, 3750), (0x4000440c, 0x202c),
        (0x40013000, 64), (0x40006400, 0), ("can", 514, 8, 7402, 0), ("sample",),
    ]
    for base in (0x40000000, 0x40000800):
        writes.extend([(base, 1), (base + 8, 3), (base + 24, 0x161)])
    snapshot = ["irq11 7", "irq20 7", "irq23 6", "irq38 2", "zeroed 1", "ax_log_state 3",
                "ax_icm_ready 1", "g_balance_isr_cnt 2", "xSchedulerRunning 1", "xTickCount 8"]
    d = decode((" ".join(map(str, row)) for row in writes), snapshot)
    d["case"] = "all"
    assert check(d) == []
    return d


def test_decode(good):
    assert good["pins"]["PA4"][0]["level"] == 1
    assert good["pins"]["PB2"] == []
    assert [m["SWJ"] for m in good["mapr"]] == [4, 2, 7, 2]
    assert good["frames"] == [{"id": 514, "data": "ea1c000000000000"}]
    assert good["adc"] == [[0, 1, 9]]
    assert good["events"]["half"] == good["events"]["full"] == 1


def test_history():
    b = GPIO + 1024
    trace = [f"{b + 16} 32", f"{b} {0x44844444}", f"{b + 20} 32", f"{b} {0x44444444}"]
    d = decode(trace, ["xSchedulerRunning 0"])
    assert [s["mode"] for s in d["pins"]["PB5"]] == ["pull-up", "pull-down", "floating"]
    assert not d["first"]["GPIOB"]["clock"]


@pytest.mark.parametrize("path,value,error", [
    (("pins", "PA2", 0, "mode"), "pp", "PA2: unexpected pp"),
    (("mapr", -1, "TIM2"), 3, "TIM2_REMAP=1"),
    (("mapr", -1, "CAN"), 1, "CAN_REMAP=2"),
    (("mapr", -1, "SWJ"), 4, "SWJ: expected JTAG off"),
    (("first", "AFIO", "clock"), False, "AFIO: clock off at first write"),
    (("pins", "PB4"), [{"mode": "pp"}], "PB4: unexpected pp"),
    (("pins", "PB6"), [{"mode": "pp", "step": 20}, {"mode": "floating", "step": 21}],
     "PB6: unexpected pp"),
    (("pins", "PC14"), [], "PC14: missing od"),
    (("pins", "PC15", 0, "MHz"), 50, "PC15: expected 2 MHz"),
    (("pins", "PA10", 0, "initial"), 0, "PA10: select must idle high"),
    (("adc", 0, 2), 8, "ADC1: sequences"),
    (("adc_div",), 8, "ADC1: expected PCLK2/6"),
    (("exti", "5", "port"), "A", "EXTI5: expected PB5 falling only"),
    (("exti", "5", "rising"), True, "EXTI5: expected PB5 falling only"),
    (("nvic", "EXTI9_5"), 7, "EXTI9_5: expected enabled at priority 6"),
    (("nvic", "irq37"), 2, "irq37: unexpected interrupt"),
    (("pins", "PC13"), [{"mode": "floating", "step": 30}], "PC13: missing pp"),
    (("dma", "2"), ["0x4001244c"], "DMA1_Channel2: unexpected peripheral"),
    (("transfers", 0, "direction"), "TX", "DMA1_Channel1: expected ADC1 transfer"),
    (("dma", "1"), [], "DMA1_Channel1: missing ADC1 DR"),
    (("timers", "TIM1", "arr"), 3600, "TIM1: expected 20 kHz"),
    (("timers", "TIM4", "encoder"), 1, "TIM4: expected encoder mode 3"),
    (("uart", "USART1", "rx"), True, "USART1: expected TX"),
    (("uart", "USART2", "baud"), 4800, "USART2: expected TX"),
    (("drivers", "flash"), False, "flash: missing success evidence"),
    (("enabled", "SPI1"), False, "SPI1: expected enabled=True"),
])
def test_mismatch(good, path, value, error):
    node = good
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    assert any(error in message for message in check(good))


def test_wiring(good, monkeypatch):
    monkeypatch.setitem(NET, "PB5", "E1A")
    assert check(good) == ["PB5: board E1A, expected IMU_INT", "PB5: E1A requires 5 V tolerance"]


def test_signal(good, monkeypatch):
    monkeypatch.delitem(ST["PA8"], "TIM1_CH1")
    assert check(good) == ["PA8: ST lacks TIM1_CH1"]


def test_clock(good):
    good["clocks"].append("LSE")
    assert check(good) == ["LSE: forbidden clock"]


def test_bus2(good):
    good["case"] = "bus2"
    for pin in ("PA1", "PB1", "PA5", "PA6", "PA7", "PA10", "PC13", "PB8", "PB9"):
        good["pins"][pin] = []
    good["pins"].update(PB5=[dict(mode="pull-up")], PB10=[dict(mode="af-od")],
                        PB11=[dict(mode="od"), dict(mode="af-od")])
    good["adc"] = [[0]]
    good["dma"].update({"1": [], "5": ["0x40005810"]})
    good["transfers"] = [dict(channel="5", address="0x40005810", direction="RX")]
    good["nvic"] = dict(EXTI9_5=6, USART2=2, DMA1_Channel5=6)
    good["enabled"] = dict(I2C2=True, SPI1=False, CAN1=False)
    good["clocks"].append("I2C2")
    good["first"]["I2C2"] = dict(clock=True, address="0x40005800")
    assert check(good) == []
    # Without an MPU-6050 the firmware never starts the transfer, so its absence is not an error ...
    good["transfers"].clear()
    good["dma"]["5"].clear()
    assert check(good) == []
    # ... but a transfer from anywhere else on that channel is.
    good["dma"]["5"].append("0x40005410")
    assert check(good) == ["DMA1_Channel5: unexpected peripheral 0x40005410"]


def test_link(good):
    good["case"] = "link"
    assert check(good) == ["DMA1_Channel7: expected USART2_TX transfers=True",
                           "USART2: expected TX, RX=True, 115200 baud"]
    good["transfers"].append(dict(channel="7", address="0x40004404", direction="TX"))
    good["uart"]["USART2"]["baud"] = 36e6 / 312
    assert check(good) == []
    good["case"] = "all"        # the other builds only listen
    assert "DMA1_Channel7: expected USART2_TX transfers=False" in check(good)


def test_battery_off(good):
    good["case"] = "usb"
    for pin in ("PA1", "PB1", "PA5", "PA6", "PA7", "PA10", "PC13", "PB5", "PB8", "PB9"):
        good["pins"][pin] = []
    good.update(adc=[[0]], exti={}, nvic=dict(USART2=2, DMA1_Channel1=7),
                enabled=dict(I2C2=False, SPI1=False, CAN1=False), drivers=dict(scheduler=True))
    assert check(good) == []
    good["pins"]["PC13"] = [dict(mode="pp", MHz=2, initial=1, level=1, step=40)]
    good["enabled"]["SPI1"] = True
    assert check(good) == ["PC13: unexpected pp", "SPI1: expected enabled=False"]


def test_pin_swap(good):
    pins = good["pins"]
    pins["PA2"], pins["PA3"] = pins["PA3"], pins["PA2"]
    assert "PA3: unexpected af-pp" in check(good)


def test_transient_remap(good):
    final = good["mapr"][-1]
    good["mapr"].extend([dict(final, step=60, TIM2=0), dict(final, step=61)])
    errors = check(good)
    assert len(errors) == 2 and all("TIM2_REMAP=1" in e for e in errors)
