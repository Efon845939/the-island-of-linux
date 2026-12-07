#!/usr/bin/env python3
import time, subprocess, sys, os

def get_led_state():
    try:
        with open("/sys/class/leds/input3::capslock/brightness") as f:
            return f.read().strip()
    except:
        pass
    # Alternatif kbd sysfs
    try:
        import glob
        files = glob.glob("/sys/class/leds/*capslock*/brightness")
        if files:
            with open(files[0]) as f:
                return f.read().strip()
    except:
        pass
    return "0"

def main():
    prev_state = get_led_state()
    while True:
        time.sleep(0.1)
        cur_state = get_led_state()
        if cur_state != prev_state:
            prev_state = cur_state
            if cur_state == "1":
                subprocess.run(["qdbus-qt6", "org.kde.plasmashell", "/org/kde/osdService", "org.kde.osdService.showText", "keyboard-caps-lock", "Caps Lock · AÇIK"])
            else:
                subprocess.run(["qdbus-qt6", "org.kde.plasmashell", "/org/kde/osdService", "org.kde.osdService.showText", "keyboard-caps-lock", "Caps Lock · KAPALI"])

if __name__ == "__main__":
    main()
