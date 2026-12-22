from time import sleep
from picamera2 import Picamera2
import pytesseract

print("Tesseract version:", pytesseract.get_tesseract_version())

for cam_idx, slot in [(0, "S1"), (1, "S2")]:
    print(f"Testing Camera {cam_idx} ({slot})...")
    picam2 = Picamera2(camera_num=cam_idx)
    config = picam2.create_still_configuration(main={"size": (1280, 720)})
    picam2.configure(config)
    picam2.start()
    sleep(1.5)
    filename = f"test_{slot}.jpg"
    picam2.capture_file(filename)
    picam2.stop()
    picam2.close()
    print(f"[OK] Saved {filename}")
