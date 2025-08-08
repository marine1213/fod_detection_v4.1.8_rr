#!/usr/bin/env python3
# tools/gps_diagnostic.py - Standalone GPS diagnostic tool
import sys
import os
import time
import argparse
import logging
import serial

# Add parent directory to path so we can import modules
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('GPS-Diagnostic')


def check_port_exists(port):
    """Check if the specified port exists"""
    if os.path.exists(port):
        logger.info(f"✅ Port {port} exists")
        return True
    else:
        logger.error(f"❌ Port {port} does not exist")
        return False


def check_port_permissions(port):
    """Check if we have read/write permissions for the port"""
    if os.access(port, os.R_OK | os.W_OK):
        logger.info(f"✅ We have read/write permissions for {port}")
        return True
    else:
        logger.error(f"❌ No permission to access {port}")
        logger.info("Consider running: sudo chmod 666 " + port)
        logger.info("Or: sudo usermod -a -G dialout $USER")
        return False


def test_serial_connection(port, baudrate):
    """Test opening the serial port"""
    try:
        ser = serial.Serial(port, baudrate, timeout=1)
        logger.info(f"✅ Successfully opened {port} at {baudrate} baud")
        return ser
    except Exception as e:
        logger.error(f"❌ Failed to open {port}: {e}")
        return None


def test_at_command(ser):
    """Test basic AT command"""
    try:
        ser.reset_input_buffer()
        logger.info("Sending AT command...")
        ser.write(b'AT\r\n')
        time.sleep(0.5)
        response = ser.read(ser.in_waiting)
        if b'OK' in response:
            logger.info(f"✅ Module responded to AT command: {response}")
            return True
        else:
            logger.error(f"❌ Module did not respond properly to AT command: {response}")
            return False
    except Exception as e:
        logger.error(f"❌ Error testing AT command: {e}")
        return False


def test_gps_status(ser):
    """Check GPS status"""
    try:
        ser.reset_input_buffer()
        logger.info("Checking GPS status...")
        ser.write(b'AT+CGPS?\r\n')
        time.sleep(1)
        response = ser.read(ser.in_waiting)
        logger.info(f"GPS status: {response}")

        if b'+CGPS: 1' in response:
            logger.info("✅ GPS is turned ON")
            return True
        elif b'+CGPS: 0' in response:
            logger.info("⚠️ GPS is turned OFF, turning it ON...")
            ser.write(b'AT+CGPS=1\r\n')
            time.sleep(1)
            response = ser.read(ser.in_waiting)
            if b'OK' in response:
                logger.info("✅ GPS successfully turned ON")
                return True
            else:
                logger.error(f"❌ Failed to turn GPS ON: {response}")
                return False
        else:
            logger.warning(f"⚠️ Unknown GPS status: {response}")
            return False
    except Exception as e:
        logger.error(f"❌ Error checking GPS status: {e}")
        return False


def get_gps_info(ser, timeout=60):
    """Get GPS information with timeout"""
    try:
        logger.info(f"Waiting for GPS fix (timeout: {timeout}s)...")
        start_time = time.time()

        while (time.time() - start_time) < timeout:
            ser.reset_input_buffer()
            ser.write(b'AT+CGPSINFO\r\n')
            time.sleep(1)
            response = ser.read(ser.in_waiting)
            response_str = response.decode('utf-8', errors='ignore')

            # Check if we have coordinates
            if '+CGPSINFO:' in response_str:
                parts = response_str.split('+CGPSINFO:')[1].strip().split(',')
                if len(parts) >= 4 and parts[0].strip() != '':
                    # We have valid data
                    lat = parts[0].strip()
                    lat_dir = parts[1].strip()
                    lon = parts[2].strip()
                    lon_dir = parts[3].strip()

                    # Check if it's all zeros (no fix)
                    if lat == '0.000000' and lon == '0.000000':
                        logger.info(f"⏳ Waiting for GPS fix... ({int(time.time() - start_time)}s elapsed)")
                    else:
                        logger.info(f"✅ GPS fix obtained: {lat} {lat_dir}, {lon} {lon_dir}")
                        logger.info(f"Full response: {response_str}")
                        return True

            # Wait before next check
            time.sleep(5)

        logger.error(f"❌ Timeout waiting for GPS fix after {timeout}s")
        return False

    except Exception as e:
        logger.error(f"❌ Error getting GPS info: {e}")
        return False


def test_enable_gps(ser):
    """Test enabling GPS"""
    try:
        logger.info("Resetting GPS module...")
        ser.write(b'AT+CGPS=0\r\n')  # Turn off GPS first
        time.sleep(1)
        ser.read(ser.in_waiting)  # Clear buffer

        logger.info("Enabling GPS...")
        ser.write(b'AT+CGPS=1,1\r\n')  # Turn on GPS with AGPS support
        time.sleep(1)
        response = ser.read(ser.in_waiting)

        if b'OK' in response:
            logger.info("✅ Successfully enabled GPS")
            return True
        else:
            logger.error(f"❌ Failed to enable GPS: {response}")
            return False
    except Exception as e:
        logger.error(f"❌ Error enabling GPS: {e}")
        return False


def main():
    """Main function"""
    parser = argparse.ArgumentParser(description='GPS Diagnostic Tool for SIM7600G-H')
    parser.add_argument('--port', '-p', type=str, default='/dev/ttyUSB2',
                        help='Serial port for GPS module (default: /dev/ttyUSB2)')
    parser.add_argument('--baudrate', '-b', type=int, default=115200,
                        help='Baudrate for serial communication (default: 115200)')
    parser.add_argument('--timeout', '-t', type=int, default=60,
                        help='Timeout in seconds for waiting for GPS fix (default: 60)')
    args = parser.parse_args()

    logger.info(f"GPS Diagnostic Tool for SIM7600G-H")
    logger.info(f"Port: {args.port}, Baudrate: {args.baudrate}")

    # Step 1: Check if port exists
    if not check_port_exists(args.port):
        sys.exit(1)

    # Step 2: Check port permissions
    if not check_port_permissions(args.port):
        logger.warning("Continuing despite permission issues...")

    # Step 3: Test serial connection
    ser = test_serial_connection(args.port, args.baudrate)
    if not ser:
        sys.exit(1)

    try:
        # Step 4: Test basic AT command
        if not test_at_command(ser):
            logger.error("AT command test failed, aborting")
            sys.exit(1)

        # Step 5: Check GPS module status
        test_gps_status(ser)

        # Step 6: Test enabling GPS
        test_enable_gps(ser)

        # Step 7: Get GPS information (with timeout)
        get_gps_info(ser, args.timeout)

    finally:
        # Always close the serial port
        if ser:
            ser.close()
            logger.info("Serial port closed")


if __name__ == "__main__":
    main()