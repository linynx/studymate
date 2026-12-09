English · [简体中文](README.zh-CN.md)

# Main board wiring

The main board is an Adafruit Feather ESP32 V2. The SCD4x uses address `0x62` and the SSD1306 OLED uses `0x3C`, sharing GPIO20 (SCL) and GPIO22 (SDA). The bus runs at 100 kHz, and both use 3.3 V and a shared ground. The SCD4x uses periodic measurement at about one set every 5 seconds, and every 16-bit word is checked with the Sensirion CRC‑8.

The ADXL345 uses address `0x53` and sits in parallel with the OLED and SCD4x on the same I²C bus.

| Module | Pins and parameters |
| --- | --- |
| MS18 servo | GPIO4 outputs 50 Hz PWM, rest 1.50 ms, raised 2.20 ms. External 5 V with shared ground to the main board. |
| MAX98357A | GPIO25 BCLK, GPIO19 LRCLK, GPIO21 DIN. I²S uses 16 kHz, 16 bit, two channels. External 5 V with shared ground to the main board; the speaker connects to the amplifier's differential output. |
