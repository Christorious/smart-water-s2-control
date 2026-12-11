# 04-ICD addendum for the S2 control board, rev A0 (confirmed by Christian, 2026-11-10)

## New and changed GPIO

| GPIO | Net | Direction | Notes |
|---|---|---|---|
| IO1 | VBAT_SENSE | ADC1_CH0 in | R22 1 MΩ / R23 150 kΩ / C18 100 nF; V_bat = V_adc x 7.67 (14.6 V reads 1.90 V) |
| IO5 | SENS_EN | out | High turns on 3V3_SW (Q6) and 5V_SW (Q7); R34 100 kΩ holds rails off in reset and sleep |
| IO21 | WDT_KICK | out | TPS3431 WDI; watchdog armed only while PUMP_CTRL is high; kick period to be checked against the datasheet for the 12 nF CWD |
| TXD0 / RXD0 | UART_TX / UART_RX | debug | J12 header |
| IO4 | CT_SENSE | ADC1_CH3 in | SCT013-030, I_rms = 30 x V_rms about the 1.65 V bias; bias from 3V3_SW |
| IO12 | FLOW_PULSE | in | YF-S201 pulled up to 5V_SW (R10 4.7 kΩ), divided by R36 10 kΩ / R37 20 kΩ |
| IO11 | PUMP_CTRL | out | Drives Q1, which sinks the off-board K1 12 V coil on J5; R17 100 kΩ pull-down |

IO35 to IO37 are used by the octal PSRAM. IO38 to IO42 and IO45 to IO48 are unused.

## Interface changes

- K1 moves off the board into the mains bay. J5 carries only BAT_PROT (+12 V) and the switched coil return, with flyback diode D6 on the board.
- MP1584 and AMS1117 are replaced by LMR16030 (5 V) and AP2112K-3.3.
- The I2C pull-ups R26 and R27 (4.7 kΩ) go to 3V3_SW. RTC SQW has R28 100 kΩ to the always-on 3V3, and the firmware sets BBSQW.

## Firmware power mode

Light sleep with WiFi modem sleep. The board wakes every 30 to 60 s to sample and keeps MQTT connected, so commands arrive within 5 s. The sensor rails turn on for each sample and stay on while the pump runs. Deep sleep with an RTC wake is kept as a low-battery mode. The expected draw is 1.5 to 3 Wh/day.
