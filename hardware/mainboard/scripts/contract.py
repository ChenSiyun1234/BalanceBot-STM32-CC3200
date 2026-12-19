"""Pin-level contract for the BalanceBot main board. Plain Python 3.

PARTS: ref -> (value, footprint, LCSC number, sheet). NETS: name -> pins.
NC: pins that are left open on purpose. Edit here first, then the schematic.
"""

S = "Connector_PinSocket_2.54mm:PinSocket_1x%02d_P2.54mm_Vertical"
H = "Connector_PinHeader_2.54mm:PinHeader_%s_P2.54mm_Vertical"
R8, C8 = "Resistor_SMD:R_0805_2012Metric", "Capacitor_SMD:C_0805_2012Metric"
SO8 = "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"
XH6 = "Connector_JST:JST_XH_B6B-XH-A_1x06_P2.50mm_Vertical"
XH4 = "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical"
LED = "LED_SMD:LED_0805_2012Metric"

PARTS = {
    # modules
    "U1": ("BluePill", "mainboard:BluePill_Socket", "C2905423", "mcu"),
    "J1": ("GY-521", S % 8, "C54876730", "mcu"),
    "J2": ("HC-05", "mainboard:HC05_Socket_2x06_RightAngle", "C22373932", "mcu"),
    "J3": ("HC-SR04", S % 4, "C54876726", "mcu"),
    "J4": ("OLED", "mainboard:OLED_Socket_2x04_RightAngle", "C42163146", "mcu"),
    "J5": ("ICM42688", S % 8, "C54876730", "mcu"),
    "JP1": ("INT SEL", "Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm", "", "mcu"),
    "R1": ("1k", R8, "C17513", "mcu"),
    "R2": ("10k", R8, "C17414", "mcu"),
    # MD220A and power
    "J7": ("MD220A", "mainboard:MD220A_Socket_1x16_Bottom", "C2905421", "power"),
    "J18": ("MD220A POWER", "mainboard:MD220A_Power_2x05_Bottom", "", "power"),   # two 1x5 strips
    "D1": ("SS14", "Diode_SMD:D_SMA", "C83852", "power"),
    "C1": ("100uF 16V", "Capacitor_SMD:CP_Elec_6.3x5.4", "C970684", "power"),
    "C2": ("10uF", C8, "C5448891", "power"),
    "C3": ("10uF", C8, "C5448891", "power"),
    "C4": ("100nF", C8, "C49678", "power"),
    "C5": ("100nF", C8, "C49678", "power"),
    "C6": ("10uF", C8, "C5448891", "power"),
    "R3": ("10k", R8, "C17414", "power"),
    "R6": ("1k", R8, "C17513", "power"),
    "R7": ("1k", R8, "C17513", "power"),
    "D2": ("5V", LED, "C2297", "power"),
    "D3": ("3V3", LED, "C2297", "power"),
    # flash and CAN
    "J16": ("W25Q64", S % 6, "C40877", "flash_can"),
    "R8": ("100k", R8, "C149504", "flash_can"),
    "R11": ("33R", R8, "C17634", "mcu"),
    "R12": ("33R", R8, "C17634", "mcu"),
    "U3": ("SN65HVD230DR", SO8, "C12084", "flash_can"),
    "C8": ("100nF", C8, "C49678", "flash_can"),
    "R13": ("10k", R8, "C17414", "flash_can"),
    "R14": ("120R", "Resistor_SMD:R_1206_3216Metric", "C17909", "flash_can"),
    "JP2": ("TERM", H % "1x02", "C492401", "flash_can"),
    "D4": ("NUP2105LT1G", "Package_TO_SOT_SMD:SOT-23", "C14486", "flash_can"),
    "J8": ("CAN", XH4, "C144395", "flash_can"),
    "J9": ("CAN", XH4, "C144395", "flash_can"),
    # test
    "J14": ("TEST", H % "2x06", "C492423", "test"),
    "J17": ("AUX", H % "1x10", "C492409", "mcu"),
    "J15": ("UART", H % "1x03", "C49257", "test"),
}

