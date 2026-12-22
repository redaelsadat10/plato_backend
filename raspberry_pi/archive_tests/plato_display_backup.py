import threading
from time import sleep
from gpiozero import DigitalInputDevice, LED
from luma.core.interface.serial import i2c
from luma.oled.device import sh1106
from luma.core.render import canvas

from api_client import send_slot_status

sensor1 = DigitalInputDevice(17, pull_up=False)
sensor2 = DigitalInputDevice(27, pull_up=False)

green1 = LED(22)
red1 = LED(23)

green2 = LED(24)
red2 = LED(25)

serial = i2c(port=1, address=0x3C)
device = sh1106(serial)


def to_api_status(raw_status: str) -> str:
    return "BUSY" if raw_status == "OCCUPIED" else "FREE"


def send_status_async(slot_id: int, raw_status: str) -> None:
    api_status = to_api_status(raw_status)
    threading.Thread(
        target=send_slot_status,
        args=(slot_id, api_status),
        daemon=True,
    ).start()


def is_occupied(sensor, active_low=False):
    if active_low:
        return sensor.value == 0
    return sensor.value == 1


def update_slot(sensor, green_led, red_led, active_low=False):
    if is_occupied(sensor, active_low=active_low):
        green_led.off()
        red_led.on()
        return "OCCUPIED"
    else:
        red_led.off()
        green_led.on()
        return "FREE"


def render_oled(s1_status, s2_status):
    with canvas(device) as draw:
        draw.text((4, 4), "PLATO SMART PARKING", fill="white")
        draw.text((4, 24), f"Slot 1: {s1_status}", fill="white")
        draw.text((4, 42), f"Slot 2: {s2_status}", fill="white")


last_s1 = None
last_s2 = None

try:
    while True:
        s1_status = update_slot(sensor1, green1, red1, active_low=True)
        s2_status = update_slot(sensor2, green2, red2, active_low=True)

        if s1_status != last_s1 or s2_status != last_s2:
            render_oled(s1_status, s2_status)
            print(f"Slot 1: {s1_status} | Slot 2: {s2_status}")

        if s1_status != last_s1:
            send_status_async(1, s1_status)
            last_s1 = s1_status

        if s2_status != last_s2:
            send_status_async(2, s2_status)
            last_s2 = s2_status

        sleep(0.3)

except KeyboardInterrupt:
    green1.off()
    red1.off()
    green2.off()
    red2.off()
    device.clear()
    print("\nStopped cleanly.")