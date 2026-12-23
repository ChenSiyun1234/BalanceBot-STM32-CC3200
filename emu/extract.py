"""I extract the LQFP48 signals and AFIO choices from ST's open pin data."""
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def extract(directory):
    mcu = ET.parse(directory / "STM32F103C8-BTx.xml")
    gpio = ET.parse(directory / "GPIO-STM32F103x8_gpio_v1_0_Modes.xml")
    modes = {}
    for pin in gpio.findall("{*}GPIO_Pin"):
        for signal in pin.findall("{*}PinSignal"):
            choices = []
            for block in signal.findall("{*}RemapBlock"):
                if block.get("DefaultRemap") == "true":
                    choices.append("DEFAULT")
                for value in block.findall(".//{*}PossibleValue"):
                    choices.append(value.text.removeprefix("__HAL_AFIO_REMAP_"))
            modes[pin.get("Name").split("-")[0], signal.get("Name")] = choices

    pins = {}
    for pin in mcu.findall("{*}Pin"):
        if pin.get("Type") == "I/O":
            name = pin.get("Name").split("-")[0]
            signals = [s.get("Name") for s in pin.findall("{*}Signal")]
            pins[name] = {s: modes.get((name, s), []) for s in signals}
    return pins


if __name__ == "__main__":
    pins = extract(Path(sys.argv[1]))
    rows = [f'  "{p}": {json.dumps(signals)}' for p, signals in pins.items()]
    Path(__file__).with_name("stm32f103c8_pins.json").write_text("{\n" + ",\n".join(rows) + "\n}\n")
