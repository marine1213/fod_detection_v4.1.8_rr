#!/bin/bash
# This script sets up the necessary permissions for the SIM7600G-H module

# Check if running as root
if [ "$EUID" -ne 0 ]; then
  echo "Please run as root (sudo)"
  exit 1
fi

# Create a udev rule for the SIM7600G-H module
echo 'KERNEL=="ttyUSB[0-9]*", ATTRS{idVendor}=="1e0e", ATTRS{idProduct}=="9001", MODE="0666", GROUP="dialout"' > /etc/udev/rules.d/99-sim7600.rules

# Alternative generic rule if the above doesn't work
echo 'KERNEL=="ttyUSB[0-9]*", MODE="0666", GROUP="dialout"' > /etc/udev/rules.d/99-usb-serial.rules

# Add current user to dialout group
USER_NAME=$(logname)
usermod -a -G dialout $USER_NAME
echo "Added user $USER_NAME to dialout group"

# Reload udev rules
udevadm control --reload-rules
udevadm trigger

echo "Permissions set up complete. You may need to reboot for all changes to take effect."
echo "After reboot, verify with: ls -l /dev/ttyUSB*"