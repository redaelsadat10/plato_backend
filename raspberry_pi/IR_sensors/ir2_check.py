from time import sleep
from gpiozero import DigitalInputDevice

sensor2 = DigitalInputDevice(27, pull_up=False)

while True:
    print("Sensor 2 reading:", sensor2.value)
    sleep(0.5)
