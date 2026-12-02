# BLE UGV Camera Car – Bluetooth LE Control, Sensors and ESP32-CAM Video

An Arduino Uno ground vehicle driven from a Windows laptop over Bluetooth Low Energy.
The car streams sensor readings (temperature, light, distance, motion) back to the laptop,
stops on its own when it gets close to an obstacle, and sends live video from an
ESP32-CAM over Wi-Fi.

## Features

- **Hold-to-drive** with the arrow keys – the car moves only while a key is held
- **Smooth acceleration** and a gentle kick-start so very slow speeds don't stall
- **Spin turns** – one side forward, the other side backward, with extra turning power
- **9 speed levels** (keys `1`–`9`), starting at a very slow crawl for table tests
- **Obstacle stop** – forward is blocked when something is closer than 20 cm
- **Live sensor data** once per second: LM35, LDR, HC-SR04, MPU6050
- **Safety stop** if the key is released or the Bluetooth link drops (0.6 s)
- **Live video** from an ESP32-CAM over its own Wi-Fi (low-latency UDP stream)

## Repository contents

| Path | What it is |
|---|---|
| `sketch_nov29a/sketch_nov29a.ino` | Arduino Uno sketch (motors, sensors, obstacle stop) |
| `ble_drive.py` | Laptop controller (Python, BLE via `bleak`) |
| `requirements.txt` | Python dependencies for the car controller |
| `camera/esp32cam_udp_stream/esp32cam_udp_stream.ino` | ESP32-CAM sketch (Wi-Fi access point + UDP video stream) |
| `camera/receiver.py` | Laptop video viewer for the ESP32-CAM stream |
| `camera/requirements.txt` | Python dependencies for the video viewer |
| `setup_venv.bat` | One-time setup: creates `.venv` and installs `bleak` |
| `run_car.bat` | Starts the controller using `.venv` |
| `proteus/UGV_car.pdsprj` | Proteus simulation / schematic |
| `proteus/ugv_test_1.hex` | Compiled firmware loaded into the Arduino UNO in Proteus |
| `proteus/ugv_test_1/ugv_test_1.ino` | Source code of that HEX (stage-1 hardware/simulation test) |
| `proteus/UltraSonicTEP.HEX` | Simulation model for the ultrasonic sensor (The Engineering Projects) |

## Hardware

- Arduino Uno
- L298N dual motor driver + 4 DC motors (2 per side)
- BLE serial module (sold as "HC-05", actually BLE – service `FFE0`, notify `FFE1`, write `FFE2`)
- LM35 temperature sensor
- LDR (light sensor) + 10 kΩ resistor
- HC-SR04 ultrasonic sensor (mounted at the front)
- MPU6050 accelerometer / gyroscope
- ESP32-CAM (AI Thinker) + ESP32-CAM-MB programmer board (or a USB-to-TTL adapter)
- Separate 5 V, 2 A or more supply for the ESP32-CAM
- Battery pack for the motors (7.4 V or more recommended)

## Pin connections

### L298N motor driver

| L298N pin | Arduino pin | Function |
|---|---|---|
| ENA | D5 (PWM) | Left motors speed |
| IN1 | D4 | Left motors direction |
| IN2 | D7 | Left motors direction |
| ENB | D6 (PWM) | Right motors speed |
| IN3 | D8 | Right motors direction |
| IN4 | D9 | Right motors direction |
| GND | GND | **Common ground with the Arduino (required)** |
| 12V / VS | Battery + | Motor power |
| OUT1 / OUT2 | Left motors | 2 left motors in parallel |
| OUT3 / OUT4 | Right motors | 2 right motors in parallel |

Remove the ENA / ENB jumpers so the Arduino can control the speed.

### Bluetooth LE module

| Module pin | Arduino pin | Note |
|---|---|---|
| VCC | 5V | |
| GND | GND | |
| TXD | D10 (SoftwareSerial RX) | |
| RXD | D11 (SoftwareSerial TX) | Use a voltage divider (1 kΩ / 2 kΩ) – module RX is 3.3 V |

Baud rate: 9600.

### Sensors

| Sensor | Sensor pin | Arduino pin |
|---|---|---|
| LM35 | VOUT | A0 |
| LM35 | VCC / GND | 5V / GND |
| LDR | Divider output (LDR to 5V, 10 kΩ to GND) | A1 |
| HC-SR04 | TRIG | D2 |
| HC-SR04 | ECHO | D3 |
| HC-SR04 | VCC / GND | 5V / GND |
| MPU6050 | SDA | A4 |
| MPU6050 | SCL | A5 |
| MPU6050 | VCC / GND | 5V / GND (I2C address 0x68) |

### Pin summary

| Arduino pin | Used by |
|---|---|
| D2 | HC-SR04 TRIG |
| D3 | HC-SR04 ECHO |
| D4 | L298N IN1 |
| D5 | L298N ENA |
| D6 | L298N ENB |
| D7 | L298N IN2 |
| D8 | L298N IN3 |
| D9 | L298N IN4 |
| D10 | BLE TXD |
| D11 | BLE RXD |
| A0 | LM35 |
| A1 | LDR |
| A4 | MPU6050 SDA |
| A5 | MPU6050 SCL |

