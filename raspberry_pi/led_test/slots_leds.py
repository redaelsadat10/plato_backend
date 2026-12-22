from time import sleep
from gpiozero import DigitalInputDevice, LED

sensor1 = DigitalInputDevice(17, pull_up=False)
sensor2 = DigitalInputDevice(27, pull_up=False)

green1 = LED(22)
red1 = LED(23)

green2 = LED(24)
red2 = LED(25)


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


try:
    while True:
        s1_status = update_slot(sensor1, green1, red1, active_low=True)
        s2_status = update_slot(sensor2, green2, red2, active_low=True)

        print(f"Slot 1: {s1_status} | Slot 2: {s2_status}")
        sleep(0.3)

except KeyboardInterrupt:
    green1.off()
    red1.off()
    green2.off()
    red2.off()
    print("\nStopped cleanly.")
