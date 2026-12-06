# IoT Project: Smart Water Monitoring System

## Project Description

This project uses an ESP32 to monitor water clarity through a turbidity sensor and measure water-surface temperature with an MLX90614 sensor. Readings are displayed on a 16×2 LCD, a live webpage, and a Telegram bot over Wi-Fi.

## Group Members and Contributions

| Member | Contribution |
|---|---|
| Heng Sakada | Developed and programmed the system |
| Eab Meying | Connected and tested the hardware wiring |
| Bunroeung Sonika | Prepared the presentation slides |

All members contributed to brainstorming the project idea and assembling and testing the final system together.

## Hardware and Software

**Hardware:** ESP32 development board, turbidity probe with Sensor V1.1 interface board, MLX90614 temperature sensor, 16×2 I²C LCD, connecting wires, USB cable, and Wi-Fi connection.

**Software:** MicroPython, Thonny IDE, Telegram bot, web browser, and MicroPython modules (`machine`, `network`, `socket`, `json`, `time`, `requests`/`urequests`).

## Pin Connections

| Component | Pin | ESP32 connection |
|---|---|---|
| LCD (I²C address `0x27`) | SDA / SCL | GPIO21 / GPIO22 |
| MLX90614 (I²C address `0x5A`) | SDA / SCL | GPIO21 / GPIO22 |
| LCD and MLX90614 | Power / GND | Compatible power supply / GND |
| Turbidity Sensor V1.1 | V / G | 5V / GND |
| Turbidity Sensor V1.1 | A | GPIO34 (3.3V-safe analog input connection) |
| Turbidity Sensor V1.1 | D | Not used |

The turbidity probe connects to the Sensor V1.1 interface board. In the tested setup, its wires were connected **red → 1, blue → 2, yellow → 3**. The board's analog output must be kept within the ESP32's 3.3V input limit.

## Setup

1. Install MicroPython on the ESP32 and select **MicroPython (ESP32)** in Thonny.
2. Connect the hardware according to the pin table.
3. Create `config.py` on the ESP32 with the Wi-Fi and Telegram settings:

   ```python
   WIFI_NAME = "YOUR_WIFI_NAME"
   WIFI_PASSWORD = "YOUR_WIFI_PASSWORD"
   BOT_TOKEN = "YOUR_BOT_TOKEN"
   CHAT_ID = "YOUR_CHAT_ID"
   ```

4. Save `main.py` and `config.py` to the ESP32 using Thonny.
5. Connect to a compatible 2.4 GHz Wi-Fi network and run `main.py`.

## How to Run and Test

- **LCD:** Check that turbidity and temperature readings alternate on the screen.
- **Website:** Open the local IP address printed in Thonny on a device connected to the same Wi-Fi network. The dashboard updates automatically.
- **Telegram:** Send `/status`, `/turbidity`, `/temperature`, or `/help` to the bot.
- **Sensors:** Place the turbidity probe in water and aim the MLX90614 at the exposed water surface to observe readings.

During testing, the turbidity sensor produced approximately **2209 ADC outside water** and **2625 ADC in clear water**.

## Limitations

- Turbidity classifications use experimental ADC thresholds; the sensor has not been calibrated in NTU or tested across multiple cloudy-water samples.
- Measurements do not establish whether water is safe to drink.
- The website is accessible locally and depends on Wi-Fi connectivity.
- The MLX90614 measures surface temperature without touching the water.

## References

- [MicroPython documentation](https://docs.micropython.org/)
- [ESP32 documentation](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/)
- [Telegram Bot API](https://core.telegram.org/bots/api)
