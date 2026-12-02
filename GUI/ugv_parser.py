"""
Parses the lines the Arduino sends over Bluetooth.

Works with both car sketches:

  sketch_nov29a (main car code), one line per second:
      T:25.3C L:612 D:48.2cm A:120,-340,16200 G:-15,8,3
      T:25.3C L:612 D:--cm MPU:none BLOCKED

  ugv_test_1 (stage-1 test code), two lines per second:
      T=25.3C L=612 D=48.2cm M=FWD(A)
      ACC 0.01 -0.02 0.98

Each field is read on its own, so a line may update only some readings.
Everything that is not a sensor line is an event ("Forward", "OBSTACLE ...", ...).
"""
import re

ACCEL_LSB_PER_G = 16384.0      # MPU6050 default range +-2 g
GYRO_LSB_PER_DPS = 131.0       # MPU6050 default range +-250 deg/s

_NUM = r"(-?\d+(?:\.\d+)?)"
_T = re.compile(r"\bT\s*[:=]\s*" + _NUM + r"\s*C\b", re.I)
_L = re.compile(r"\bL\s*[:=]\s*(\d+)", re.I)
_D = re.compile(r"\bD\s*[:=]\s*(--|" + _NUM[1:-1] + r")\s*cm", re.I)
_A_RAW = re.compile(r"\bA\s*:\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)")
_G_RAW = re.compile(r"\bG\s*:\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)")
_ACC_G = re.compile(r"^\s*ACC\s+" + _NUM + r"\s+" + _NUM + r"\s+" + _NUM, re.I)


def parse_sensor_line(line: str):
    """Return a dict with the readings found in this line, or None if it has none.

    Possible keys: temp, light, dist (None = nothing in range), accel_g (x,y,z in g),
    gyro_dps (x,y,z in deg/s), mpu ("ok"/"missing"/"error"), blocked (bool),
    main (True for the line that carries T/L/D).
    """
    r = {}

    m = _ACC_G.search(line)
    if m:
        r["accel_g"] = tuple(float(v) for v in m.groups())
        r["mpu"] = "ok"
        return r

    t = _T.search(line)
    if not t:
        return None
    r["main"] = True
    r["temp"] = float(t.group(1))

    m = _L.search(line)
    if m:
        r["light"] = int(m.group(1))
    m = _D.search(line)
    if m:
        r["dist"] = None if m.group(1) == "--" else float(m.group(1))

    a, g = _A_RAW.search(line), _G_RAW.search(line)
    if a:
        r["accel_g"] = tuple(int(v) / ACCEL_LSB_PER_G for v in a.groups())
        r["mpu"] = "ok"
    if g:
        r["gyro_dps"] = tuple(int(v) / GYRO_LSB_PER_DPS for v in g.groups())
    up = line.upper()
    if "MPU:NONE" in up:
        r["mpu"] = "missing"
    elif "MPU:ERR" in up:
        r["mpu"] = "error"
    r["blocked"] = "BLOCKED" in up
    return r


def classify_event(line: str):
    """Return (kind, text) for an event line. kind: info / move / warn / error / speed / ready / ok."""
    up = line.upper()
    if up.startswith("UGV READY") or up.startswith("UGV TEST START"):
        return "ready", line
    if "NOT FOUND" in up or "NO RESPONSE" in up or "FAILED" in up:
        return "error", line
    if up.startswith("OBSTACLE"):
        return "warn", line
    if up.startswith("PATH CLEAR") or up.startswith("MPU6050: OK"):
        return "ok", line
    if up.startswith("SPEED"):
        return "speed", line
    if line in ("Forward", "Backward", "Turn left", "Turn right", "Stop"):
        return "move", line
    m = re.match(r"CMD \w -> (\w+)", line)
    if m:
        names = {"FWD": "Forward", "BACK": "Backward", "LEFT": "Turn left", "RIGHT": "Turn right", "STOP": "Stop"}
        return "move", names.get(m.group(1), line)
    return "info", line