## ESP32-CAM (video)

The ESP32-CAM runs on its own: it creates its own Wi-Fi network and streams video
straight to the laptop. In this version it is **not** wired to the Arduino UNO, so the
car (Bluetooth) and the camera (Wi-Fi) work at the same time without affecting each other.

### Wiring / power

| ESP32-CAM pin | Connect to |
|---|---|
| 5V | + of a separate regulated **5 V, 2 A or more** supply |
| GND | − of that supply |

Leave the other pins unconnected and don't use the microSD slot.
A weak supply makes the ESP32-CAM reset (`Brownout detector was triggered`).

### Uploading the sketch

1. Arduino IDE → **File → Preferences → Additional boards manager URLs**, add
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
2. **Tools → Board → Boards Manager** → install **esp32 by Espressif Systems**.
3. Plug the ESP32-CAM onto the **ESP32-CAM-MB** board and connect it by USB.
4. Open `camera/esp32cam_udp_stream/esp32cam_udp_stream.ino`, choose
   **Tools → Board → AI Thinker ESP32-CAM** and the COM port, then **Upload**.
   If the upload stops at `Connecting....`: hold **IO0** on the MB board, tap **RST**, release IO0.
5. Serial Monitor at **115200** shows `UGV ESP32-CAM UDP STREAM` when it starts.

With a USB-to-TTL adapter instead: 5V→5V, GND→GND, TX→U0R, RX→U0T, and IO0→GND only
while uploading (remove it and press RST afterwards).

### Viewing the video on the laptop

1. Connect the laptop to the Wi-Fi **`ESP32-CAM-Stream`** (password `12345678`).
   The ESP32-CAM is at `192.168.4.1`.
2. Install the viewer's packages once (inside the `.venv`):
   ```
   pip install -r camera/requirements.txt
   ```
3. Run:
   ```
   python camera/receiver.py
   ```
   Press **q** in the video window to quit.

Options: `--esp 192.168.4.1 --port 5004`, or `--headless` (no window, prints FPS only).

### How the stream works

- The laptop sends `HELLO` to `192.168.4.1:5004` every second.
- The ESP32-CAM replies with JPEG frames split into UDP packets (RTP-style header
  + offset + total length), so no laptop IP has to be set in the code.
- If no `HELLO` arrives for 3 s, the camera pauses the stream.

### Camera settings (top of the sketch)

| Setting | Default | Effect |
|---|---|---|
| `ap_ssid` / `ap_password` | `ESP32-CAM-Stream` / `12345678` | Wi-Fi name and password – change the password |
| `WIFI_CHANNEL` | 11 | Try 1, 6 or 11 if the video stutters |
| `SOFT_FRAME_SIZE` | `FRAMESIZE_HQVGA` | Resolution for sensors without hardware JPEG (e.g. GC2145) |
| `SOFT_JPEG_QUALITY` | 30 | Lower = smaller and faster |

### Camera troubleshooting

| Problem | Fix |
|---|---|
| Keeps resetting, `Brownout detector was triggered` | Use a stronger 5 V supply / shorter, thicker cable |
| `Camera init failed` | Re-seat the camera ribbon cable (open the latch, push in, close) |
| `No packets yet` in `receiver.py` | Laptop isn't on the `ESP32-CAM-Stream` Wi-Fi |
| Video stutters | Change `WIFI_CHANNEL`, lower the resolution or `SOFT_JPEG_QUALITY` |

## Proteus simulation

### Required Proteus libraries

Some parts are not built into Proteus. Download them from the original sites and
install them as described below. The library files are **not** included in this
repo (they belong to their authors), except `proteus/UltraSonicTEP.HEX`, the
ultrasonic sensor's simulation model, which is kept here for convenience.

