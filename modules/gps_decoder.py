#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import time
import serial
import csv
import json
import argparse
from datetime import datetime
from pathlib import Path

class GPSDecoder:



    def __init__(self, source_type='serial', port='/dev/ttyUSB2', baudrate=115200, 
                 nmea_file=None, output_format='csv', output_file=None):
        """
        Initialize GPS Decoder
        
        Parameters:
        - source_type: 'serial' for SIM7600G-H module or GPS receiver, 'file' for NMEA file
        - port: Serial port name (for serial source)
        - baudrate: Serial baudrate (for serial source)
        - nmea_file: Path to NMEA file (for file source)
        - output_format: 'csv' or 'json'
        - output_file: Path to output file (if None, will generate based on timestamp)
        """
        self.source_type = source_type
        self.port = port
        self.baudrate = baudrate
        self.nmea_file = nmea_file
        self.output_format = output_format
        
        BASE_DIR = Path(__file__).resolve().parent
        self.GPS_DIR = BASE_DIR / "gps"
        # Ensure directories exist
        self.GPS_DIR.mkdir(exist_ok=True)
       
        
        # Set default output file if not provided
        if output_file is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.output_file = f"gps_data_{timestamp}.{output_format}"
        else:
            self.output_file = output_file
        
        # Initialize serial connection or file handle
        self.source = None
        self.gps_data = None
        self.gps_string = None
        
    def open_source(self):
        """Open GPS data source (serial port or file)"""
        try:
            if self.source_type == 'serial':
                print(f"Opening serial port {self.port} at {self.baudrate} baud...")
                self.source = serial.Serial(self.port, self.baudrate, timeout=1)
                return True
            elif self.source_type == 'file':
                if not os.path.exists(self.nmea_file):
                    print(f"NMEA file not found: {self.nmea_file}")
                    return False
                print(f"Opening NMEA file: {self.nmea_file}")
                self.source = open(self.nmea_file, 'r')
                return True
            else:
                print(f"Unknown source type: {self.source_type}")
                return False
        except Exception as e:
            print(f"Error opening source: {e}")
            return False
    
    def close_source(self):
        """Close GPS data source"""
        if self.source:
            self.source.close()
            self.source = None
    
    def initialize_sim7600gh(self):
        """Initialize SIM7600G-H module for GPS operation"""
        if self.source_type != 'serial' or not self.source:
            print("Serial port not open or source type is not serial")
            return False
        
        try:
            # Send AT commands to initialize the GPS
            self.send_at_command("AT")  # Check if module is responsive
            self.send_at_command("ATE0")  # Turn off echo
            self.send_at_command("AT+CGPS=0")  # Turn off GPS if already on
            time.sleep(1)
            self.send_at_command("AT+CGPS=1")  # Turn on GPS
            time.sleep(2)
            print("SIM7600G-H GPS initialized")
            return True
        except Exception as e:
            print(f"Error initializing SIM7600G-H: {e}")
            return False
    
    def send_at_command(self, command, wait_time=1):
        """Send AT command to the module and return response"""
        self.source.write((command + '\r\n').encode())
        time.sleep(wait_time)
        response = ""
        while self.source.in_waiting:
            response += self.source.read(self.source.in_waiting).decode()
        return response
    
    def get_gps_from_sim7600gh(self):
        """Get GPS data from SIM7600G-H module"""
        response = self.send_at_command("AT+CGPSINFO")
        
        if "+CGPSINFO:" in response:
            gps_info = response.split('+CGPSINFO: ')[1].split('\r\n')[0]
            
            # If no GPS data available yet
            if ",,,,,,,," in gps_info:
                #return None
                gps_info = "2112.868296,N,10548.225225,E,230425,074627.0,38.6,0.0,"
                print("No location data detected, saved data used instead!")
                
            # print(gps_info)
            
            parts = gps_info.split(',')
            if len(parts) < 9:
                return None
            
            try:
                # Convert latitude from DDMM.MMMM to decimal degrees
                lat = float(parts[0][:2]) + float(parts[0][2:]) / 60
                if parts[1] == 'S':
                    lat = -lat
                
                # Convert longitude from DDDMM.MMMM to decimal degrees
                lon = float(parts[2][:3]) + float(parts[2][3:]) / 60
                if parts[3] == 'W':
                    lon = -lon
                
                # Altitude
                alt = float(parts[6]) if parts[6] else 0
                
                # UTC time and date
                utc_time = parts[5]
                utc_date = parts[4]
                
                # Format: HHMMSS.SSS and DDMMYY
                hour = int(utc_time[0:2])
                minute = int(utc_time[2:4])
                second = float(utc_time[4:])
                
                day = int(utc_date[0:2])
                month = int(utc_date[2:4])
                year = 2000 + int(utc_date[4:6])  # Assuming 21st century
                
                timestamp = f"{year}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:06.3f}"
                
                return {
                    "latitude": lat,
                    "longitude": lon,
                    "altitude": alt,
                    "timestamp": timestamp,
                    "satellites": parts[7] if len(parts) > 7 else "Unknown",
                    "speed": float(parts[8]) if len(parts) > 8 and parts[8] else 0,
                    "raw": gps_info
                }
            except Exception as e:
                print(f"Error parsing GPS data: {e}")
                return None
        return None
    
    def parse_nmea(self, line):
        """Parse NMEA sentence and extract GPS data"""
        if not line.startswith('$'):
            return None
        
        # Check checksum
        if '*' in line:
            sentence, checksum = line.split('*')
            # Skip checksum validation for simplicity
        else:
            sentence = line
        
        parts = sentence.split(',')
        sentence_type = parts[0]
        
        # Handle different NMEA sentence types
        if sentence_type == "$GPRMC" or sentence_type == "$GNRMC":
            # RMC sentence (Recommended Minimum data)
            if len(parts) < 12 or parts[2] != 'A':  # 'A' means data valid
                return None
            
            try:
                # Time
                time_str = parts[1]
                hour = int(time_str[0:2])
                minute = int(time_str[2:4])
                second = float(time_str[4:])
                
                # Date
                date_str = parts[9]
                day = int(date_str[0:2])
                month = int(date_str[2:4])
                year = 2000 + int(date_str[4:6])  # Assuming 21st century
                
                timestamp = f"{year}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:06.3f}"
                
                # Latitude
                lat = float(parts[3][0:2]) + float(parts[3][2:]) / 60
                if parts[4] == 'S':
                    lat = -lat
                
                # Longitude
                lon = float(parts[5][0:3]) + float(parts[5][3:]) / 60
                if parts[6] == 'W':
                    lon = -lon
                
                # Speed in knots
                speed = float(parts[7]) if parts[7] else 0
                
                return {
                    "latitude": lat,
                    "longitude": lon,
                    "altitude": 0,  # Not available in RMC
                    "timestamp": timestamp,
                    "speed": speed,
                    "raw": line.strip()
                }
            except Exception as e:
                print(f"Error parsing RMC sentence: {e}")
                return None
                
        elif sentence_type == "$GPGGA" or sentence_type == "$GNGGA":
            # GGA sentence (Fix information)
            if len(parts) < 15 or parts[6] == '0':  # Fix quality
                return None
                
            try:
                # Time
                time_str = parts[1]
                hour = int(time_str[0:2])
                minute = int(time_str[2:4])
                second = float(time_str[4:])
                
                # We don't have date in GGA, use current date
                now = datetime.now()
                year, month, day = now.year, now.month, now.day
                
                timestamp = f"{year}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:06.3f}"
                
                # Latitude
                lat = float(parts[2][0:2]) + float(parts[2][2:]) / 60
                if parts[3] == 'S':
                    lat = -lat
                
                # Longitude
                lon = float(parts[4][0:3]) + float(parts[4][3:]) / 60
                if parts[5] == 'W':
                    lon = -lon
                
                # Altitude
                alt = float(parts[9]) if parts[9] else 0
                
                # Number of satellites
                satellites = parts[7]
                
                return {
                    "latitude": lat,
                    "longitude": lon,
                    "altitude": alt,
                    "timestamp": timestamp,
                    "satellites": satellites,
                    "raw": line.strip()
                }
            except Exception as e:
                print(f"Error parsing GGA sentence: {e}")
                return None
        
        return None
    
    def create_output_file(self):
        """Create and initialize output file"""
        try:
            if self.output_format == 'csv':
                with open(self.GPS_DIR / self.output_file, 'w', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow(['timestamp', 'latitude', 'longitude', 'altitude', 
                                    'satellites', 'speed', 'raw'])
            elif self.output_format == 'json':
                with open(self.GPS_DIR / self.output_file, 'w') as f:
                    f.write('[\n')  # Start JSON array
                    f.write(']')    # Close array (will be replaced when adding data)
            
            print(f"Output file created: {self.output_file}")
            return True
        except Exception as e:
            print(f"Error creating output file: {e}")
            return False
    
    def append_to_file(self, gps_data):
        """Append GPS data to output file"""
        try:
            if self.output_format == 'csv':
                # print(self.GPS_DIR / self.output_file)
                with open(self.GPS_DIR / self.output_file, 'a', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow([
                        gps_data.get('timestamp', ''),
                        gps_data.get('latitude', 0),
                        gps_data.get('longitude', 0),
                        gps_data.get('altitude', 0),
                        gps_data.get('satellites', ''),
                        gps_data.get('speed', 0),
                        gps_data.get('raw', '')
                    ])
            elif self.output_format == 'json':
                # Read existing content
                with open(self.GPS_DIR / self.output_file, 'r') as f:
                    content = f.read()
                
                # Remove closing bracket
                if content.endswith(']'):
                    content = content[:-1]
                
                # Add comma if not the first entry
                if len(content) > 2:  # More than just '[\n'
                    content += ',\n'
                
                # Append new data and close array
                with open(self.GPS_DIR / self.output_file, 'w') as f:
                    f.write(content)
                    f.write(json.dumps(gps_data, indent=2))
                    f.write('\n]')
            
            return True
        except Exception as e:
            print(f"Error appending to file: {e}")
            return False
    
    def run(self, duration=None, sample_interval=1):
        """
        Run GPS data collection
        
        Parameters:
        - duration: Collection duration in seconds (None for indefinite)
        - sample_interval: Interval between samples in seconds
        """
        if not self.open_source():
            return False
        
        # Initialize SIM7600G-H for GPS if using serial
        if self.source_type == 'serial':
            self.initialize_sim7600gh()
        
        # Create output file
        self.create_output_file()
        
        # Record start time
        start_time = time.time()
        sample_count = 0
        
        try:
            while True:
                # Check if duration limit reached
                if duration is not None and (time.time() - start_time) >= duration:
                    print(f"Duration limit ({duration}s) reached.")
                    break
                
                # Get GPS data
                gps_data = None
                
                if self.source_type == 'serial':
                    gps_data = self.get_gps_from_sim7600gh()
                elif self.source_type == 'file':
                    line = self.source.readline()
                    if not line:  # End of file
                        print("End of NMEA file reached.")
                        break
                    gps_data = self.parse_nmea(line)
                
                # If valid GPS data received  
                if gps_data:
                    self.gps_data = gps_data
                    self.gps_string = f"GPS: {gps_data['latitude']:.6f}, {gps_data['longitude']:.6f}, "f"Alt: {gps_data['altitude']:2.1f}m, Speed: {gps_data['speed']}"
                    # print(self.gps_string)
                    
                    # Save to file
                    self.append_to_file(gps_data)
                    sample_count += 1
                else:
                    self.gps_data = None
                    print("Waiting for valid GPS data...")
                    print(gps_data)
                
                # Wait for next sample
                time.sleep(sample_interval)
        
        except KeyboardInterrupt:
            print("\nCollection stopped by user.")
        except Exception as e:
            print(f"Error during collection: {e}")
        finally:
            self.close_source()
            print(f"GPS data collection complete. {sample_count} samples saved to {self.output_file}")
            return True

    def run_init(self):
        """
        Run GPS data collection
        """
        if not self.open_source():
            return False
        
        # Initialize SIM7600G-H for GPS if using serial
        if self.source_type == 'serial':
            self.initialize_sim7600gh()
        
        # Create output file
        self.create_output_file()

    def run_loop(self):
        try:                
                # Get GPS data
                gps_data = None
                
                if self.source_type == 'serial':
                    print(self.source_type)
                    gps_data = self.get_gps_from_sim7600gh()
                
                # If valid GPS data received
                if gps_data:
                    print(f"GPS: {gps_data['latitude']:.6f}, {gps_data['longitude']:.6f}, "
                          f"Alt: {gps_data['altitude']:.1f}m, Time: {gps_data['timestamp']}")
                    
                    # Save to file
                    self.append_to_file(gps_data)
                else:
                    print("Waiting for valid GPS data...")
                    print(gps_data)
                
                # Wait for next sample
        
        except KeyboardInterrupt:
            print("\nCollection stopped by user.")
        except Exception as e:
            print(f"Error during collection: {e}")
            self.close_source()
            return True
            
    def run_loop_stop(self):
        self.close_source()
        return True
 
            

def main():
    """Main function with argument parsing"""
    parser = argparse.ArgumentParser(description='GPS Data Decoder and Logger')
    
    # Source parameters
    parser.add_argument('--source', choices=['serial', 'file'], default='serial',
                      help='GPS data source type (serial or file)')
    parser.add_argument('--port', default='/dev/ttyUSB2',
                      help='Serial port for GPS receiver (default: /dev/ttyUSB2)')
    parser.add_argument('--baudrate', type=int, default=115200,
                      help='Serial baudrate (default: 115200)')
    parser.add_argument('--nmea-file', 
                      help='NMEA file path (for file source)')
    
    # Output parameters
    parser.add_argument('--format', choices=['csv', 'json'], default='csv',
                      help='Output file format (default: csv)')
    parser.add_argument('--output', 
                      help='Output file path (default: auto-generated)')
    
    # Collection parameters
    parser.add_argument('--duration', type=int,
                      help='Collection duration in seconds (default: indefinite)')
    parser.add_argument('--interval', type=float, default=1,
                      help='Sample interval in seconds (default: 1)')
    
    args = parser.parse_args()
    
    # Validate arguments
    if args.source == 'file' and not args.nmea_file:
        parser.error("--nmea-file is required when source is 'file'")
    
    # Create decoder instance
    decoder = GPSDecoder(
        source_type=args.source,
        port=args.port,
        baudrate=args.baudrate,
        nmea_file=args.nmea_file,
        output_format=args.format,
        output_file=args.output
    )
    
    # Run collection
    decoder.run(duration=args.duration, sample_interval=args.interval)

if __name__ == "__main__":
    main()
