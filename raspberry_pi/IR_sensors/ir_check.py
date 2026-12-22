from time import sleep
from gpiozero import DigitalInputDevice

sensor = DigitalInputDevice(17, pull_up=False)

while True:
    print("IR Sensor reading:", sensor.value)
    sleep(0.5)
