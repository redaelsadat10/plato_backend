import re
from collections import Counter
from time import sleep
import cv2
import pytesseract
from picamera2 import Picamera2


def extract_plate(img) -> str:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.bilateralFilter(gray, 11, 17, 17)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    config = "--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    raw = pytesseract.image_to_string(thresh, config=config)
    cleaned = re.sub(r"[^A-Z0-9]", "", raw.upper())

    match = re.search(r"[A-Z]{2,4}[0-9]{3,4}", cleaned)
    return match.group(0) if match else ""


def scan_slot_camera(cam_idx: int, slot_code: str, attempts: int = 6) -> str:
    print(f"\n--- Testing Camera {cam_idx} ({slot_code}) ---")
    picam2 = Picamera2(camera_num=cam_idx)
    picam2.configure(picam2.create_still_configuration(main={"size": (1280, 720)}))
    picam2.start()
    sleep(1.5)

    readings = []
    try:
        for i in range(attempts):
            frame = picam2.capture_array()
            frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            plate = extract_plate(frame_bgr)
            print(f"[{slot_code} - {i+1}/{attempts}] Read: {plate if plate else '---'}")
            if plate:
                readings.append(plate)
            sleep(0.6)
    finally:
        picam2.stop()
        picam2.close()

    if not readings:
        return "NO PLATE DETECTED"

    best_plate, count = Counter(readings).most_common(1)[0]
    return f"{best_plate} (confirmed {count}/{attempts})"


print("=== PLATO DUAL CAMERA ANPR TEST ===")
res_s1 = scan_slot_camera(0, "S1")
print(f"\n>>> FINAL S1 RESULT: {res_s1}")

input("\nMove the plate/paper to Camera 1 (S2) and press ENTER...")

res_s2 = scan_slot_camera(1, "S2")
print(f"\n>>> FINAL S2 RESULT: {res_s2}")
print("\n===================================")