NETS = {
    "GND": "U1.19 U1.39 U1.40 J1.2 J1.7 J2.4 J3.4 J4.1 J5.2 J7.6 C1.2 C2.2 C3.2 C4.2 C5.2 C6.2 "
           "D2.1 D3.1 J16.3 U3.2 C8.2 R13.2 D4.3 J8.1 J8.4 J9.1 J9.4 J15.1 "
           "J14.6 J14.8 J14.10 J14.12 J17.1 J17.4 J17.7 "
           "J18.2 J18.4 J18.6 J18.8 J18.10",
    "+5V": "J7.7 J18.5 J18.7 J18.9 D1.2 J2.5 J3.1 C1.1 C2.1 R6.1",
    "+3V3": "J7.8 J18.1 J18.3 J1.1 J4.2 J5.1 R2.1 C3.1 C4.1 R7.1 J16.6 R8.1 U3.3 C8.1",
    "MCU_5V": "D1.1 U1.18 C6.1",
    "MCU_3V3": "U1.20 U1.38 J17.10",
    "LED_5V": "R6.2 D2.2",
    "LED_3V3": "R7.2 D3.2",
    # motor driver
    "E2A": "J7.1 U1.14",
    "E2B": "J7.2 U1.15",
    "E1A": "J7.3 U1.10",
    "E1B": "J7.4 U1.11",
    "VBAT_DIV": "J7.5 R3.1",
    "VBAT_ADC": "R3.2 C5.1 U1.25",
    "PWMB": "J7.10 U1.8",
    "BIN2": "J7.11 U1.4",
    "BIN1": "J7.12 U1.3",
    "STBY": "J7.13 U1.29",
    "AIN1": "J7.14 U1.1",
    "AIN2": "J7.15 U1.2",
    "PWMA": "J7.16 U1.5",
    # modules
    "I2C_SCL": "U1.35 J1.3 J17.5",
    "I2C_SDA": "U1.36 J1.4 J17.6",
    "GY521_INT": "J1.8 JP1.1",
    "IMU_INT": "JP1.2 U1.13 J14.3",
    "ICM_INT1": "J5.7 JP1.3",
    "BT_TX": "U1.27 R1.1",
    "BT_RXD": "R1.2 J2.2",
    "BT_TXD": "J2.3 U1.28",
    "US_TRIG": "U1.33 J3.2",
    "US_ECHO": "J3.3 U1.9",
    "OLED_SCL": "U1.23 J4.3",
    "OLED_SDA": "U1.24 J4.4",
    "IMU_CS": "U1.7 R2.2 J5.6 J14.2",
    # SPI1
    "SCK_MCU": "U1.30 R11.1",
    "MOSI_MCU": "U1.32 R12.1",
    "SPI_SCK": "R11.2 J16.2 J5.3 J14.5",
    "SPI_MOSI": "R12.2 J16.1 J5.4 J14.7",
    "SPI_MISO": "U1.31 J16.4 J5.5 J14.9",
    "FLASH_CS": "U1.22 R8.2 J16.5 J14.11",
    # CAN
    "CAN_TX": "U1.17 U3.1 J17.8",
    "CAN_RX": "U1.16 U3.4 J14.4",
    "CAN_RS": "U3.8 R13.1",
    "CAN_H": "U3.7 D4.1 J8.2 J9.2 R14.1",
    "CAN_L": "U3.6 D4.2 J8.3 J9.3 JP2.2",
    "CAN_TERM": "R14.2 JP2.1",
    # test
    "PROBE": "U1.12 J14.1",
    "UART_TX": "U1.6 J15.2",
    "NRST": "U1.37 J17.9",
}

NC = "U1.21 J1.5 J1.6 J2.1 J2.6 J5.8 J7.9 U3.5 J15.3".split()

NETS = {k: set(v.split()) for k, v in NETS.items()}

# Two-pin nets that carry no label in the schematic; the names here are only for this file.
UNNAMED = {"LED_5V", "LED_3V3", "CAN_TERM", "CAN_RS", "SCK_MCU", "MOSI_MCU"}

# Two identical motor channels. The connector pin order is the MD220A one, pin 1 on the square pad.
for ch, (jd, jm, rs, u, cv, rf, cf), enc, adc, aux in (
    ("A", ("J10", "J11", "R15", "U4", "C9", "R16", "C10"), "E1", "U1.26", "J17.2"),
    ("B", ("J12", "J13", "R17", "U5", "C11", "R18", "C12"), "E2", "U1.34", "J17.3"),
):
    PARTS.update({
        jd: ("DRV " + ch, XH6, "C144397", "current"),
        jm: ("MOT " + ch, XH6, "C144397", "current"),
        rs: ("25mR 2W", "Resistor_SMD:R_2512_6332Metric", "C2904229", "current"),
        u: ("INA240A1DR", SO8, "C2060769", "current"),
        cv: ("100nF", C8, "C49678", "current"),
        rf: ("1k", R8, "C17513", "current"),
        cf: ("10nF", C8, "C83170", "current"),
    })
    m = "M%s_" % ch
    NETS.update({
        m + "DRV1": {jd + ".1", rs + ".1", u + ".8"},
        m + "MOT1": {jm + ".1", rs + ".2", u + ".1"},
        m + "ENC5V": {jd + ".2", jm + ".2"},
        m + enc + "B": {jd + ".3", jm + ".3"},
        m + enc + "A": {jd + ".4", jm + ".4"},
        m + "ENCGND": {jd + ".5", jm + ".5"},
        m + "DRV2": {jd + ".6", jm + ".6"},
        "I%s_OUT" % ch: {u + ".5", rf + ".1"},
        "I%s_ADC" % ch: {rf + ".2", cf + ".1", adc, aux},
    })
    NETS["MCU_3V3"] |= {u + ".6", u + ".7", cv + ".1"}
    NETS["GND"] |= {u + ".2", u + ".3", cv + ".2", cf + ".2"}
    NC.append(u + ".4")
