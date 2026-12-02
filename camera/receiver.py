
"""
Laptop receiver for the ESP32-CAM UDP stream with YOLO detection.

Model: yolov8m-oiv7.pt
GPU: 0
Confidence: 0.15
"""

import argparse
import socket
import struct
import time
import ctypes

import cv2
import numpy as np
from ultralytics import YOLO


HEADER = 12 + 8
FRAME_TIMEOUT = 0.5
HELLO_INTERVAL = 1.0

DEFAULT_MODEL = "yolov8m-oiv7.pt"
DEFAULT_CONF = 0.15
DEFAULT_DEVICE = "0"

DISPLAY_WIDTH = 800
DISPLAY_HEIGHT = 600

WINDOW_NAME = "ESP32-CAM"


def create_window():
    """Create ONE resizable window, sized and centred. Called once only."""
    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)   # WINDOW_NORMAL = user can resize
    cv2.resizeWindow(WINDOW_NAME, DISPLAY_WIDTH, DISPLAY_HEIGHT)
    try:
        screen_width = ctypes.windll.user32.GetSystemMetrics(0)
        screen_height = ctypes.windll.user32.GetSystemMetrics(1)
        cv2.moveWindow(
            WINDOW_NAME,
            (screen_width - DISPLAY_WIDTH) // 2,
            (screen_height - DISPLAY_HEIGHT) // 2,
        )
    except (AttributeError, OSError):
        pass  # not Windows - just leave it where it opened


def window_closed():
    """True if the user closed the window with the X button."""
    try:
        return cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1
    except cv2.error:
        return True


def main():
    ap = argparse.ArgumentParser()

    ap.add_argument("--esp", default="192.168.4.1", help="ESP32 IP address")
    ap.add_argument("--port", type=int, default=5004, help="ESP32 UDP port")
    ap.add_argument("--local-port", type=int, default=5004, help="local UDP port to listen on")
    ap.add_argument("--headless", action="store_true", help="don't open a window")
    ap.add_argument("--max-frames", type=int, default=0, help="exit after N frames (testing)")

    ap.add_argument("--model", default=DEFAULT_MODEL, help="YOLO model weights")
    ap.add_argument("--device", default=DEFAULT_DEVICE, help="GPU 0 or cpu")
    ap.add_argument("--conf", type=float, default=DEFAULT_CONF, help="Detection confidence")

    args = ap.parse_args()

    if not 0.0 <= args.conf <= 1.0:
        ap.error("--conf must be between 0.0 and 1.0")

    print(f"Loading YOLO model: {args.model}")
    model = YOLO(args.model)
    print(f"YOLO model loaded. Inference device: {args.device}")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
    sock.bind(("0.0.0.0", args.local_port))
    esp_addr = (args.esp, args.port)

    print(f"Listening on UDP {args.local_port}, sending HELLO to {esp_addr[0]}:{esp_addr[1]}")

    frames = {}
    last_hello = 0.0
    last_packet = time.time()
    warned = False
    shown = 0
    fps_count, fps_t, fps = 0, time.time(), 0.0
    dropped = 0

    # Create the window once, before the loop. It is never re-created,
    # so closing it can't make it pop open again.
    if not args.headless:
        create_window()

    try:
        while True:
            now = time.time()

            if now - last_hello >= HELLO_INTERVAL:
                try:
                    sock.sendto(b"HELLO", esp_addr)
                except OSError as e:
                    print(f"Can't send HELLO ({e}) - is the laptop on the ESP32 Wi-Fi?")
                last_hello = now

            if now - last_packet > 3 and not warned:
                print(
                    "No packets yet. Check: laptop joined ESP32-CAM-Stream Wi-Fi, "
                    "ESP32 serial shows 'Client connected', firewall allows Python."
                )
                warned = True

            newest_frame = None
            sock.settimeout(0.05)
            drain_start = time.time()

            while time.time() - drain_start < 0.03:
                try:
                    data, _ = sock.recvfrom(2048)
                except (socket.timeout, BlockingIOError):
                    break
                except ConnectionResetError:
                    continue

                sock.settimeout(0)

                if len(data) < HEADER or (data[0] >> 6) != 2:
                    continue

                last_packet = time.time()
                warned = False

                ts = struct.unpack_from("!I", data, 4)[0]
                offset, total = struct.unpack_from("!II", data, 12)
                payload = data[HEADER:]

                if total == 0 or total > 2_000_000 or not payload or offset + len(payload) > total:
                    continue

                f = frames.get(ts)

                if f is None:
                    f = frames[ts] = {
                        "total": total,
                        "got": 0,
                        "buf": bytearray(total),
                        "seen": set(),
                        "t": last_packet,
                    }

                if f["total"] != total or offset in f["seen"]:
                    continue

                f["seen"].add(offset)
                f["buf"][offset:offset + len(payload)] = payload
                f["got"] += len(payload)

                if f["got"] >= f["total"]:
                    done_t = f["t"]

                    for k in [k for k, v in frames.items() if v["t"] <= done_t]:
                        if k != ts:
                            dropped += 1
                        del frames[k]

                    newest_frame = f["buf"]

            now = time.time()

            for k in [k for k, v in frames.items() if now - v["t"] > FRAME_TIMEOUT]:
                del frames[k]
                dropped += 1

            if newest_frame is not None:
                img = cv2.imdecode(
                    np.frombuffer(newest_frame, np.uint8),
                    cv2.IMREAD_COLOR,
                )

                if img is None:
                    dropped += 1

                else:
                    results = model.predict(
                        source=img,
                        device=args.device,
                        conf=args.conf,
                        verbose=False,
                    )

                    display_img = results[0].plot()

                    shown += 1
                    fps_count += 1

                    # FPS CALCULATION — UNCHANGED
                    if time.time() - fps_t >= 1.0:
                        fps = fps_count / (time.time() - fps_t)
                        fps_count, fps_t = 0, time.time()

                        if args.headless:
                            print(
                                f"{fps:.1f} FPS  "
                                f"{img.shape[1]}x{img.shape[0]}  "
                                f"dropped {dropped}"
                            )

                    # imshow() on a closed window would open a NEW one,
                    # so only draw while our window still exists.
                    if not args.headless and not window_closed():
                        cv2.putText(
                            display_img,
                            f"YOLO | {fps:.1f} FPS",
                            (8, 22),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.6,
                            (0, 255, 0),
                            2,
                        )

                        cv2.imshow(WINDOW_NAME, display_img)

            if args.max_frames and shown >= args.max_frames:
                print(f"Received {shown} frames, dropped {dropped}")
                break

            if not args.headless:
                key = cv2.waitKey(1) & 0xFF

                if key == ord("q"):
                    break

                # X button pressed -> quit instead of reopening
                if window_closed():
                    break

    finally:
        sock.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()