| Part | Source | Link |
|---|---|---|
| Arduino UNO | The Engineering Projects | [Arduino UNO Library for Proteus](https://www.theengineeringprojects.com/2015/12/arduino-uno-library-proteus.html) |
| HC-SR04 ultrasonic sensor | The Engineering Projects | [Ultrasonic Sensor Library for Proteus](https://www.theengineeringprojects.com/?s=ultrasonic+sensor+library+for+proteus) |
| MPU6050 | Electronics Tree | [MPU6050 Proteus Library](https://electronicstree.com/new-mpu6050-proteus-library/) |
| ESP32-CAM | The Engineering Projects | [ESP32-CAM Library for Proteus](https://www.theengineeringprojects.com/?s=esp32+cam+library+for+proteus) |
| DC motors | The Engineering Projects | [Motor libraries for Proteus](https://www.theengineeringprojects.com/?s=motor+library+for+proteus) |

More libraries: [Electronics Tree – Proteus libraries](https://electronicstree.com/free-proteus-8-libraries/)

The LM35, LDR (light-dependent resistor) and resistors / potentiometers are standard
Proteus parts.

### Installing a library in Proteus 8

1. **Close Proteus.**
2. Unzip the download. It usually contains `.LIB` + `.IDX` files (the parts) and
   sometimes `.HEX` / `.MDF` files (simulation models).
3. Copy the **`.LIB` and `.IDX`** files into the Proteus **LIBRARY** folder.
4. Copy the **`.HEX` / `.MDF`** model files into the Proteus **MODELS** folder.
5. The folders are in one of these places (depends on the installation):
   - `C:\ProgramData\Labcenter Electronics\Proteus 8 Professional\LIBRARY` and `...\MODELS`
     (`ProgramData` is hidden – paste the path into File Explorer's address bar)
   - `C:\Program Files (x86)\Labcenter Electronics\Proteus 8 Professional\LIBRARY` and `...\MODELS`
6. Open Proteus, press **P** (Pick Devices) and search for the part, e.g. `Arduino`,
   `Ultrasonic`, `MPU6050`.

### Running the simulation

1. Install the libraries above.
2. Open `proteus/UGV_car.pdsprj`.
3. Double-click the **Arduino UNO** → **Program File** → choose `proteus/ugv_test_1.hex`
   (clock 16 MHz).
4. Double-click the **ultrasonic sensor** → **Program File** → choose `proteus/UltraSonicTEP.HEX`.
   Its **TestPin** sets the simulated distance – connect it to a potentiometer and turn it to move the "obstacle".
5. Press **Play** (bottom-left).

To simulate the main car code instead, open `sketch_nov29a` in the Arduino IDE, use
**Sketch → Export Compiled Binary**, and load the `.hex` it creates in `sketch_nov29a/build/`.

## Getting started

### 1. Arduino

1. Open `sketch_nov29a/sketch_nov29a.ino` in the Arduino IDE.
2. Select **Arduino Uno** and the right COM port, then **Upload**.
3. Serial Monitor (9600) should print `UGV READY - MPU6050 OK`.

### 2. Laptop (Windows)

1. Install Python 3 (tick "Add to PATH").
2. Double-click `setup_venv.bat` once – it creates `.venv` and installs `bleak`.
   (Manual alternative: `python -m venv .venv`, then `.venv\Scripts\pip install -r requirements.txt`.)
3. Set your module's address in `ble_drive.py` (`DEVICE_ADDRESS`). Find it with the
   *Bluetooth LE Explorer* app from the Microsoft Store.
4. Power the car, then double-click `run_car.bat`. Do **not** pair the module in Windows settings.

## Controls

Click inside the controller window first – the arrows only work while it is in front.

| Key | Action |
|---|---|
| Hold ↑ | All four wheels forward |
| Hold ↓ | All four wheels backward |
| Hold → | Right wheels forward, left wheels backward |
| Hold ← | Left wheels forward, right wheels backward |
| Release | Stop |
| `1` – `9` | Speed (1 = very slow, 9 = full) |
| `Q` | Quit (stops the car) |

## Sensor output

Once per second the car sends a line like:

```
T:25.3C L:612 D:48.2cm A:120,-340,16200 G:-15,8,3
```

| Field | Meaning |
|---|---|
| `T` | LM35 temperature (°C) |
| `L` | LDR light level (0–1023) |
| `D` | Ultrasonic distance (cm), `--` = nothing in range |
| `A` | MPU6050 accelerometer X, Y, Z (raw) |
| `G` | MPU6050 gyroscope X, Y, Z (raw) |
| `BLOCKED` | Obstacle closer than 20 cm – forward disabled |

## Bluetooth protocol

| Command | Meaning |
|---|---|
| `F` / `B` | Forward / backward |
| `L` / `R` | Spin left / spin right |
| `S` | Stop |
| `1`–`9` | Speed level |

The laptop repeats the current command every 0.15 s while a key is held.
If no command arrives for 0.6 s, the car stops.

## Tuning (top of the sketch)

| Setting | Default | Effect |
|---|---|---|
| `STOP_DISTANCE_CM` | 20 | Obstacle stop distance |
| `SPEEDS[9]` | 35 … 255 | PWM for keys 1–9 |
| `TURN_MIN_PWM` | 160 | Minimum turning power |
| `ACCEL_STEP` / `DECEL_STEP` | 3 / 10 | How smooth speeding up / slowing down is |
| `REVERSE_DRIVE` | true | Swap forward and backward |
| `COMMAND_TIMEOUT_MS` | 600 | Stop after this long without commands |

## Troubleshooting

- **Bluetooth disconnects** – usually motor current spikes resetting the module. Add a
  470–1000 µF capacitor across the battery, 100 µF on the module's VCC, 0.1 µF across each
  motor, and use a charged battery. If `UGV READY` appears after a reconnect, the Arduino reset.
- **One side doesn't turn** – raise `TURN_MIN_PWM`.
- **Wheels hum but don't turn at speed 1** – raise the first values in `SPEEDS`.
- **`Device not found`** – close Bluetooth LE Explorer and disconnect your phone from the module.
- **Camera problems** – see [Camera troubleshooting](#camera-troubleshooting).
lily 