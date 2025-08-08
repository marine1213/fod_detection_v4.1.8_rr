# simple_ui_manager.py - A simplified approach using OpenCV for display

import sys
import cv2
import time
import numpy as np
import gc
import torch
from threading import Thread, Lock
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal, Slot, QObject, Property
from PySide6.QtWidgets import (QApplication, QMainWindow, QLabel, QPushButton,
                               QVBoxLayout, QHBoxLayout, QWidget, QComboBox,
                               QFrame, QSizePolicy, QMessageBox)
from PySide6.QtGui import QFont, QColor, QIcon
from modules.visualization_utils import annotate_frame
from modules.object_tracker import ObjectTracker
from modules.visualization_utils import create_tracking_panel
from queue import Queue
import copy
from modules.tracked_objects_window import TrackedObjectsWindow
# Import the Crop class at the top of your file
from modules.crop import Crop
from modules.roi_interaction import ROIInteraction
# Thêm import GPIO controller
from modules.gpio_controller import GPIOButtonController
from datetime import datetime
import os



class SimpleFODUI(QMainWindow):
    """Simplified FOD Detection UI using Qt Widgets + OpenCV window"""

    def __init__(self, video_processor, detector, roi_manager, alert_system, gps_decoder):
        super().__init__()

        self.frame_count = 0
        self.fps_update_time = time.time()

        # Store references to modules
        self.video_processor = video_processor
        self.detector = detector
        self.roi_manager = roi_manager
        self.alert_system = alert_system
        self.gps_decoder = gps_decoder
        self.gps_string = ""

        # Initialize object tracker with 90 frames (3 sec at 30fps) disappearance threshold
        self.object_tracker = ObjectTracker(max_disappeared=90, iou_threshold=0.3)
        self.show_tracking_panel = True  # Default to showing tracking panel


        # Initialize UI state
        self.fps = 0.0
        self.fps_string = "FPS:"
        self.detection_text = "No detections"
        self.roi_type = "polygon"
        self.alert_active = False
        self.alert_text = ""

        # Remote Turn off
        self.current_frame = None
        self.current_result_frame = None
        self.save_frame_flag = None
        self.save_frame_flag_count = 0;
        self.fod_button_dir = "FOD_Button"
        self.gpio_controller = None
        self.shutdown_requested = False

        # Tạo thư mục lưu ảnh nếu chưa tồn tại
        os.makedirs(self.fod_button_dir, exist_ok=True)
        
        # Khởi tạo GPIO controller
        self.setup_gpio()

        # Initialize Queue state
        self.frame_queue = Queue(maxsize=2)
        self.frame_queue_ui = Queue(maxsize=2)
        self.detections_queue = Queue(maxsize=2)
        self.detections_queue_ui = Queue(maxsize=2)
        self.tracked_objects_queue_ui = Queue(maxsize=2)

        # Set up UI
        self.setWindowTitle("FOD Detection System")
        self.setMinimumSize(800, 200)
        self.move(0,2000)

        # Create central widget and layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # Create header
        header_layout = QHBoxLayout()
        header_frame = QFrame()
        header_frame.setFrameShape(QFrame.StyledPanel)
        header_frame.setStyleSheet("background-color: #2a2a2a;")
        header_frame.setLayout(header_layout)

        # Logo
        logo_label = QLabel("FOD")
        logo_label.setStyleSheet("background-color: #009933; color: white; padding: 5px; border-radius: 3px;")
        logo_label.setAlignment(Qt.AlignCenter)
        logo_label.setFixedSize(40, 40)
        header_layout.addWidget(logo_label)

        # Title
        title_label = QLabel("Foreign Object Debris Detection")
        title_label.setStyleSheet("color: white; font-size: 18px; font-weight: bold;")
        header_layout.addWidget(title_label)

        # FPS counter
        self.fps_label = QLabel("FPS: 0.0")
        self.fps_label.setStyleSheet("color: #00ff00; font-size: 14px;")
        self.fps_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        header_layout.addWidget(self.fps_label)

        main_layout.addWidget(header_frame)

        # Alert panel
        self.alert_frame = QFrame()
        self.alert_frame.setFrameShape(QFrame.StyledPanel)
        self.alert_frame.setStyleSheet("background-color: #ff5050; color: white;")
        self.alert_frame.setFixedHeight(60)
        alert_layout = QHBoxLayout(self.alert_frame)

        # Alert icon
        alert_icon = QLabel("!")
        alert_icon.setStyleSheet(
            "background-color: white; color: #ff5050; border-radius: 15px; font-weight: bold; font-size: 18px;")
        alert_icon.setAlignment(Qt.AlignCenter)
        alert_icon.setFixedSize(30, 30)
        alert_layout.addWidget(alert_icon)

        # Alert text
        self.alert_label = QLabel("FOD Object Detected!")
        self.alert_label.setStyleSheet("color: white; font-size: 16px; font-weight: bold;")
        alert_layout.addWidget(self.alert_label)

        # Dismiss button
        dismiss_btn = QPushButton("Dismiss")
        dismiss_btn.setFixedSize(100, 40)
        dismiss_btn.clicked.connect(self.dismiss_alert)
        alert_layout.addWidget(dismiss_btn)

        main_layout.addWidget(self.alert_frame)
        self.alert_frame.setVisible(False)

        # Detection info panel
        info_layout = QHBoxLayout()
        info_frame = QFrame()
        info_frame.setFrameShape(QFrame.StyledPanel)
        info_frame.setStyleSheet("background-color: #333333; color: white;")
        info_frame.setLayout(info_layout)
        info_frame.setFixedHeight(60)

        # Detection label
        self.detection_label = QLabel("No detections")
        self.detection_label.setStyleSheet("color: white; font-size: 14px;")
        self.detection_label.setWordWrap(True)
        info_layout.addWidget(self.detection_label)

        main_layout.addWidget(info_frame)

        # Controls
        control_layout = QHBoxLayout()
        control_frame = QFrame()
        control_frame.setFrameShape(QFrame.StyledPanel)
        control_frame.setStyleSheet("background-color: #2a2a2a;")
        control_frame.setLayout(control_layout)

        # Add status label for user feedback
        self.roi_status_label = QLabel("ROI: Inactive")
        self.roi_status_label.setStyleSheet("color: white; font-size: 14px;")
        control_layout.addWidget(self.roi_status_label)

        # ROI interaction logic initialization
        roi_interaction = ROIInteraction(roi_manager, status_callback=self.update_roi_status)

        # ROI Control buttons
        self.define_roi_btn = QPushButton("Define ROI")
        self.define_roi_btn.setFixedSize(100, 50)
        self.define_roi_btn.setStyleSheet("background-color: #3704e2; color: white;")
        self.define_roi_btn.clicked.connect(roi_interaction.reset_roi)
        control_layout.addWidget(self.define_roi_btn)

        self.edit_roi_btn = QPushButton("Edit ROI")
        self.edit_roi_btn.setFixedSize(100, 50)
        self.edit_roi_btn.setStyleSheet("background-color: #3704e2; color: white;")
        self.edit_roi_btn.clicked.connect(roi_interaction.edit_roi)
        control_layout.addWidget(self.edit_roi_btn)

        self.delete_point_btn = QPushButton("Delete Point")
        self.delete_point_btn.setFixedSize(120, 50)
        self.delete_point_btn.setStyleSheet("background-color: #3704e2; color: white;")
        self.delete_point_btn.clicked.connect(roi_interaction.delete_selected_point)
        control_layout.addWidget(self.delete_point_btn)

        # Add complete ROI button for polygon
        self.complete_roi_btn = QPushButton("Complete ROI")
        self.complete_roi_btn.setFixedSize(120, 50)
        self.complete_roi_btn.setStyleSheet("background-color: #3704e2; color: white;")
        self.complete_roi_btn.clicked.connect(roi_interaction.complete_roi)
        control_layout.addWidget(self.complete_roi_btn)

        self.toggle_roi_btn = QPushButton("Toggle ROI")
        self.toggle_roi_btn.setFixedSize(100, 50)
        self.toggle_roi_btn.setStyleSheet("background-color: #3704e2; color: white;")
        self.toggle_roi_btn.clicked.connect(roi_interaction.toggle_roi)
        control_layout.addWidget(self.toggle_roi_btn)

        # ROI Type selector
        roi_type_layout = QVBoxLayout()
        roi_type_label = QLabel("ROI Type:")
        roi_type_label.setStyleSheet("color: white;")
        roi_type_layout.addWidget(roi_type_label)

        self.roi_type_combo = QComboBox()
        self.roi_type_combo.addItems(["polygon", "rectangle"])
        self.roi_type_combo.currentTextChanged.connect(roi_interaction.on_roi_type_changed)
        roi_type_layout.addWidget(self.roi_type_combo)

        roi_type_widget = QWidget()
        roi_type_widget.setLayout(roi_type_layout)
        control_layout.addWidget(roi_type_widget)

        # Add toggle tracking panel button
        self.toggle_tracker_btn = QPushButton("Toggle Tracker")
        self.toggle_tracker_btn.setFixedSize(120, 50)
        self.toggle_tracker_btn.setStyleSheet("background-color: #0711f0; color: white;")
        self.toggle_tracker_btn.clicked.connect(self.toggle_tracking_panel)
        control_layout.addWidget(self.toggle_tracker_btn)

        # Export button for object tracking reports
        self.export_btn = QPushButton("Export")
        self.export_btn.setFixedSize(100, 50)
        self.export_btn.setStyleSheet("background-color: #3f44b9; color: white;")
        self.export_btn.clicked.connect(self.export_tracked_objects)
        control_layout.addWidget(self.export_btn)

        # Add Clean Up Files button
        self.cleanup_btn = QPushButton("Clean Up Files")
        self.cleanup_btn.setFixedSize(120, 50)
        self.cleanup_btn.setStyleSheet("background-color: #3a6aaa; color: white;")
        self.cleanup_btn.clicked.connect(self.open_file_manager)
        control_layout.addWidget(self.cleanup_btn)

        # Add Exit button
        self.exit_btn = QPushButton("Exit")
        self.exit_btn.setFixedSize(100, 50)
        self.exit_btn.setStyleSheet("background-color: #aa3a3a; color: white;")
        self.exit_btn.clicked.connect(self.confirm_exit)
        control_layout.addWidget(self.exit_btn)

        main_layout.addWidget(control_frame)


        # Set up OpenCV window with wider width to accommodate tracking panel
        cv2.namedWindow("FOD Detection", cv2.WINDOW_NORMAL)
        cv2.resizeWindow("FOD Detection", 1630, 720)  # 1280 + 350 for panel width
        cv2.setWindowProperty("FOD Detection", cv2.WND_PROP_TOPMOST, 1)

        # Enhanced mouse callback with more events
        cv2.setMouseCallback("FOD Detection", roi_interaction.enhanced_mouse_callback)

        # Start update timer for UI
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_ui)
        self.timer.start(33)  # ~30 fps

        # Initialize processing state
        self.last_ui_update_time = 0
        self.ui_update_interval = 1.0 / 30.0  # 30 fps max for UI updates
        self.processing_thread = None
        self.ui_thread = None
        self.gps_thread = None
        self.tracking_thread = None
        self.running = True
        self.tracked_objects_window = None

        # Initialize the cropper with 20% overlap between adjacent crops
        self.cropper = Crop(target_size=1280, overlap_percent=10.0)
        self.crops = []
        
        # Flag to toggle crop visualization
        self.show_crop_visualization = False

        # Add this to your control buttons setup in __init__
        self.toggle_crop_vis_btn = QPushButton("Toggle Crop Vis")
        self.toggle_crop_vis_btn.setFixedSize(120, 50)
        self.toggle_crop_vis_btn.setStyleSheet("background-color: #0711f0; color: white;")
        self.toggle_crop_vis_btn.clicked.connect(self.toggle_crop_visualization)
        control_layout.addWidget(self.toggle_crop_vis_btn)


        # Start processing thread
        self.start_processing()

    def toggle_tracking_panel(self):
        """Toggle the tracking panel display"""
        self.show_tracking_panel = not self.show_tracking_panel
        print(f"Tracking panel: {'Enabled' if self.show_tracking_panel else 'Disabled'}")

    def toggle_crop_visualization(self):
        """Toggle the crop visualization display"""
        self.show_crop_visualization = not self.show_crop_visualization
        print(f"Crop visualization: {'Enabled' if self.show_crop_visualization else 'Disabled'}")
        

    def update_roi_status(self, status_text):
        """Update the ROI status label with current state"""
        self.roi_status_label.setText(f"ROI: {status_text}")

    def ui_show(self):
        # Variable to track if display is paused
        paused = False
        last_frame = None
        last_detections = None
        last_tracked_objects = None
        
        while self.running:
            try:
                # If not paused, get new data from queues
                if not paused:
                    detections = self.detections_queue_ui.get()
                    frame = self.frame_queue_ui.get()
                    tracked_objects = self.tracked_objects_queue_ui.get()
                    
                    # Store the latest data for when we're paused
                    last_frame = frame
                    last_detections = detections
                    last_tracked_objects = tracked_objects
                else:
                    # When paused, use the last captured data
                    frame = last_frame
                    detections = last_detections
                    tracked_objects = last_tracked_objects
                
                if not self.running:
                    break
                    
                # Process detections
                detection_text_parts = []
                
                # Process all detections first to build text information
                for detection in detections:
                    class_id = detection["class_id"]
                    confidence = detection["confidence"]
                    
                    # Get class name
                    class_name = self.detector.get_class_name(class_id)
                    detection["class_name"] = class_name
                    
                    # Add to detection text
                    label = f"{class_name}: {confidence:.2f}"
                    detection_text_parts.append(label)
                
                # After processing all detections, check if any are in the ROI
                triggering_detections = []
                for detection in detections:
                    if self.roi_manager and self.roi_manager.is_object_in_roi(detection["bbox"]):
                        triggering_detections.append(detection)
                        detection["triggered_alert"] = True
                
                # If any objects are in the ROI, trigger an alert with ALL detections
                if triggering_detections and self.alert_system:
                    trigger_names = [det["class_name"] for det in triggering_detections]
                    trigger_text = ", ".join(trigger_names)
                    
                    self.alert_active = True
                    self.alert_text = f"FOD Alert: {trigger_text} detected in ROI"
                    
                    self.alert_system.trigger_alert(frame, detections, "Camera view", triggering_detections, self.fps_string)
                
                # Update detection text
                if detection_text_parts:
                    self.detection_text = ", ".join(detection_text_parts)
                else:
                    self.detection_text = "No detections"
                    
                # Use the centralized annotation function
                frame_with_overlay = annotate_frame(
                    frame=frame,
                    detections=detections,
                    roi_manager=self.roi_manager,
                    alert_info=self.alert_text if self.alert_active else None,
                    include_timestamp=True,
                    fps_string=self.fps_string,
                    gps_string=self.gps_string
                )
                
                # Visualize crops on the original image if enabled
                if not self.show_crop_visualization:
                    visualization = frame_with_overlay
                else:
                    visualization = self.cropper.visualize_crops(frame_with_overlay, self.crops)
                    
                # Create display frame with or without tracking panel
                if self.show_tracking_panel and tracked_objects:
                    display_frame = create_tracking_panel(visualization, tracked_objects, panel_width=350)
                else:
                    display_frame = frame_with_overlay
                

                # Show frame in OpenCV window
                if self.running:  # Check again before showing
                    # Add "PAUSED" overlay if in paused state
                    if paused:
                        pause_text = "PAUSED - Press SPACE to resume"
                        text_size = cv2.getTextSize(pause_text, cv2.FONT_HERSHEY_SIMPLEX, 1, 2)[0]
                        text_x = (display_frame.shape[1] - text_size[0]) // 2
                        text_y = display_frame.shape[0] - 30
                        
                        # Draw semi-transparent overlay
                        overlay = display_frame.copy()
                        cv2.rectangle(overlay, (0, text_y - 30), (display_frame.shape[1], display_frame.shape[0]), 
                                     (0, 0, 0), -1)
                        cv2.addWeighted(overlay, 0.5, display_frame, 0.5, 0, display_frame)
                        
                        # Draw text
                        cv2.putText(display_frame, pause_text, (text_x, text_y),
                                  cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
                    
                    self.current_result_frame = display_frame

                    if self.save_frame_flag == 1:
                        display_frame = self.show_save_notification()

                    if self.is_shutdown_requested():
                        # Hiển thị cảnh báo trên màn hình
                        display_frame = self.show_shutdown_warning()

                    cv2.imshow("FOD Detection", display_frame)
                    
                    # Check for key presses
                    key = cv2.waitKey(1) & 0xFF
                    
                    # Toggle pause state when space key is pressed
                    if key == 32:  # Space key
                        paused = not paused
                        print(f"Display {'paused' if paused else 'resumed'}")
                    
                    # Check for ESC key to exit
                    elif key == 27:  # ESC key
                        self.running = False
                        break
                    
            except Exception as e:
                print(f"Error in ui showing process: {e}")
                import traceback
                traceback.print_exc()
                time.sleep(0.1)  # Sleep on error to avoid busy waiting



    def tracking_frames(self):
        # Dictionary to store detections with their timestamp
        persistent_detections = {}
        persistence_time = 0.1  # Keep detections for 1 second
        
        while self.running:
            try:
                # Get new detections and frame
                new_detections = self.detections_queue.get()
                frame_entry = self.frame_queue.get()

                if not self.running:
                    break

                frame = frame_entry['frame']
                current_timestamp = frame_entry['timestamp']

                # Add new detections to persistent detections dictionary
                for detection in new_detections:
                    # Create a unique identifier based on bbox coordinates and class_id
                    if 'bbox' in detection and 'class_id' in detection:
                        x1, y1, x2, y2 = detection['bbox']
                        class_id = detection['class_id']
                        # Create a unique ID using class and position (rounded to reduce minor variations)
                        detection_id = f"{class_id}_{round(x1)}_{round(y1)}_{round(x2)}_{round(y2)}"
                        persistent_detections[detection_id] = {
                            'detection': detection,
                            'timestamp': current_timestamp
                        }
                
                # Remove expired detections (older than 1 second)
                for detection_id in list(persistent_detections.keys()):
                    if (current_timestamp - persistent_detections[detection_id]['timestamp']) > persistence_time:
                        persistent_detections.pop(detection_id)
                
                # Combine all valid detections into a single list
                combined_detections = [data['detection'] for data in persistent_detections.values()]
                
                # Pass to UI for visualization
                self.frame_queue_ui.put(frame)
                self.detections_queue_ui.put(combined_detections)  # Show combined detections in UI
                
                # Update object tracker with combined detections (including persistent ones)
                tracked_objects = self.object_tracker.update(combined_detections, frame, current_timestamp, self.roi_manager)

                # Put tracked objects in queue for UI thread
                self.tracked_objects_queue_ui.put(tracked_objects)

            except Exception as e:
                print(f"Error in tracking processing: {e}")
                import traceback
                traceback.print_exc()
                time.sleep(0.1)  # Sleep on error to avoid busy waiting


    def _update_fps(self):
        """Update the FPS calculation"""
        self.frame_count += 1
        current_time = time.time()
        elapsed = current_time - self.fps_update_time
        
        # Update FPS every second
        if elapsed > 1.0:
            self.fps = self.frame_count / elapsed
            self.fps_update_time = current_time
            self.frame_count = 0

    # def process_frames(self):
    #     """Process video frames in a background thread"""
    #     while self.running:
    #         try:
    #             # Get frame from video processor
    #             frame, timestamp = self.video_processor.get_frame()

    #             if frame is None:
    #                 time.sleep(0.01)  # Short sleep to avoid busy waiting
    #                 continue

    #             if not self.running:
    #                 break

    #             # Run detection
    #             try:
    #                 detections, inference_time = self.detector.detect(frame)

    #                 # Update FPS
    #                 if inference_time > 0:
    #                     self.fps = 1.0 / inference_time

    #                 frame_entry = {"frame": frame, "timestamp": timestamp}
    #                 # Queue frame, detections
    #                 self.frame_queue.put(frame_entry)
    #                 self.detections_queue.put(copy.deepcopy(detections))

    #             except Exception as e:
    #                 print(f"Error in detection processing: {e}")
    #                 import traceback
    #                 traceback.print_exc()

    #                 # Still show the frame even if detection fails
    #                 cv2.imshow("FOD Detection", frame)
    #                 cv2.waitKey(1)

    #         except Exception as e:
    #             print(f"Error in frame processing: {e}")
    #             time.sleep(0.1)  # Sleep on error to avoid busy waiting

    # In the process_frames method of SimpleFODUI class

    def process_frames(self):
        """Process video frames in a background thread"""
        while self.running:
            try:
                # Get frame from video processor
                frame, timestamp = self.video_processor.get_frame()
                
                if frame is None:
                    time.sleep(0.01)  # Short sleep to avoid busy waiting
                    continue
                
                self.current_frame = frame

                if not self.running:
                    break
                
                self._update_fps()
                    
                # Generate crops from the frame
                # crops = self.cropper.generate_crops(frame)
                crop_robin = self.cropper.round_robin_generate_crop(frame)
                self.crops = [crop_robin]

                all_detections = []
                
                # Process each crop
                for crop_info in self.crops:
                    crop_img = crop_info['crop']
                    crop_bbox = crop_info['bbox']
                    
                    # Run detection on this crop
                    try:
                        detections, inference_time = self.detector.detect(crop_img)
                        
                        # Adjust detection coordinates to the original frame
                        for det in detections:
                            # Get coordinates relative to the crop
                            x1, y1, x2, y2 = det['bbox']
                            
                            # Translate to coordinates in the original frame
                            x1 += crop_bbox[0]
                            y1 += crop_bbox[1]
                            x2 += crop_bbox[0]
                            y2 += crop_bbox[1]
                            
                            # Update the detection with the new coordinates
                            det['bbox'] = (x1, y1, x2, y2)
                            
                            # Add to the combined detections list
                            all_detections.append(det)
                            
                    except Exception as e:
                        print(f"Error in detection processing: {e}")
                        import traceback
                        traceback.print_exc()
                
                
                frame_entry = {"frame": frame, "timestamp": timestamp}
                
                # Queue frame, detections
                self.frame_queue.put(frame_entry)
                self.detections_queue.put(copy.deepcopy(all_detections))
                    
            except Exception as e:
                print(f"Error in frame processing: {e}")
                time.sleep(0.1)  # Sleep on error to avoid busy waiting
                import traceback
                traceback.print_exc()  


    def start_processing(self):
        """Start video processing in a separate thread"""
        self.processing_thread = Thread(target=self.process_frames, daemon=True)
        self.processing_thread.start()
        self.tracking_thread = Thread(target=self.tracking_frames, daemon=True)
        self.tracking_thread.start()
        self.ui_thread = Thread(target=self.ui_show, daemon=True)
        self.ui_thread.start()
        self.gps_thread = Thread(target=self.gps_run, daemon=True)
        self.gps_thread.start()

    def gps_run(self):
        # Run GPS Collection
        self.gps_decoder.run()
            
    
    def update_ui(self):
        """Update Qt UI elements"""
        # Update FPS display
        if self.gps_decoder.gps_data:
            self.gps_string = self.gps_decoder.gps_string
        self.fps_string = f"Input FPS: {self.video_processor.actual_fps:.1f} - Processing FPS: {self.fps:.1f}"
        self.fps_label.setText(self.fps_string+" - "+self.gps_string)

        # Update detection info
        self.detection_label.setText(self.detection_text)

        # Update alert display if needed
        if self.alert_active:
            if not self.alert_frame.isVisible():
                self.alert_frame.setVisible(True)
                self.alert_label.setText(self.alert_text)

        # Check alert system
        if self.alert_system:
            alert = self.alert_system.get_current_alert()
            if alert:
                self.alert_active = True
                self.alert_text = f"FOD Alert: {alert['detection_info']}"
                self.alert_frame.setVisible(True)
                self.alert_label.setText(self.alert_text)

            self.alert_system.update()


    def dismiss_alert(self):
        """Dismiss the current alert"""
        self.alert_active = False
        self.alert_frame.setVisible(False)

    def confirm_exit(self):
        """Show confirmation dialog before exiting"""
        reply = QMessageBox.question(
            self,
            'Confirm Exit',
            'Are you sure you want to exit the application?',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            print("Safe exit initiated...")
            self.perform_cleanup()
            QApplication.quit()

    def perform_cleanup(self):
        """Perform thorough cleanup of all resources"""
        print("Performing comprehensive cleanup...")

        # Signal threads to stop
        self.running = False

        try:
            # Stop video processor
            if self.video_processor:
                print("Stopping video processor...")
                self.video_processor.stop()
                
            if self.gps_decoder:
                print("Stopping gps decoder...")
                self.gps_decoder.run_loop_stop()  

            # Stop alert system if it has a stop method
            if hasattr(self.alert_system, 'stop'):
                print("Stopping alert system...")
                self.alert_system.stop()

            # Clear queues to unblock threads
            self._clear_queue(self.frame_queue)
            self._clear_queue(self.frame_queue_ui)
            self._clear_queue(self.detections_queue)
            self._clear_queue(self.detections_queue_ui)
            self._clear_queue(self.tracked_objects_queue_ui)

            # Wait for threads to finish
            print("Waiting for threads to finish...")
            if self.processing_thread and self.processing_thread.is_alive():
                self.processing_thread.join(timeout=2.0)

            if self.tracking_thread and self.tracking_thread.is_alive():
                self.tracking_thread.join(timeout=2.0)

            if self.ui_thread and self.ui_thread.is_alive():
                self.ui_thread.join(timeout=2.0)
                
            if self.gps_thread and self.gps_thread.is_alive():
                self.gps_thread.join(timeout=2.0)

            # Stop timers
            if hasattr(self, 'timer') and self.timer.isActive():
                print("Stopping UI timer...")
                self.timer.stop()

            # Close OpenCV windows
            print("Closing OpenCV windows...")
            cv2.destroyAllWindows()

            # Release CUDA memory if available
            if torch.cuda.is_available():
                print("Releasing CUDA memory...")
                torch.cuda.empty_cache()

            # Clean detector resources if it has a cleanup method
            if hasattr(self.detector, '__del__'):
                print("Cleaning detector resources...")
                self.detector.__del__()

            # Force garbage collection
            print("Forcing garbage collection...")
            gc.collect()

            print("Cleanup completed successfully.")
        except Exception as e:
            print(f"Error during cleanup: {e}")
            import traceback
            traceback.print_exc()

    def _clear_queue(self, q):
        """Safely clear a queue to unblock threads"""
        try:
            while not q.empty():
                q.get_nowait()
        except:
            pass

    def closeEvent(self, event):
        """Handle window close event"""
        # Show confirmation dialog
        reply = QMessageBox.question(
            self,
            'Confirm Exit',
            'Are you sure you want to exit the application?',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            print("Application closing via window close button...")
            self.perform_cleanup()
            event.accept()
        else:
            event.ignore()

    def export_tracked_objects(self):
        """Open or update tracked objects window"""
        try:
            # Get the current tracked objects
            if not hasattr(self, 'object_tracker') or not self.object_tracker:
                print("No object tracker available")
                return

            tracked_objects = self.object_tracker.tracked_objects

            if not tracked_objects:
                # Show a message if no objects are being tracked
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.information(self, "No Objects",
                                        "No objects are currently being tracked.")
                return

            # Create the window if it doesn't exist
            if not self.tracked_objects_window:
                self.tracked_objects_window = TrackedObjectsWindow(
                    parent=self,
                    telegram_notifier=self.alert_system.telegram_notifier if hasattr(self, 'alert_system') else None
                )

            # Update the objects in the window
            self.tracked_objects_window.update_objects(tracked_objects)

            # Show the window if it's not already visible
            if not self.tracked_objects_window.isVisible():
                self.tracked_objects_window.show()

        except Exception as e:
            print(f"Error opening tracked objects window: {e}")
            import traceback
            traceback.print_exc()

    def open_file_manager(self):
        """Open the file manager window"""
        try:
            from modules.file_manager import FileManagerWindow
            file_manager = FileManagerWindow(self)
            file_manager.exec()
        except Exception as e:
            print(f"Error opening file manager: {e}")
            import traceback
            traceback.print_exc()

    def setup_gpio(self):
        """Thiết lập GPIO controller"""
        try:
            self.gpio_controller = GPIOButtonController()
            self.gpio_controller.set_save_callback(self.handle_save_button)
            self.gpio_controller.set_shutdown_callback(self.handle_shutdown_button)
            print("GPIO controller đã được khởi tạo thành công")
        except Exception as e:
            print(f"Lỗi khởi tạo GPIO: {e}")
    
    def handle_save_button(self):
        """Xử lý khi nút lưu được bấm"""
        print("Nút lưu ảnh được bấm!")
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            
            # Lưu ảnh gốc từ camera
            if self.current_frame is not None:
                original_filename = f"button_{timestamp}_original.png"
                original_path = os.path.join(self.fod_button_dir, original_filename)
                cv2.imwrite(original_path, self.current_frame)
                print(f"Đã lưu ảnh gốc: {original_path}")
            
            # Lưu ảnh kết quả detect
            if self.current_result_frame is not None:
                result_filename = f"button_{timestamp}_result.png"
                result_path = os.path.join(self.fod_button_dir, result_filename)
                cv2.imwrite(result_path, self.current_result_frame)
                print(f"Đã lưu ảnh kết quả: {result_path}")
            
            # Hiển thị thông báo trên màn hình (tùy chọn)
            self.save_frame_flag = 1
            
        except Exception as e:
            print(f"Lỗi khi lưu ảnh: {e}")

    
    def handle_shutdown_button(self):
        """Xử lý khi nút tắt máy được bấm"""
        print("Nút shutdown được bấm!")
        self.shutdown_requested = True
        
        # Đợi một chút rồi tắt máy
        import threading
        threading.Timer(3.0, self.shutdown_system).start()
    

    def show_save_notification(self):
        """Tạo hiệu ứng flash màn hình khi lưu ảnh"""
        if self.save_frame_flag_count > 3:
            self.save_frame_flag = None
            self.save_frame_flag_count = 0
        else:
            self.save_frame_flag_count += 1
        if self.current_result_frame is not None:
            # Tạo overlay trắng với opacity 70%
            flash_overlay = self.current_result_frame.copy()
            
            # Tạo màn hình trắng
            white_screen = np.ones_like(self.current_result_frame, dtype=np.uint8) * 255
            
            # Blend với opacity 70% (alpha = 0.7)
            flash_frame = cv2.addWeighted(
                self.current_result_frame, 0.3,  # Frame gốc với 30% opacity
                white_screen, 0.7,               # Màn trắng với 70% opacity  
                0                                # Gamma correction
            )
            
            return flash_frame

    
    def show_shutdown_warning(self):
        """Hiển thị cảnh báo tắt máy với overlay đỏ 70% opacity"""
        if self.current_result_frame is not None:
            # Tạo overlay đỏ
            red_overlay = np.zeros_like(self.current_result_frame)
            h, w = red_overlay.shape[:2]
            
            # Vẽ nền đỏ cho overlay
            cv2.rectangle(red_overlay, (0, 0), (w, h), (0, 0, 155), -1)
            
            # Kết hợp ảnh gốc với overlay đỏ
            blended_frame = cv2.addWeighted(
                self.current_result_frame, 0.5,  # Ảnh gốc 30%
                red_overlay, 0.5,                # Overlay đỏ 70%
                0
            )
            
            # Thêm text với viền đen để dễ đọc
            def add_text_with_border(img, text, pos, font, scale, color, thickness):
                # Viền đen
                cv2.putText(img, text, pos, font, scale, (0, 0, 0), thickness + 2)
                # Text chính
                cv2.putText(img, text, pos, font, scale, color, thickness)
            
            add_text_with_border(blended_frame, "DANG DUNG CHUONG TRINH....", 
                               (w//2 - 300, h//2 - 50), cv2.FONT_HERSHEY_SIMPLEX, 
                               1, (255, 255, 255), 2)
            add_text_with_border(blended_frame, "DANG TAT MAY!!", 
                               (w//2 - 150, h//2 + 50), cv2.FONT_HERSHEY_SIMPLEX, 
                               1, (255, 255, 255), 2)
            
            return blended_frame

    
    def shutdown_system(self):
        """Tắt hệ thống"""
        try:
            print("Đang tắt máy...")
            self.perform_cleanup()
            import subprocess
            subprocess.run(["shutdown", "-h", "now"])
            QApplication.quit()
        except Exception as e:
            print(f"Lỗi khi tắt máy: {e}")
    
    def update_frames(self, original_frame, result_frame):
        """Cập nhật frame hiện tại"""
        self.current_frame = original_frame.copy() if original_frame is not None else None
        self.current_result_frame = result_frame.copy() if result_frame is not None else None
    
    def is_shutdown_requested(self):
        """Kiểm tra xem có yêu cầu tắt máy không"""
        return self.shutdown_requested
    
    def cleanup(self):
        """Dọn dẹp tài nguyên"""
        if self.gpio_controller:
            self.gpio_controller.cleanup()
        print("UI Manager đã được dọn dẹp")


# Function to use in main.py as a drop-in replacement for UIManager
def create_simple_ui(video_processor, detector, roi_manager, alert_system, gps_decoder):
    app = QApplication.instance() or QApplication(sys.argv)

    ui = SimpleFODUI(video_processor, detector, roi_manager, alert_system, gps_decoder)
    ui.show()

    return app.exec()
