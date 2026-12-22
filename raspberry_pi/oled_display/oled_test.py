from time import sleep
from luma.core.interface.serial import i2c
from luma.oled.device import sh1106
from luma.core.render import canvas

serial = i2c(port=1, address=0x3C)
device = sh1106(serial)

with canvas(device) as draw:
    draw.text((10, 10), "PLATO READY", fill="white")

sleep(10)
