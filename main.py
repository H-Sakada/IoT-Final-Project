
from machine import Pin, ADC, I2C
from time import sleep_ms, ticks_ms, ticks_diff
import network
import socket
import gc
import json

try:
    import requests
except ImportError:
    import urequests as requests

# ===================================
# 1. YOUR SETTINGS
# ===================================

# Keep secrets in config.py on the ESP32 (see config_example.py).
from config import WIFI_NAME, WIFI_PASSWORD, BOT_TOKEN, CHAT_ID

# These settings can be adjusted for your demonstration.
AUTO_REPORT = True
REPORT_INTERVAL = 3000       # milliseconds; demo only, frequent notifications
SENSOR_INTERVAL = 2000       # refresh sensor readings every 2 seconds
BOT_POLL_INTERVAL = 10000    # Telegram command polling every 10 seconds
LCD_PAGE_INTERVAL = 4000     # alternate LCD screen every 4 seconds

# Set True temporarily to display FAKE temperature while testing.
# Set False to use the physical MLX90614.
SIMULATE_TEMPERATURE = False
SIMULATED_TEMPERATURE_C = 28.5

# ===================================
# 2. TURBIDITY SENSOR
# ===================================

sensor = ADC(Pin(34))
sensor.atten(ADC.ATTN_11DB)

adc_value = 0
water_status = "STARTING"

def classify(adc):
    if adc == 0:
        return "NO SIGNAL"
    if adc >= 4000:
        return "ADC SATURATED"
    elif adc >= 2300:
        return "CLEAR"
    elif adc >= 2000:
        return "SLIGHTLY CLOUDY"
    else:
        return "DIRTY"

def read_sensor():
    global adc_value, water_status

    total = 0
    for i in range(20):
        total += sensor.read()
        sleep_ms(10)

    adc_value = total // 20
    water_status = classify(adc_value)

    print("ADC:", adc_value,
          "| Status:", water_status)

# ===================================
# 3. LCD SETUP
# ===================================

i2c = I2C(
    0,
    sda=Pin(21),
    scl=Pin(22),
    freq=100000
)

devices = i2c.scan()
print("I2C devices:", [hex(x) for x in devices])

if not devices:
    raise RuntimeError("LCD not detected")

LCD_ADDR = 0x27 if 0x27 in devices else devices[0]

# ===================================
# MLX90614 (shares I2C GPIO 21/22 with LCD)
# ===================================

MLX_ADDR = 0x5A
surface_temp_c = None
ambient_temp_c = None
temperature_mode = "SIMULATED" if SIMULATE_TEMPERATURE else "UNAVAILABLE"

# MLX90614 registers: object temperature = 0x07, ambient = 0x06.
# Most compatible breakouts respond to standard readfrom_mem; the
# third byte is the SMBus PEC checksum (not needed for a basic demo).
def mlx_read_celsius(register):
    data = i2c.readfrom_mem(MLX_ADDR, register, 3)
    raw = data[0] | (data[1] << 8)
    if raw == 0 or (raw & 0x8000):
        raise ValueError("Invalid MLX90614 temperature response")
    return round(raw * 0.02 - 273.15, 1)


def read_temperature():
    global surface_temp_c, ambient_temp_c, temperature_mode
    if SIMULATE_TEMPERATURE:
        surface_temp_c = SIMULATED_TEMPERATURE_C
        ambient_temp_c = None
        temperature_mode = "SIMULATED"
        return
    if MLX_ADDR not in devices:
        surface_temp_c = None
        ambient_temp_c = None
        temperature_mode = "NOT CONNECTED"
        return
    try:
        surface_temp_c = mlx_read_celsius(0x07)
        ambient_temp_c = mlx_read_celsius(0x06)
        temperature_mode = "MEASURED"
        print("Surface temperature:", surface_temp_c, "C")
    except Exception as e:
        surface_temp_c = None
        ambient_temp_c = None
        temperature_mode = "READ ERROR"
        print("MLX90614 error:", e)


def temp_text():
    if surface_temp_c is None:
        return "--"
    return str(surface_temp_c) + " C"

print("MLX90614 detected:", MLX_ADDR in devices)

BACKLIGHT = 0x08
ENABLE = 0x04

def lcd_write(data):
    i2c.writeto(
        LCD_ADDR,
        bytes([data | BACKLIGHT])
    )

def pulse(data):
    lcd_write(data | ENABLE)
    sleep_ms(1)
    lcd_write(data & ~ENABLE)
    sleep_ms(1)

def send_nibble(value, rs=0):
    pulse((value & 0xF0) | rs)

def lcd_send(value, rs=0):
    send_nibble(value & 0xF0, rs)
    send_nibble((value << 4) & 0xF0, rs)

def lcd_cmd(value):
    lcd_send(value)
    if value in (0x01, 0x02):
        sleep_ms(2)

