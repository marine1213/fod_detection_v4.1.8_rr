# modules/alert_system.py
import os
import time
import threading
import cv2
import pyaudio
import wave
import numpy as np
from pathlib import Path
from datetime import datetime
import queue
from config import (
    ALERT_SOUND_PATH, ENABLE_SOUND_ALERTS, ENABLE_POPUP_ALERTS,
    ENABLE_TELEGRAM_ALERTS, TEMP_IMAGE_DIR, PERMANENT_IMAGE_DIR,
    TELEGRAM_MAX_IMAGES, TELEGRAM_IMAGE_QUALITY
)
from modules.visualization_utils import annotate_frame


class AlertSystem:
    def __init__(self, telegram_notifier=None, roi_manager=None, gps_manager=None):
        self.telegram_notifier = telegram_notifier
        self.roi_manager = roi_manager
        self.gps_manager = gps_manager
        self.enable_sound = ENABLE_SOUND_ALERTS
        self.enable_popup = ENABLE_POPUP_ALERTS
        self.enable_telegram = ENABLE_TELEGRAM_ALERTS and telegram_notifier is not None

        self.alert_sound_path = ALERT_SOUND_PATH
        self.temp_dir = TEMP_IMAGE_DIR
        self.permanent_dir = PERMANENT_IMAGE_DIR

        # Create directories if they don't exist
        Path(self.temp_dir).mkdir(parents=True, exist_ok=True)
        Path(self.permanent_dir).mkdir(parents=True, exist_ok=True)

        # Queue to limit concurrent processing
        self.alert_queue = queue.Queue()
        self.processing_thread = threading.Thread(target=self._process_alerts, daemon=True)
        self.processing_thread.start()

        # To track last alert time and prevent too frequent alerts
        self.last_alert_time = 0
        self.alert_cooldown = 60.0  # seconds

        # Alert state
        self.current_alert = None
        self.alert_start_time = 0
        self.alert_duration = 3.0  # seconds

        # Maintain recent alert images for multi-image support
        self.recent_alert_images = []
        self.recent_alerts_lock = threading.Lock()

        print("Alert system initialized")

    def trigger_alert(self, frame, detections, location="Unknown", triggering_detections=None, fps_string=None, gps_string=None):
        """
        Trigger an alert with the detected objects and GPS location if available
        """
        current_time = time.time()
        self.fps_string = fps_string
        self.gps_string = gps_string

        # Check if we're in cooldown period
        if current_time - self.last_alert_time < self.alert_cooldown:
            return

        self.last_alert_time = current_time
        self.alert_start_time = current_time

        # Format detection information for the alert
        if triggering_detections:
            detection_info = ", ".join(
                [f"{det['class_name']} ({det['confidence']:.2f})" for det in triggering_detections])
        else:
            detection_info = ", ".join([f"{det['class_name']} ({det['confidence']:.2f})" for det in detections])

        # Create alert data
        alert_data = {
            "frame": frame.copy(),
            "detections": detections,
            "triggering_detections": triggering_detections or [],
            "detection_info": detection_info,
            "location": location,
            "gps_info": gps_string,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

        # Set current alert for UI display
        self.current_alert = alert_data

        # Add to processing queue
        self.alert_queue.put(alert_data)
        print(f"Alert triggered by: {detection_info} at {gps_string}")

    def _process_alerts(self):
        """Process alerts from the queue"""
        while True:
            try:
                # Get alert data from queue
                alert_data = self.alert_queue.get()

                # Process each alert type in parallel
                threads = []

                if self.enable_sound:
                    sound_thread = threading.Thread(target=self._play_alert_sound)
                    threads.append(sound_thread)
                    sound_thread.start()

                if self.enable_telegram:
                    # Create specific alert info text focusing on triggering detections
                    if alert_data.get("triggering_detections"):
                        trigger_info = ", ".join([f"{det['class_name']} ({det['confidence']:.2f})"
                                                  for det in alert_data["triggering_detections"]])
                        alert_info = f"FOD Alert: {trigger_info} detected in ROI"
                    else:
                        alert_info = f"FOD Alert: {alert_data['detection_info']} detected"

                    # Generate annotated frame with all visual information including GPS
                    gps_info = alert_data.get("gps_info", {})

                    # Use updated annotate_frame function with GPS info
                    from modules.visualization_utils import annotate_frame
                    annotated_frame = annotate_frame(
                        frame=alert_data["frame"],
                        detections=alert_data["detections"],
                        roi_manager=self.roi_manager if hasattr(self, 'roi_manager') else None,
                        alert_info=alert_info,
                        include_timestamp=True,
                        fps_string=self.fps_string,
                        gps_string=self.gps_string # Pass GPS info for overlay
                    )

                    # Save annotated image with timestamp
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    temp_path = os.path.join(self.temp_dir, f"alert_{timestamp}.jpg")
                    perm_path = os.path.join(self.permanent_dir, f"alert_{timestamp}.jpg")

                    # Save the annotated image
                    cv2.imwrite(temp_path, annotated_frame,
                                [cv2.IMWRITE_JPEG_QUALITY, TELEGRAM_IMAGE_QUALITY])
                    cv2.imwrite(perm_path, annotated_frame)

                    # Add EXIF GPS data if available
                    if self.gps_manager and self.gps_manager.has_valid_location() and getattr(config, 'GEOTAG_IMAGES',
                                                                                              True):
                        try:
                            from PIL import Image
                            import piexif

                            # Get EXIF GPS data
                            gps_exif = self.gps_manager.get_gps_exif_data()

                            # Add EXIF data to both images
                            for img_path in [temp_path, perm_path]:
                                if os.path.exists(img_path):
                                    # Open the image with Pillow
                                    img = Image.open(img_path)

                                    # Get existing EXIF data if any
                                    exif_dict = {"GPS": gps_exif}

                                    # Convert to bytes
                                    exif_bytes = piexif.dump(exif_dict)

                                    # Save with EXIF data
                                    img.save(img_path, "jpeg", exif=exif_bytes, quality=TELEGRAM_IMAGE_QUALITY)
                        except Exception as e:
                            print(f"Error adding EXIF data to image: {e}")

                    # Update recent alert images list
                    with self.recent_alerts_lock:
                        self.recent_alert_images.append(temp_path)
                        # Keep only the most recent images based on config
                        if len(self.recent_alert_images) > TELEGRAM_MAX_IMAGES:
                            self.recent_alert_images.pop(0)

                    # Get multiple recent images to send
                    recent_images = []
                    with self.recent_alerts_lock:
                        recent_images = self.recent_alert_images.copy()

                    # Send Telegram notification with multiple recent images and GPS data
                    telegram_thread = threading.Thread(
                        target=self._send_telegram_alert,
                        args=(temp_path, alert_data["detection_info"],
                              alert_data.get("gps_location", "Unknown"), recent_images, gps_info)
                    )
                    threads.append(telegram_thread)
                    telegram_thread.start()

                # Wait for all threads to complete
                for thread in threads:
                    thread.join()

                # Mark task as done
                self.alert_queue.task_done()

            except Exception as e:
                print(f"Error processing alert: {e}")
                import traceback
                traceback.print_exc()

    def _send_telegram_alert(self, primary_image, detection_info, location, recent_images=None, gps_info=None):
        """Send an alert with GPS data via Telegram."""
        try:
            if not self.telegram_notifier:
                print("Telegram notifier not available")
                return

            # Check if primary image exists
            if not os.path.exists(primary_image):
                print(f"Primary image not found: {primary_image}")
                # Try to send alert with just text if image is missing
                self.telegram_notifier.send_alert(
                    image_path=None,
                    detection_info=detection_info,
                    location=location,
                    gps_info=gps_info
                )
                return

            # Filter additional images to ensure they exist and aren't duplicates
            additional_images = []
            if recent_images:
                for img in recent_images:
                    if img != primary_image and os.path.exists(img):
                        additional_images.append(img)

            # Send alert with multiple images and GPS data
            self.telegram_notifier.send_alert(
                image_path=primary_image,
                detection_info=detection_info,
                location=location,
                images=additional_images,
                priority=1,  # High priority for FOD alerts
                gps_info=gps_info
            )

        except Exception as e:
            print(f"Error sending Telegram alert: {e}")
            import traceback
            traceback.print_exc()

    def _play_alert_sound(self):
        """Play the alert sound"""
        try:
            # Check if sound file exists
            if not os.path.exists(self.alert_sound_path):
                print(f"Alert sound file not found: {self.alert_sound_path}")
                return

            # Open the sound file
            wf = wave.open(self.alert_sound_path, 'rb')

            # Initialize PyAudio
            p = pyaudio.PyAudio()

            # Open stream
            stream = p.open(
                format=p.get_format_from_width(wf.getsampwidth()),
                channels=wf.getnchannels(),
                rate=wf.getframerate(),
                output=True
            )

            # Read and play the sound in chunks
            chunk_size = 1024
            data = wf.readframes(chunk_size)

            while data:
                stream.write(data)
                data = wf.readframes(chunk_size)

            # Close stream and PyAudio
            stream.stop_stream()
            stream.close()
            p.terminate()

        except Exception as e:
            print(f"Error playing alert sound: {e}")

    def update(self):
        """Update alert state and check if alert should be dismissed"""
        if self.current_alert:
            current_time = time.time()
            # Check if alert duration has passed
            if current_time - self.alert_start_time > self.alert_duration:
                self.current_alert = None

    def get_current_alert(self):
        """Get the current alert for display in UI"""
        return self.current_alert
