import re
import threading
from collections import Counter
from time import sleep
import cv2
import pytesseract
from gpiozero import DigitalInputDevice, LED
from luma.core.interface.serial import i2c
from luma.core.render import canvas
from luma.oled.device import sh1106
from picamera2 import Picamera2

from api_client import send_gate_entry, send_gate_exit, send_slot_status

sensor1 = DigitalInputDevice(17, pull_up=False)
sensor2 = DigitalInputDevice(27, pull_up=False)

green1 = LED(22)
red1 = LED(23)

green2 = LED(24)
red2 = LED(25)

serial = i2c(port=1, address=0x3C)
device = sh1106(serial)

cam_s1 = Picamera2(camera_num=0)
cam_s1.configure(cam_s1.create_still_configuration(main={"size": (1280, 720)}))
cam_s1.start()

cam_s2 = Picamera2(camera_num=1)
cam_s2.configure(cam_s2.create_still_configuration(main={"size": (1280, 720)}))
cam_s2.start()

sleep(2.0)

cam_lock = threading.Lock()
active_plates = {"S1": None, "S2": None}
slot_states = {"S1": "FREE", "S2": "FREE"}


def read_single_frame(frame) -> str:
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    _, mask = cv2.threshold(blur, 145, 255, cv2.THRESH_BINARY)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best_box = None
    max_area = 0

    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        area = w * h
        aspect = w / float(h) if h > 0 else 0
        if area > 12000 and 1.2 <= aspect <= 6.5 and area > max_area:
            max_area = area
            best_box = (x, y, w, h)

    if best_box is None:
        return ""

    x, y, w, h = best_box
    pad_x, pad_y = int(w * 0.05), int(h * 0.08)
    roi = gray[max(0, y + pad_y):min(gray.shape[0], y + h - pad_y),
               max(0, x + pad_x):min(gray.shape[1], x + w - pad_x)]

    roi = cv2.resize(roi, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    _, thresh = cv2.threshold(roi, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    config = "--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    raw = pytesseract.image_to_string(thresh, config=config).strip()
    return re.sub(r"[^A-Z0-9]", "", raw.upper())


def capture_plate_with_voting(cam: Picamera2, slot_code: str) -> str:
    sleep(1.5)
    readings = []
    with cam_lock:
        for i in range(8):
            frame = cam.capture_array()
            clean = read_single_frame(frame)
            print(f"[{slot_code} ANPR - {i+1}/8] {clean if clean else '---'}")
            if 5 <= len(clean) <= 8:
                readings.append(clean)
            sleep(0.3)

    if not readings:
        print(f"[{slot_code} ANPR] No valid plate detected")
        return ""

    six_seven = [r for r in readings if 6 <= len(r) <= 7]
    pool = six_seven if six_seven else readings
    best_plate, count = Counter(pool).most_common(1)[0]
    print(f"[{slot_code} ANPR] Detected Plate: {best_plate} ({count}/{len(pool)} frames)")
    return best_plate


def render_oled():
    s1_txt = f"S1: {slot_states['S1']}"
    if active_plates["S1"]:
        s1_txt = f"S1: {active_plates['S1']}"

    s2_txt = f"S2: {slot_states['S2']}"
    if active_plates["S2"]:
        s2_txt = f"S2: {active_plates['S2']}"

    with canvas(device) as draw:
        draw.text((4, 4), "PLATO SMART PARKING", fill="white")
        draw.text((4, 24), s1_txt, fill="white")
        draw.text((4, 42), s2_txt, fill="white")


def handle_slot_occupied(slot_code: str, cam: Picamera2):
    plate = capture_plate_with_voting(cam, slot_code)
    if plate:
        active_plates[slot_code] = plate
        render_oled()
        ok = send_gate_entry(plate, slot_code)
        if not ok:
            send_slot_status(slot_code, "BUSY")
    else:
        active_plates[slot_code] = None
        send_slot_status(slot_code, "BUSY")


def handle_slot_freed(slot_code: str):
    plate = active_plates[slot_code]
    active_plates[slot_code] = None
    render_oled()
    if plate:
        ok = send_gate_exit(plate)
        if not ok:
            send_slot_status(slot_code, "FREE")
    else:
        send_slot_status(slot_code, "FREE")


def update_slot(sensor, green_led, red_led, active_low=True):
    occupied = (sensor.value == 0) if active_low else (sensor.value == 1)
    if occupied:
        green_led.off()
        red_led.on()
        return "OCCUPIED"
    red_led.off()
    green_led.on()
    return "FREE"


last_s1 = None
last_s2 = None

try:
    while True:
        s1_status = update_slot(sensor1, green1, red1, active_low=True)
        s2_status = update_slot(sensor2, green2, red2, active_low=True)

        slot_states["S1"] = "BUSY" if s1_status == "OCCUPIED" else "FREE"
        slot_states["S2"] = "BUSY" if s2_status == "OCCUPIED" else "FREE"

        if s1_status != last_s1 or s2_status != last_s2:
            render_oled()
            print(f"Slot 1: {s1_status} | Slot 2: {s2_status}")

        if s1_status != last_s1:
            last_s1 = s1_status
            if s1_status == "OCCUPIED":
                threading.Thread(target=handle_slot_occupied, args=("S1", cam_s1), daemon=True).start()
            else:
                threading.Thread(target=handle_slot_freed, args=("S1",), daemon=True).start()

        if s2_status != last_s2:
            last_s2 = s2_status
            if s2_status == "OCCUPIED":
                threading.Thread(target=handle_slot_occupied, args=("S2", cam_s2), daemon=True).start()
            else:
                threading.Thread(target=handle_slot_freed, args=("S2",), daemon=True).start()

        sleep(0.3)

except KeyboardInterrupt:
    green1.off()
    red1.off()
    green2.off()
    red2.off()
    device.clear()
    cam_s1.stop()
    cam_s1.close()
    cam_s2.stop()
    cam_s2.close()
    print("\nStopped cleanly.")