def lcd_init():
    sleep_ms(50)
    send_nibble(0x30)
    sleep_ms(5)
    send_nibble(0x30)
    sleep_ms(1)
    send_nibble(0x30)
    send_nibble(0x20)

    lcd_cmd(0x28)
    lcd_cmd(0x0C)
    lcd_cmd(0x06)
    lcd_cmd(0x01)

def lcd_text(message, row):
    lcd_cmd(0x80 if row == 0 else 0xC0)
    message = str(message)[:16]
    message += " " * (16 - len(message))

    for ch in message:
        lcd_send(ord(ch), 1)

def update_lcd(page=0):
    if page == 0:
        lcd_text("Turbidity: " + str(adc_value), 0)
        lcd_text(water_status, 1)
    else:
        lcd_text("Surface Temp:", 0)
        if temperature_mode == "SIMULATED":
            lcd_text(temp_text() + " (SIM)", 1)
        else:
            lcd_text(temp_text(), 1)

# ===================================
# 4. WIFI CONNECTION (with retries)
# ===================================

wifi = network.WLAN(network.STA_IF)
ip = None

for attempt in range(1, 4):
    print("WiFi attempt:", attempt)
    try:
        wifi.active(False)
        sleep_ms(2000)
        wifi.active(True)
        sleep_ms(2000)

        # Scan first, so we can distinguish a missing hotspot
        # from an authentication/association failure.
        nearby = wifi.scan()
        names = [item[0].decode() for item in nearby]
        print("Networks found:", len(names))
        if WIFI_NAME not in names:
            print("Configured network not visible:", WIFI_NAME)
        else:
            print("Connecting to WiFi...")
            if WIFI_PASSWORD:
                wifi.connect(WIFI_NAME, WIFI_PASSWORD)
            else:
                wifi.connect(WIFI_NAME)

            for _ in range(30):
                if wifi.isconnected():
                    break
                sleep_ms(500)

            if wifi.isconnected():
                ip = wifi.ifconfig()[0]
                print("WiFi connected!")
                print("Website: http://" + ip)
                break
            else:
                print("WiFi connection status:", wifi.status())
    except OSError as e:
        print("WiFi driver error:", e)

    sleep_ms(2000)

if ip is None:
    raise RuntimeError("WiFi failed after 3 attempts; check hotspot and config.py")

# ===================================
# 5. TELEGRAM BOT
# ===================================

API = "https://api.telegram.org/bot" + BOT_TOKEN
telegram_offset = 0

def telegram_request(method, payload):
    response = None
    try:
        gc.collect()

        response = requests.post(
            API + "/" + method,
            json=payload
        )

        result = response.json()

        if not result.get("ok", False):
            print("Telegram API error:",
                  result.get("description"))

        return result

    except Exception as e:
        print("Telegram error:", e)
        return None

    finally:
        if response is not None:
            response.close()
        gc.collect()

def telegram_message(chat_id=None, mode="status"):
    if chat_id is None:
        chat_id = CHAT_ID

    if mode == "help":
        message = ("Water Monitoring Commands\n"
                   "/status - full reading\n"
                   "/turbidity - ADC reading\n"
                   "/temperature - surface temperature\n"
                   "/help - commands")
    elif mode == "temperature":
        message = ("Water Surface Temperature\n"
                   "Temperature: " + temp_text() + "\n"
                   "Source: " + temperature_mode)
    elif mode == "turbidity":
        message = ("Turbidity Reading\n"
                   "ADC: " + str(adc_value) + "\n"
                   "Clarity: " + water_status + "\n"
                   "Experimental thresholds only")
    else:
        message = ("Water Monitoring\n"
                   "Turbidity ADC: " + str(adc_value) + "\n"
                   "Clarity: " + water_status + "\n"
                   "Surface temp: " + temp_text() + "\n"
                   "Temperature source: " + temperature_mode + "\n"
                   "Prototype clarity thresholds only")
    telegram_request("sendMessage", {"chat_id": chat_id, "text": message})

def check_telegram():
    global telegram_offset

    result = telegram_request(
        "getUpdates",
        {
            "offset": telegram_offset,
            "limit": 5,
            "timeout": 0
        }
    )

    if not result:
        return

    for update in result.get("result", []):
        telegram_offset = update["update_id"] + 1

        msg = update.get("message", {})
        chat = msg.get("chat", {})
        sender = str(chat.get("id", ""))

        # Only accept commands from your chat
        if sender != str(CHAT_ID):
            continue

        command = msg.get("text", "").split(" ")[0]
        command = command.split("@")[0].lower()

        if command in ("/start", "/help"):
            telegram_message(sender, "help")
        elif command == "/status":
            telegram_message(sender, "status")
        elif command == "/temperature":
            telegram_message(sender, "temperature")
        elif command == "/turbidity":
            telegram_message(sender, "turbidity")

# ===================================
# 6. LIVE WEBSITE
# ===================================

