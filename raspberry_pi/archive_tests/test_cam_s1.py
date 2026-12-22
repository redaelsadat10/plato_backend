import re
from collections import Counter
from time import sleep
import cv2
import pytesseract
from picamera2 import Picamera2


def find_and_read_plate(frame) -> tuple[str, str]:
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
        return "", "NO_WHITE_BOX"

    x, y, w, h = best_box
    pad_x, pad_y = int(w * 0.05), int(h * 0.08)
    roi = gray[max(0, y + pad_y):min(gray.shape[0], y + h - pad_y),
               max(0, x + pad_x):min(gray.shape[1], x + w - pad_x)]

    roi = cv2.resize(roi, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    _, thresh = cv2.threshold(roi, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    config = "--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    raw = pytesseract.image_to_string(thresh, config=config).strip()
    clean = re.sub(r"[^A-Z0-9]", "", raw.upper())
    return clean, raw.replace("\n", " ")


picam2 = Picamera2(camera_num=0)
picam2.configure(picam2.create_still_configuration(main={"size": (1280, 720)}))
picam2.start()
sleep(2.0)

valid_readings = []
try:
    for i in range(10):
        frame = picam2.capture_array()
        clean, raw = find_and_read_plate(frame)
        print(f"[S1 - {i+1}/10] Clean: {clean if clean else '---'}  |  Raw: {raw}")
        if len(clean) >= 5:
            valid_readings.append(clean)
        sleep(0.8)
finally:
    picam2.stop()
    picam2.close()

print("====================================")
if valid_readings:
    best, count = Counter(valid_readings).most_common(1)[0]
    print(f"FINAL S1 PLATE: {best} ({count}/{len(valid_readings)} valid frames)")
else:
    print("FINAL S1 PLATE: NO VALID PLATE DETECTED")
print("====================================")
