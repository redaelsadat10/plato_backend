import re
from time import sleep
import cv2
import pytesseract
from picamera2 import Picamera2


def read_plate_from_frame(img) -> tuple[str, str]:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.bilateralFilter(gray, 11, 17, 17)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    config = "--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    raw = pytesseract.image_to_string(thresh, config=config).strip()
    cleaned = re.sub(r"[^A-Z0-9]", "", raw.upper())
    return cleaned, raw.replace("\n", " ")


picam2 = Picamera2(camera_num=0)
picam2.configure(picam2.create_still_configuration(main={"size": (1280, 720)}))
picam2.start()
sleep(1.5)

try:
    for i in range(15):
        frame = picam2.capture_array()
        frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        plate, raw = read_plate_from_frame(frame_bgr)
        print(f"[{i+1}/15] Plate: {plate if plate else '---'}  |  Raw: {raw}")
        sleep(1.0)
finally:
    picam2.stop()
    picam2.close()
