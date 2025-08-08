# modules/gps_manager.py - Improved with better error handling and debug
import serial
import time
import re
import threading
import logging
import os
from datetime import datetime
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger('GPSManager')


class GPSManager:
    """Class for managing GPS communication with the SIM7600G-H 4G module"""

    def __init__(self, port="/dev/ttyUSB2", baudrate=115200, update_interval=5, debug=False):
        self.port = port
        self.baudrate = baudrate
        self.update_interval = update_interval  # seconds
        self.debug = debug

        # GPS data
        self.latitude = None
        self.longitude = None
        self.altitude = None
        self.speed = None
        self.last_update_time = None
        self.location_name = "Unknown"

        # Thread control
        self.running = False
        self.lock = threading.Lock()
        self.thread = None
        self.serial = None

        # Status tracking
        self.connection_status = "Not Connected"
        self.connection_error = None
        self.last_command = None
        self.last_response = None

        # Try to initialize the GPS
        logger.info(f"Initializing GPS Manager with port {port}, baudrate {baudrate}")

        # First check if the port exists
        if not os.path.exists(port):
            self.connection_error = f"Port {port} does not exist"
            logger.error(self.connection_error)
            return

        # Check port permissions
        try:
            if not os.access(port, os.R_OK | os.W_OK):
                self.connection_error = f"No permission to access {port}. Run setup_permissions.sh script."
                logger.error(self.connection_error)
                return
        except Exception as e:
            self.connection_error = f"Error checking port permissions: {e}"
            logger.error(self.connection_error)
	print("init gps")
        # Initialize the GPS
        self.initialize()

    def initialize(self):
        """Initialize the GPS module with more robust handling"""
        try:
            logger.info(f"Opening serial port {self.port}")
            try:
                self.serial = serial.Serial(
                    port=self.port,
                    baudrate=self.baudrate,
                    bytesize=serial.EIGHTBITS,
                    parity=serial.PARITY_NONE,
                    stopbits=serial.STOPBITS_ONE,
                    timeout=1,
                    write_timeout=1
                )
            except serial.SerialException as e:
                self.connection_error = f"Serial port error: {e}"
                logger.error(self.connection_error)
                return False

            # Clear any pending data
            if self.serial.in_waiting:
                self.serial.reset_input_buffer()

            # Basic communication test with AT
            response = self._send_command("AT", timeout=2)
            if not response or "OK" not in response:
                self.connection_error = f"No response to AT command: {response}"
                logger.error(self.connection_error)
                self._close_port()
                return False

            # Initialize module step by step with error checking
            # 1. Check if module is responsive
            logger.info("Testing module communication")
            response = self._send_command("AT", timeout=1)
            if "OK" not in response:
                self.connection_error = "Module not responding properly to AT command"
                logger.error(self.connection_error)
                self._close_port()
                return False

            # 2. Get firmware version
            logger.info("Getting module information")
            firmware = self._send_command("ATI", timeout=1)
            logger.info(f"Module info: {firmware.strip() if firmware else 'Unknown'}")

            # 3. Check GPS status first
            logger.info("Checking GPS status")
            gps_status = self._send_command("AT+CGPS?", timeout=1)
            logger.info(f"GPS status: {gps_status.strip() if gps_status else 'Unknown'}")

            # 4. Turn off GPS first (to ensure clean start)
            logger.info("Turning off GPS to reset")
            self._send_command("AT+CGPS=0", timeout=2)
            time.sleep(1)

            # 5. Set GPS mode and turn on
            logger.info("Setting GPS parameters and turning on")
            self._send_command("AT+CGPSINFOCFG=1,31", timeout=1)  # Configure NMEA sentences
            response = self._send_command("AT+CGPS=1,1", timeout=3)  # Turn on GPS with AGPS support

            if "OK" not in response:
                self.connection_error = f"Failed to start GPS: {response}"
                logger.error(self.connection_error)
                self._close_port()
                return False

            logger.info("GPS module initialization successful")
            self.connection_status = "Connected"

            # Start the update thread
            self.start_updates()
            return True

        except Exception as e:
            self.connection_error = f"GPS initialization error: {e}"
            logger.error(f"GPS initialization error: {e}", exc_info=True)
            self._close_port()
            return False

    def _close_port(self):
        """Safely close the serial port"""
        if self.serial and self.serial.is_open:
            try:
                self.serial.close()
            except:
                pass
        self.serial = None

    def _send_command(self, command, timeout=1, retry=1):
        """Send an AT command to the module and get response with timeout and retry"""
        self.last_command = command

        if not self.serial or not self.serial.is_open:
            self.last_response = "ERROR: Serial port not open"
            return self.last_response

        for attempt in range(retry + 1):
            try:
                # Clear any pending data
                if self.serial.in_waiting:
                    self.serial.reset_input_buffer()

                # Send the command
                cmd_bytes = command.encode() + b'\r\n'
                if self.debug:
                    logger.debug(f"Sending: {command}")
                self.serial.write(cmd_bytes)

                # Wait for response with timeout
                response = b''
                start_time = time.time()

                while (time.time() - start_time) < timeout:
                    if self.serial.in_waiting:
                        chunk = self.serial.read(self.serial.in_waiting)
                        response += chunk

                        # If response seems complete, break
                        if b'OK' in response or b'ERROR' in response:
                            break

                    time.sleep(0.1)

                # Decode response
                self.last_response = response.decode('utf-8', errors='ignore')
                if self.debug:
                    logger.debug(f"Response: {self.last_response}")

                # If no response and we have retries left, try again
                if not self.last_response and attempt < retry:
                    logger.warning(f"No response to '{command}', retrying ({attempt + 1}/{retry})")
                    time.sleep(0.5)
                    continue

                return self.last_response

            except Exception as e:
                logger.error(f"Error sending command '{command}': {e}")
                self.last_response = f"ERROR: {str(e)}"

                # If still have retries, try again
                if attempt < retry:
                    logger.warning(f"Command error, retrying ({attempt + 1}/{retry})")
                    time.sleep(0.5)
                    continue

                return self.last_response

        return self.last_response

    def _parse_gps_data(self, gps_data):
        """Parse GPS data from SIM7600G-H module"""
        # First log raw data for debugging
        if self.debug:
            logger.debug(f"Parsing GPS data: {gps_data}")

        if not gps_data:
            return False

        try:
            # Pattern for +CGPSINFO response
            pattern = r'\+CGPSINFO:\s+([\d\.]+),(N|S),([\d\.]+),(E|W),(\d+),(\d+\.\d+),(\d+\.\d+),(\d+\.\d+)'
            match = re.search(pattern, gps_data)

            if match:
                # Extract coordinates
                lat_str, lat_dir, lon_str, lon_dir, date, time_str, alt_str, speed_str = match.groups()

                # Check if coordinates are valid (all zeros means no fix)
                if lat_str == "0.000000" and lon_str == "0.000000":
                    logger.warning("GPS reports 0,0 coordinates (no fix)")
                    return False

                # Convert to decimal degrees
                try:
                    # First handle special case of "0.000000"
                    if float(lat_str) == 0 and float(lon_str) == 0:
                        logger.warning("GPS coordinates are 0,0 (no fix)")
                        return False

                    # Parse latitude format (DDMM.MMMMMM)
                    if '.' in lat_str:
                        dot_pos = lat_str.index('.')
                        if dot_pos >= 2:  # We have enough digits
                            lat_deg = float(lat_str[:dot_pos - 2])
                            lat_min = float(lat_str[dot_pos - 2:])
                            latitude = lat_deg + (lat_min / 60.0)
                            if lat_dir == 'S':
                                latitude = -latitude
                        else:
                            logger.warning(f"Invalid latitude format: {lat_str}")
                            return False
                    else:
                        logger.warning(f"Invalid latitude format: {lat_str}")
                        return False

                    # Parse longitude format (DDDMM.MMMMMM)
                    if '.' in lon_str:
                        dot_pos = lon_str.index('.')
                        if dot_pos >= 2:  # We have enough digits
                            lon_deg = float(lon_str[:dot_pos - 2])
                            lon_min = float(lon_str[dot_pos - 2:])
                            longitude = lon_deg + (lon_min / 60.0)
                            if lon_dir == 'W':
                                longitude = -longitude
                        else:
                            logger.warning(f"Invalid longitude format: {lon_str}")
                            return False
                    else:
                        logger.warning(f"Invalid longitude format: {lon_str}")
                        return False

                    # Parse altitude and speed
                    try:
                        altitude = float(alt_str)
                        speed = float(speed_str)
                    except ValueError:
                        logger.warning(f"Invalid altitude/speed: {alt_str}/{speed_str}")
                        altitude = 0
                        speed = 0

                    # Update GPS data
                    with self.lock:
                        self.latitude = latitude
                        self.longitude = longitude
                        self.altitude = altitude
                        self.speed = speed
                        self.last_update_time = datetime.now()

                    # Update location name
                    self.location_name = f"Lat: {latitude:.6f}, Lon: {longitude:.6f}"

                    logger.info(f"Updated GPS: {self.location_name}, Alt: {self.altitude}m")
                    return True

                except Exception as e:
                    logger.error(f"Error converting GPS data: {e}")
                    return False
            else:
                # No match found
                if self.debug:
                    logger.debug(f"No GPS data match in: {gps_data}")
                return False

        except Exception as e:
            logger.error(f"Error parsing GPS data: {e}")
            return False

    def _update_gps(self):
        """Update GPS data from the module"""
        try:
            if not self.serial or not self.serial.is_open:
                if self.debug:
                    logger.debug("Cannot update GPS: Serial port not open")
                return False

            # Request GPS information
            gps_data = self._send_command("AT+CGPSINFO", timeout=2)
            return self._parse_gps_data(gps_data)

        except Exception as e:
            logger.error(f"Error updating GPS: {e}")
            return False

    def _update_thread(self):
        """Thread function to periodically update GPS data"""
        logger.info("GPS update thread started")
        consecutive_failures = 0

        while self.running:
            try:
                if self._update_gps():
                    consecutive_failures = 0
                else:
                    consecutive_failures += 1

                # If too many consecutive failures, try to reinitialize
                if consecutive_failures > 10:
                    logger.warning("Too many GPS update failures, trying to reconnect")
                    self._reconnect()
                    consecutive_failures = 0

                time.sleep(self.update_interval)

            except Exception as e:
                logger.error(f"Error in GPS update thread: {e}")
                consecutive_failures += 1
                time.sleep(1)  # shorter sleep on error

    def _reconnect(self):
        """Try to reconnect to the GPS module"""
        logger.info("Attempting to reconnect to GPS module")

        try:
            # Close existing connection
            self._close_port()
            time.sleep(1)

            # Try to initialize again
            self.initialize()

        except Exception as e:
            logger.error(f"Error during GPS reconnect: {e}")

    def start_updates(self):
        """Start the GPS update thread"""
        if self.thread and self.thread.is_alive():
            return  # Already running

        self.running = True
        self.thread = threading.Thread(target=self._update_thread, daemon=True)
        self.thread.start()
        logger.info("GPS update thread started")

    def stop_updates(self):
        """Stop the GPS update thread"""
        self.running = False
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1.0)
        logger.info("GPS update thread stopped")

    def get_location(self):
        """Get the current location as a formatted string"""
        with self.lock:
            if self.latitude is None or self.longitude is None:
                if self.connection_error:
                    return f"Location: Error ({self.connection_error})"
                return "Location: No GPS Fix"

            return f"Location: {self.location_name} (±10m)"

    def get_location_dict(self):
        """Get the current location as a dictionary"""
        with self.lock:
            return {
                "latitude": self.latitude,
                "longitude": self.longitude,
                "altitude": self.altitude,
                "speed": self.speed,
                "timestamp": self.last_update_time,
                "location_name": self.location_name,
                "status": self.connection_status,
                "error": self.connection_error
            }

    def has_valid_location(self):
        """Check if we have a valid GPS fix"""
        with self.lock:
            return (self.latitude is not None and self.longitude is not None and
                    self.last_update_time is not None)

    def get_status(self):
        """Get detailed status information"""
        with self.lock:
            status = {
                "connection": self.connection_status,
                "error": self.connection_error,
                "has_fix": self.has_valid_location(),
                "last_update": self.last_update_time,
                "port": self.port,
                "last_command": self.last_command,
                "last_response": self.last_response
            }
            return status

    def get_gps_exif_data(self):
        """Get GPS data formatted for EXIF tags"""
        with self.lock:
            if not self.has_valid_location():
                return None

            # Convert decimal degrees to degrees, minutes, seconds
            def decimal_to_dms(decimal_degrees):
                degrees = int(decimal_degrees)
                minutes_float = (decimal_degrees - degrees) * 60
                minutes = int(minutes_float)
                seconds = (minutes_float - minutes) * 60
                return (degrees, minutes, seconds)

            lat_dms = decimal_to_dms(abs(self.latitude))
            lon_dms = decimal_to_dms(abs(self.longitude))

            # EXIF format for GPS data
            gps_exif = {
                0x0001: 'N' if self.latitude >= 0 else 'S',  # GPSLatitudeRef
                0x0002: lat_dms,  # GPSLatitude
                0x0003: 'E' if self.longitude >= 0 else 'W',  # GPSLongitudeRef
                0x0004: lon_dms,  # GPSLongitude
                0x0006: self.altitude,  # GPSAltitude
                0x001D: datetime.now().strftime("%Y:%m:%d %H:%M:%S")  # DateTimeOriginal
            }

            return gps_exif

    def run_diagnostic(self):
        """Run a diagnostic check on the GPS module"""
        logger.info("Running GPS diagnostic")
        results = []

        # 1. Check port exists
        if not os.path.exists(self.port):
            results.append(f"FAIL: Port {self.port} does not exist")
            return results
        else:
            results.append(f"PASS: Port {self.port} exists")

        # 2. Check port permissions
        if not os.access(self.port, os.R_OK | os.W_OK):
            results.append(f"FAIL: No permission to access {self.port}")
        else:
            results.append(f"PASS: Have permission to access {self.port}")

        # 3. Try to open port
        try:
            temp_serial = serial.Serial(self.port, self.baudrate, timeout=1)
            results.append("PASS: Port opened successfully")

            # 4. Test basic AT command
            temp_serial.write(b'AT\r\n')
            time.sleep(0.5)
            response = temp_serial.read(temp_serial.in_waiting)

            if b'OK' in response:
                results.append("PASS: Module responded to AT command")
            else:
                results.append(f"FAIL: Module did not respond to AT command: {response}")

            # 5. Check GPS status
            temp_serial.write(b'AT+CGPS?\r\n')
            time.sleep(0.5)
            response = temp_serial.read(temp_serial.in_waiting)
            results.append(f"INFO: GPS status: {response}")

            # 6. Request GPS info
            temp_serial.write(b'AT+CGPSINFO\r\n')
            time.sleep(1)
            response = temp_serial.read(temp_serial.in_waiting)

            if b'+CGPSINFO:' in response:
                results.append(f"PASS: GPS info received: {response}")
            else:
                results.append(f"WARN: No GPS info received: {response}")

            # Close temporary connection
            temp_serial.close()

        except Exception as e:
            results.append(f"FAIL: Error in diagnostic: {e}")

        logger.info("Diagnostic complete:\n" + "\n".join(results))
        return results

    def __del__(self):
        """Clean up resources"""
        try:
            self.stop_updates()

            if hasattr(self, 'serial') and self.serial:
                try:
                    self._send_command("AT+CGPS=0")  # Turn off GPS
                    self.serial.close()
                except:
                    pass
        except:
            pass
