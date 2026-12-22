from gpiozero import DigitalInputDevice
from time import sleep

ir = DigitalInputDevice(17)

while True:
    print("IR Sensor:", ir.value)
    sleep(1)
