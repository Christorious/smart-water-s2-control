# S2 breadboard wiring (ESP32-S3-DevKitC-1), rev A0, 2026-11-10

Low voltage only. The relay module stands in for Q1 and the off-board 12 V pilot relay K1; nothing at mains voltage goes on the breadboard. Open in Wokwi by starting a new ESP32-S3 project, then pasting diagram.json, sketch.ino and libraries.txt into the matching tabs.

| GPIO | Board net | Breadboard part (Wokwi stand-in) | Wiring |
|---|---|---|---|
| IO1 | VBAT_SENSE | 10 kΩ pot | wiper to IO1, ends to 3V3 and GND; firmware multiplies by 7.67 |
| IO2 | ULTRA_TRIG | HC-SR04 TRIG | VCC to 5V, GND to GND |
| IO3 | ECHO_3V3 | HC-SR04 ECHO | real build: 1 kΩ from ECHO to IO3, 2 kΩ from IO3 to GND |
| IO4 | CT_SENSE | 10 kΩ pot (SCT013-030 stand-in) | wiper to IO4, ends to 3V3 and GND; 1.65 V reads 0 A |
| IO5 | SENS_EN | blue LED + 220 Ω | anode via resistor to IO5, cathode to GND |
| IO6 | FS_TANK_FULL | slide switch | to GND when closed (internal pull-up) |
| IO7 | FS_SOURCE_LOW | slide switch | to GND when closed (internal pull-up) |
| IO8 / IO9 | I2C SDA / SCL | DS3231 module (DS1307 in Wokwi) | module VCC to 3V3, GND to GND |
| IO10 | DS18B20_DATA | DS18B20 | 4.7 kΩ DQ to 3V3, VCC to 3V3 |
| IO11 | PUMP_CTRL | 5 V relay module IN | module VCC to 5V, GND to GND; contacts left unwired |
| IO12 | FLOW_PULSE | push button (YF-S201 stand-in) | button to GND; real YF-S201 needs 10 k/20 k divider |
| IO13 | LED_GREEN | green LED + 220 Ω | heartbeat |
| IO14 | LED_RED | red LED + 220 Ω | fault |
| IO17 | RTC_SQW | RTC SQW pin | internal pull-up |
| IO18 | BUZZER | active buzzer (+) | (−) to GND; a 5 V buzzer above ~20 mA needs a transistor |
| IO21 | WDT_KICK | white LED + 220 Ω | toggles every 0.5 s while the pump runs |
