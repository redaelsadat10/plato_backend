from time import sleep
from gpiozero import LED

green1 = LED(22)
red1 = LED(23)
green2 = LED(24)
red2 = LED(25)

leds = [green1, red1, green2, red2]

try:
    while True:
        for led in leds:
            led.on()
            sleep(0.5)
            led.off()
except KeyboardInterrupt:
    for led in leds:
        led.off()