HTML = """<!DOCTYPE html>
<html>
<head>
<meta name="viewport"
      content="width=device-width,initial-scale=1">
<title>Water Quality Monitor</title>
<style>
body {
  font-family: Arial, sans-serif;
  background: #eaf5f4;
  text-align: center;
  padding: 30px 12px;
  color: #183d3a;
}
.card {
  background: white;
  max-width: 420px;
  margin: 25px auto;
  padding: 28px 15px;
  border-radius: 18px;
  box-shadow: 0 5px 20px #cbdedb;
}
.value {
  font-size: 52px;
  font-weight: bold;
  color: #168b81;
}
.status {
  font-size: 24px;
  font-weight: bold;
}
small { color: #667; }
</style>
</head>
<body>
<div class="card">
  <h2>Water Quality Monitor</h2>
  <p>ESP32 Live Monitoring</p>
  <hr>
  <p>Turbidity ADC</p>
  <div class="value" id="adc">--</div>
  <p>Water Clarity</p>
  <div class="status" id="status">Loading...</div>
  <hr>
  <p>Water Surface Temperature</p>
  <div class="status" id="temperature">--</div>
  <p id="tempSource">Sensor not connected</p>
  <p id="connection">Connecting...</p>
  <small>Experimental ADC thresholds.<br>
  Not a drinking-water safety test.</small>
</div>
<script>
async function refresh() {
  try {
    const response = await fetch('/data');
    if (!response.ok) throw Error('HTTP error');
    const data = await response.json();
    document.getElementById('adc').textContent = data.adc;
    document.getElementById('status').textContent =
      data.status;
    document.getElementById('temperature').textContent =
      data.temperature_c === null ? '--' : data.temperature_c + ' C';
    document.getElementById('tempSource').textContent =
      'Temperature source: ' + data.temperature_mode;
    document.getElementById('connection').textContent =
      'Live - updated';
  } catch(e) {
    document.getElementById('connection').textContent =
      'Connection lost';
  }
}
refresh();
setInterval(refresh, 2000);
</script>
</body>
</html>"""

def serve_client(server):
    try:
        client, address = server.accept()
    except OSError:
        return

    try:
        client.settimeout(2)
        request = client.recv(512)

        if request.startswith(b"GET /data "):
            payload = json.dumps({
                "adc": adc_value,
                "status": water_status,
                "temperature_c": surface_temp_c,
                "ambient_c": ambient_temp_c,
                "temperature_mode": temperature_mode
            })
            body = payload.encode()
            content_type = "application/json"

        elif request.startswith(b"GET / "):
            body = HTML.encode()
            content_type = "text/html"

        else:
            body = b"Not found"
            content_type = "text/plain"

        header = (
            "HTTP/1.1 200 OK\r\n"
            "Content-Type: " + content_type + "\r\n"
            "Content-Length: " + str(len(body)) + "\r\n"
            "Connection: close\r\n\r\n"
        )

        client.sendall(header.encode())
        client.sendall(body)

    except Exception as e:
        print("Web error:", e)

    finally:
        client.close()

# ===================================
# 7. START WEB SERVER
# ===================================

server = socket.socket()
server.setsockopt(socket.SOL_SOCKET,
                  socket.SO_REUSEADDR, 1)
server.bind(("0.0.0.0", 80))
server.listen(2)
server.settimeout(0.1)

# ===================================
# 8. MAIN PROGRAM
# ===================================

lcd_init()
lcd_text("Water Monitor", 0)
lcd_text("WiFi Connected", 1)

read_sensor()
read_temperature()
update_lcd(0)

print("System ready")
print("Open http://" + ip)
print("Telegram bot ready")
print("Temperature mode:", temperature_mode)

last_sensor = ticks_ms()
last_bot = ticks_ms()
last_report = ticks_ms()
last_lcd = ticks_ms()
lcd_page = 0

try:
    while True:
        now = ticks_ms()

        # Update sensor and LCD every 2 seconds
        if ticks_diff(now, last_sensor) >= SENSOR_INTERVAL:
            read_sensor()
            read_temperature()
            update_lcd(lcd_page)
            last_sensor = ticks_ms()

        if ticks_diff(now, last_lcd) >= LCD_PAGE_INTERVAL:
            lcd_page = 1 - lcd_page
            update_lcd(lcd_page)
            last_lcd = ticks_ms()

        # Serve local webpage
        serve_client(server)

        # Check Telegram commands on schedule
        if ticks_diff(now, last_bot) >= BOT_POLL_INTERVAL:
            check_telegram()
            last_bot = ticks_ms()

        # Automatic Telegram report on configured interval
        if AUTO_REPORT:
            if ticks_diff(now, last_report) >= REPORT_INTERVAL:
                telegram_message()
                last_report = ticks_ms()

        sleep_ms(1)

except KeyboardInterrupt:
    print("Program stopped")

finally:
    server.close()

