# UGV Test Car – Bluetooth LE Control with Sensors

An Arduino Uno ground vehicle driven from a Windows laptop over Bluetooth Low Energy.
The car streams sensor readings (temperature, light, distance, motion) back to the laptop
and stops on its own when it gets close to an obstacle.

## Features

- **Hold-to-drive** with the arrow keys – the car moves only while a key is held
- **Smooth acceleration** and a gentle kick-start so very slow speeds don't stall
- **Spin turns** – one side forward, the other side backward, with extra turning power
- **9 speed levels** (keys `1`–`9`), starting at a very slow crawl for table tests
- **Obstacle stop** – forward is blocked when something is closer than 20 cm
- **Live sensor data** once per second: LM35, LDR, HC-SR04, MPU6050
- **Safety stop** if the key is released or the Bluetooth link drops (0.6 s)

## Repository contents

| Path | What it is |
|---|---|
| `sketch_nov29a/sketch_nov29a.ino` | Arduino Uno sketch (motors, sensors, obstacle stop) |
| `ble_drive.py` | Laptop controller (Python, BLE via `bleak`) |
| `requirements.txt` | Python dependencies |
| `setup_venv.bat` | One-time setup: creates `.venv` and installs `bleak` |
| `run_car.bat` | Starts the controller using `.venv` |
| `proteus/UGV_car.pdsprj` | Proteus simulation / schematic |
| `proteus/ugv_test_1.hex` | Compiled firmware loaded into the Arduino UNO in Proteus |
| `proteus/ugv_test_1/ugv_test_1.ino` | Source code of that HEX (stage-1 hardware/simulation test) |

## Hardware

- Arduino Uno
- L298N dual motor driver + 4 DC motors (2 per side)
- BLE serial module (sold as "HC-05", actually BLE – service `FFE0`, notify `FFE1`, write `FFE2`)
- LM35 temperature sensor
- LDR (light sensor) + 10 kΩ resistor
- HC-SR04 ultrasonic sensor (mounted at the front)
- MPU6050 accelerometer / gyroscope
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

## Proteus simulation

1. Open `proteus/UGV_car.pdsprj` in Proteus.
2. Double-click the Arduino UNO, set **Program File** to `proteus/ugv_test_1.hex`, and set the clock to 16 MHz.
3. Run the simulation.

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
