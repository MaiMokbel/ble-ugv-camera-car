"""
Laptop receiver for the ESP32-CAM UDP stream.

  pip install opencv-python numpy
  python receiver.py

1. Connect the laptop to the Wi-Fi "ESP32-CAM-Stream" first.
2. Press  q  in the video window to quit.

Options:
  python receiver.py --esp 192.168.4.1 --port 5004
  python receiver.py --headless      (no window, just prints FPS)
"""
import argparse
import socket
import struct
import time

import cv2
import numpy as np

HEADER = 12 + 8          # RTP header + (offset, total length)
FRAME_TIMEOUT = 0.5      # drop half-received frames older than this (s)
HELLO_INTERVAL = 1.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--esp", default="192.168.4.1", help="ESP32 IP address")
    ap.add_argument("--port", type=int, default=5004, help="ESP32 UDP port")
    ap.add_argument("--local-port", type=int, default=5004, help="local UDP port to listen on")
    ap.add_argument("--headless", action="store_true", help="don't open a window")
    ap.add_argument("--max-frames", type=int, default=0, help="exit after N frames (testing)")
    args = ap.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
    sock.bind(("0.0.0.0", args.local_port))
    esp_addr = (args.esp, args.port)

    print(f"Listening on UDP {args.local_port}, sending HELLO to {esp_addr[0]}:{esp_addr[1]}")

    frames = {}           # rtp timestamp -> dict(total, got, buf, t)
    last_hello = 0.0
    last_packet = time.time()
    warned = False
    shown = 0
    fps_count, fps_t, fps = 0, time.time(), 0.0
    dropped = 0

    while True:
        now = time.time()

        # Keep telling the ESP32 we're here
        if now - last_hello >= HELLO_INTERVAL:
            try:
                sock.sendto(b"HELLO", esp_addr)
            except OSError as e:
                print(f"Can't send HELLO ({e}) - is the laptop on the ESP32 Wi-Fi?")
            last_hello = now

        if now - last_packet > 3 and not warned:
            print("No packets yet. Check: laptop joined ESP32-CAM-Stream Wi-Fi, "
                  "ESP32 serial shows 'Client connected', firewall allows Python.")
            warned = True

        # Wait briefly for the first packet, then drain only what is
        # already buffered (non-blocking) so we never stall the display.
        newest_frame = None
        sock.settimeout(0.05)
        drain_start = time.time()
        while time.time() - drain_start < 0.03:
            try:
                data, _ = sock.recvfrom(2048)
            except (socket.timeout, BlockingIOError):
                break
            except ConnectionResetError:
                # Windows raises this when a HELLO got an ICMP "port unreachable"
                continue

            sock.settimeout(0)  # from now on: only what's already waiting
            if len(data) < HEADER or (data[0] >> 6) != 2:
                continue
            last_packet = time.time()
            warned = False

            ts = struct.unpack_from("!I", data, 4)[0]
            offset, total = struct.unpack_from("!II", data, 12)
            payload = data[HEADER:]
            if total == 0 or total > 2_000_000 or offset + len(payload) > total:
                continue

            f = frames.get(ts)
            if f is None:
                f = frames[ts] = {"total": total, "got": 0, "buf": bytearray(total),
                                  "seen": set(), "t": last_packet}
            if offset in f["seen"]:
                continue
            f["seen"].add(offset)
            f["buf"][offset:offset + len(payload)] = payload
            f["got"] += len(payload)

            if f["got"] >= f["total"]:
                # Complete. Discard it and any older unfinished frames.
                done_t = f["t"]
                for k in [k for k, v in frames.items() if v["t"] <= done_t]:
                    if k != ts:
                        dropped += 1
                    del frames[k]
                newest_frame = f["buf"]

        # Expire stale partial frames (lost packets)
        for k in [k for k, v in frames.items() if now - v["t"] > FRAME_TIMEOUT]:
            del frames[k]
            dropped += 1

        # Show only the newest complete frame -> no backlog, no lag
        if newest_frame is not None:
            img = cv2.imdecode(np.frombuffer(newest_frame, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                dropped += 1
            else:
                shown += 1
                fps_count += 1
                if time.time() - fps_t >= 1.0:
                    fps = fps_count / (time.time() - fps_t)
                    fps_count, fps_t = 0, time.time()
                    if args.headless:
                        print(f"{fps:.1f} FPS  {img.shape[1]}x{img.shape[0]}  dropped {dropped}")
                if not args.headless:
                    cv2.putText(img, f"{fps:.1f} FPS", (8, 22), cv2.FONT_HERSHEY_SIMPLEX,
                                0.6, (0, 255, 0), 2)
                    cv2.imshow("ESP32-CAM", img)

        if args.max_frames and shown >= args.max_frames:
            print(f"Received {shown} frames, dropped {dropped}")
            break

        if not args.headless and (cv2.waitKey(1) & 0xFF) == ord("q"):
            break

    sock.close()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
