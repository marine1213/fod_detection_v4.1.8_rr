#!/usr/bin/env python3
# tools/test_gps.py - Simple GPS tester
import sys
import os
import time
import argparse

# Add parent directory to path so we can import modules
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

try:
    from modules.gps_manager import GPSManager
except ImportError:
    print("Error: Cannot import GPSManager. Make sure you're running from the project root.")
    sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description='Test GPS functionality')
    parser.add_argument('--port', '-p', type=str, default='/dev/ttyUSB2',
                        help='Serial port (default: /dev/ttyUSB2)')
    parser.add_argument('--baudrate', '-b', type=int, default=115200,
                        help='Baudrate (default: 115200)')
    parser.add_argument('--debug', '-d', action='store_true',
                        help='Enable debug mode')
    parser.add_argument('--timeout', '-t', type=int, default=60,
                        help='Timeout in seconds (default: 60)')
    args = parser.parse_args()

    print(f"Testing GPS on {args.port} at {args.baudrate} baud")
    print(f"Debug mode: {'Enabled' if args.debug else 'Disabled'}")

    # Create GPS manager
    gps = GPSManager(port=args.port, baudrate=args.baudrate, debug=args.debug)

    # Check for initialization errors
    if gps.connection_error:
        print(f"Error: {gps.connection_error}")
        print("\nTroubleshooting tips:")
        print("1. Check if the device exists: ls -l /dev/ttyUSB*")
        print("2. Check permissions: sudo chmod 666 /dev/ttyUSB2")
        print("3. Try running with sudo for testing")
        print("4. Use 'sudo usermod -a -G dialout $USER' and reboot")
        return 1

    print("GPS manager initialized successfully")
    print("Waiting for GPS fix... (press Ctrl+C to exit)")

    try:
        start_time = time.time()
        while (time.time() - start_time) < args.timeout:
            # Get GPS status
            status = gps.get_status()
            location = gps.get_location_dict()

            print("\n--- GPS Status ---")
            print(f"Connection: {status['connection']}")
            print(f"Has Fix: {gps.has_valid_location()}")

            if gps.has_valid_location():
                print(f"Latitude: {location['latitude']:.6f}")
                print(f"Longitude: {location['longitude']:.6f}")
                print(f"Altitude: {location['altitude']:.1f} m")
                print(f"Speed: {location['speed']:.1f} km/h")
                print(f"Timestamp: {location['timestamp']}")

                # Format for Google Maps
                print(
                    f"\nGoogle Maps URL: https://maps.google.com/?q={location['latitude']:.6f},{location['longitude']:.6f}")

                # Exit on successful fix if not in debug mode
                if not args.debug:
                    print("\nGPS fix obtained successfully!")
                    return 0
            else:
                print(f"Waiting for GPS fix... ({int(time.time() - start_time)}s elapsed)")

            # In debug mode, show last command and response
            if args.debug:
                print(f"\nLast Command: {status['last_command']}")
                print(f"Last Response: {status['last_response']}")

            # Wait for next update
            time.sleep(5)

        print(f"\nTimeout after {args.timeout} seconds without GPS fix.")
        print("Possible issues:")
        print("1. Poor GPS signal - move to an area with clear sky view")
        print("2. GPS antenna not connected properly")
        print("3. Module not fully initialized - try again")
        return 1

    except KeyboardInterrupt:
        print("\nTest interrupted by user")
        return 0
    finally:
        # Clean up
        gps.stop_updates()
        print("GPS test completed")


if __name__ == "__main__":
    sys.exit(main())