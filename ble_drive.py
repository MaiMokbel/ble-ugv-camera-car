"""
UGV hold-to-drive - control the car from the laptop over BLE
(HC-05 BLE clone: FFE1 = replies, FFE2 = commands).

Click inside this window first, then HOLD the arrow keys:
  UP    = all four wheels forward
  DOWN  = all four wheels backward
  RIGHT = right wheels forward, left wheels backward
  LEFT  = left wheels forward, right wheels backward
  let go = the car stops
  1-9   = speed (1 = very slow)
  Q     = quit (stops the car)

Shows sensor readings from the car once per second:
  T = temperature (C), L = light (0-1023), D = distance (cm),
  A = accelerometer x,y,z, G = gyro x,y,z, BLOCKED = obstacle ahead

Install once:  pip install bleak
"""
import asyncio
import ctypes
import msvcrt
import time
from bleak import BleakClient, BleakScanner, BleakError

DEVICE_ADDRESS = "a9:4b:b8:d0:98:44"
NOTIFY_UUID = "0000ffe1-0000-1000-8000-00805f9b34fb"  # module -> laptop
WRITE_UUID = "0000ffe2-0000-1000-8000-00805f9b34fb"   # laptop -> module

REPEAT_WHILE_HELD = 0.15  # seconds: resend the command while a key is held
REPEAT_WHEN_IDLE = 0.5    # seconds: resend "stop" when nothing is held
LOOP_DELAY = 0.02         # seconds (50 checks per second)

WINDOW_TITLE = "UGV DRIVE"
VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN = 0x25, 0x26, 0x27, 0x28

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
kernel32.SetConsoleTitleW(WINDOW_TITLE)


def handle_rx(_, data: bytearray):
    print(data.decode("utf-8", errors="ignore"), end="", flush=True)


def window_focused():
    """True only when this window is in front, so arrows in other apps don't move the car."""
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    return WINDOW_TITLE in buf.value


def key_held(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def drive_state():
    """Which command to send right now, based on the arrow keys being held."""
    if not window_focused():
        return "S"
    up, down = key_held(VK_UP), key_held(VK_DOWN)
    left, right = key_held(VK_LEFT), key_held(VK_RIGHT)

    # Turning wins if a side arrow is held together with up/down.
    if left and not right:
        return "L"
    if right and not left:
        return "R"
    if up and not down:
        return "F"
    if down and not up:
        return "B"
    return "S"


def read_key():
    """Speed digits and Q only. Arrow presses are drained here and read as 'held' instead."""
    if not msvcrt.kbhit():
        return None
    ch = msvcrt.getch()
    if ch in (b"\x00", b"\xe0"):
        msvcrt.getch()                      # drop the arrow code
        return None
    key = ch.decode("utf-8", errors="ignore").upper()
    if key == "Q" or (len(key) == 1 and key in "123456789"):
        return key
    return None


async def run_session():
    print(f"\nScanning for {DEVICE_ADDRESS}...")
    device = await BleakScanner.find_device_by_address(DEVICE_ADDRESS, timeout=5.0)
    if not device:
        print("Device not found. Retrying...")
        return True

    print("Connecting...")
    async with BleakClient(device) as client:
        connected_at = time.monotonic()
        await asyncio.sleep(0.3)

        chars = {}
        for service in client.services:
            for char in service.characteristics:
                chars[char.uuid.lower()] = char

        notify_char = chars.get(NOTIFY_UUID)
        write_char = chars.get(WRITE_UUID)
        if write_char is None or not ({"write", "write-without-response"} & set(write_char.properties)):
            write_char = notify_char

        if not write_char:
            print("UART characteristic (FFE1/FFE2) not found. Retrying...")
            return True

        use_response = "write-without-response" not in write_char.properties
        if notify_char and ({"notify", "indicate"} & set(notify_char.properties)):
            await client.start_notify(notify_char, handle_rx)

        last_sent = 0.0

        async def send(cmd: str):
            nonlocal last_sent
            await client.write_gatt_char(write_char, cmd.encode(), response=use_response)
            last_sent = time.monotonic()

        print("Connected!  HOLD arrows to drive | let go = stop | 1-9 speed | Q quit\n")

        last_state = "S"
        await send("S")
        while client.is_connected:
            key = read_key()
            if key == "Q":
                try:
                    await send("S")
                except BleakError:
                    pass
                return False
            if key:
                print(f"\n[Speed {key}]")
                await send(key)
                await asyncio.sleep(0.03)
                await send(key)   # twice: the Arduino can miss a byte while sending sensor data

            state = drive_state()
            repeat = REPEAT_WHILE_HELD if state != "S" else REPEAT_WHEN_IDLE
            if state != last_state or time.monotonic() - last_sent >= repeat:
                await send(state)
                last_state = state

            await asyncio.sleep(LOOP_DELAY)

        held = time.monotonic() - connected_at
        print(f"\n[{time.strftime('%H:%M:%S')}] DISCONNECTED after {held:.0f} s - car stops by itself. Reconnecting...")
        print("  Tip: if 'UGV READY' appears after reconnecting, the Arduino reset = power problem.")
        return True


async def main():
    keep_running = True
    while keep_running:
        try:
            keep_running = await run_session()
        except Exception as e:
            print(f"\n[{time.strftime('%H:%M:%S')}] Connection error: {e} - reconnecting...")
            await asyncio.sleep(0.5)
    print("Bye.")


if __name__ == "__main__":
    asyncio.run(main())
