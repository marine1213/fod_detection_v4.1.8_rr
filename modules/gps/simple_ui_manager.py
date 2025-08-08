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


class SimpleFODUI(QMainWindow):
    """Simplified FOD Detection UI using Qt Widgets + OpenCV window"""

    def __init__(self, video_processor, detector, roi_manager, alert_system, gps_decoder):
        super().__init__()

        # Store references to modules
        self.video_processor = video_processor
        self.detector = detector
        self.roi_manager = roi_manager
        self.alert_system = alert_system
        self.gps_decoder = gps_decoder

        # Initialize object tracker with 90 frames (3 sec at 30fps) disappearance threshold
        self.object_tracker = ObjectTracker(max_disappeared=90, iou_threshold=0.3)
        self.show_tracking_panel = True  # Default to showing tracking panel

        # Initialize UI state
        self.fps = 0.0
        self.fps_string = "FPS:"
        self.detection_text = "No detections"
        self.roi_enabled = False
        self.roi_type = "polygon"
        self.alert_active = False
        self.alert_text = ""

        # Initialize Queue state
        self.frame_queue = Queue(maxsize=2)
        self.frame_queue_ui = Queue(maxsize=2)
        self.detections_queue = Queue(maxsize=2)
        self.detections_queue_ui = Queue(maxsize=2)
        self.tracked_objects_queue_ui = Queue(maxsize=2)

        # Set up UI
        self.setWindowTitle("FOD Detection System")
        self.setMinimumSize(800, 200)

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

        # ROI Control buttons
        self.define_roi_btn = QPushButton("Define ROI")
        self.define_roi_btn.setFixedSize(100, 50)
        self.define_roi_btn.setStyleSheet("background-color: #3704e2; color: white;")
        self.define_roi_btn.clicked.connect(self.reset_roi)
        control_layout.addWidget(self.define_roi_btn)

        self.edit_roi_btn = QPushButton("Edit ROI")
        self.edit_roi_btn.setFixedSize(100, 50)
        self.edit_roi_btn.setStyleSheet("background-color: #3704e2; color: white;")
        self.edit_roi_btn.clicked.connect(self.edit_roi)
        control_layout.addWidget(self.edit_roi_btn)

        self.delete_point_btn = QPushButton("Delete Point")
        self.delete_point_btn.setFixedSize(120, 50)
        self.delete_point_btn.setStyleSheet("background-color: #3704e2; color: white;")
        self.delete_point_btn.clicked.connect(self.delete_selected_point)
        control_layout.addWidget(self.delete_point_btn)

        # Add complete ROI button for polygon
        self.complete_roi_btn = QPushButton("Complete ROI")
        self.complete_roi_btn.setFixedSize(120, 50)
        self.complete_roi_btn.setStyleSheet("background-color: #3704e2; color: white;")
        self.complete_roi_btn.clicked.connect(self.complete_roi)
        control_layout.addWidget(self.complete_roi_btn)

        self.toggle_roi_btn = QPushButton("Toggle ROI")
        self.toggle_roi_btn.setFixedSize(100, 50)
        self.toggle_roi_btn.setStyleSheet("background-color: #3704e2; color: white;")
        self.toggle_roi_btn.clicked.connect(self.toggle_roi)
        control_layout.addWidget(self.toggle_roi_btn)

        # ROI Type selector
        roi_type_layout = QVBoxLayout()
        roi_type_label = QLabel("ROI Type:")
        roi_type_label.setStyleSheet("color: white;")
        roi_type_layout.addWidget(roi_type_label)

        self.roi_type_combo = QComboBox()
        self.roi_type_combo.addItems(["polygon", "rectangle"])
        self.roi_type_combo.currentTextChanged.connect(self.on_roi_type_changed)
        roi_type_layout.addWidget(self.roi_type_combo)

        roi_type_widget = QWidget()
        roi_type_widget.setLayout(roi_type_layout)
        control_layout.addWidget(roi_type_widget)

        # Add status label for user feedback
        self.roi_status_label = QLabel("ROI: Inactive")
        self.roi_status_label.setStyleSheet("color: white; font-size: 14px;")
        control_layout.addWidget(self.roi_status_label)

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

        gps_panel = QFrame()
        gps_panel.setFrameShape(QFrame.StyledPanel)
        gps_panel.setStyleSheet("background-color: #2a2a2a; border-radius: 5px;")
        gps_layout = QVBoxLayout(gps_panel)
        gps_layout.setContentsMargins(5, 5, 5, 5)

        # Add GPS header
        gps_header = QLabel("GPS Status")
        gps_header.setStyleSheet("color: white; font-weight: bold;")
        gps_layout.addWidget(gps_header)

        # Add GPS status label
        self.gps_status_label = QLabel("Initializing...")
        self.gps_status_label.setStyleSheet("color: #888888;")
        gps_layout.addWidget(self.gps_status_label)

        # Add GPS coordinates label
        self.gps_coords_label = QLabel("Coordinates: Waiting for fix")
        self.gps_coords_label.setStyleSheet("color: #888888;")
        gps_layout.addWidget(self.gps_coords_label)

        # Add GPS debug button
        self.gps_debug_btn = QPushButton("GPS Debug")
        self.gps_debug_btn.setFixedSize(80, 30)
        self.gps_debug_btn.setStyleSheet("background-color: #3a3a3a; color: white;")
        self.gps_debug_btn.clicked.connect(self.show_gps_debug)
        gps_layout.addWidget(self.gps_debug_btn)

        # Add the GPS panel to the control layout
        control_layout.addWidget(gps_panel)

        # Set up OpenCV window with wider width to accommodate tracking panel
        cv2.namedWindow("FOD Detection", cv2.WINDOW_NORMAL)
        cv2.resizeWindow("FOD Detection", 1630, 720)  # 1280 + 350 for panel width

        # Initialize mouse state tracking
        self.mouse_down = False
        self.roi_drag_mode = False
        self.point_drag_mode = False
        self.last_mouse_pos = (0, 0)

        # Enhanced mouse callback with more events
        cv2.setMouseCallback("FOD Detection", self.enhanced_mouse_callback)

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

        # Start processing thread
        self.start_processing()

    def toggle_tracking_panel(self):
        """Toggle the tracking panel display"""
        self.show_tracking_panel = not self.show_tracking_panel
        print(f"Tracking panel: {'Enabled' if self.show_tracking_panel else 'Disabled'}")

    def ui_show(self):
        # check dieu kien dau vao, kiem tra lock
        while self.running:
            try:
                detections = self.detections_queue_ui.get()
                frame = self.frame_queue_ui.get()
                tracked_objects = self.tracked_objects_queue_ui.get()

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
                        # Mark this detection as a trigger
                        detection["triggered_alert"] = True

                # If any objects are in the ROI, trigger an alert with ALL detections
                if triggering_detections and self.alert_system:
                    # Get the names of triggering objects for the alert text
                    trigger_names = [det["class_name"] for det in triggering_detections]
                    trigger_text = ", ".join(trigger_names)

                    # Update alert state
                    self.alert_active = True
                    self.alert_text = f"FOD Alert: {trigger_text} detected in ROI"

                    # Pass ALL detections to the alert system
                    self.alert_system.trigger_alert(frame, detections, "Camera view", triggering_detections,
                                                    self.fps_string)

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
                    fps_string=self.fps_string
                )

                # Create display frame with or without tracking panel
                if self.show_tracking_panel and tracked_objects:
                    display_frame = create_tracking_panel(frame_with_overlay, tracked_objects, panel_width=350)
                else:
                    display_frame = frame_with_overlay

                # Show frame in OpenCV window
                if self.running:  # Check again before showing
                    cv2.imshow("FOD Detection", display_frame)
                    cv2.waitKey(1)

            except Exception as e:
                print(f"Error in ui showing process: {e}")
                import traceback
                traceback.print_exc()
                time.sleep(0.1)  # Sleep on error to avoid busy waiting

    def tracking_frames(self):
        # check dieu kien dau vao, kiem tra lock
        while self.running:
            try:
                # with self.detections_lock:
                detections = self.detections_queue.get()
                frame_entry = self.frame_queue.get()

                if not self.running:
                    break

                frame = frame_entry['frame']
                timestamp = frame_entry['timestamp']

                self.frame_queue_ui.put(frame)
                self.detections_queue_ui.put(detections)

                # Update object tracker with new detections
                tracked_objects = self.object_tracker.update(detections, frame, timestamp, self.roi_manager)

                # Emit signal to update tracking panel in the UI thread
                self.tracked_objects_queue_ui.put(tracked_objects)

            except Exception as e:
                print(f"Error in tracking processing: {e}")
                import traceback
                traceback.print_exc()
                time.sleep(0.1)  # Sleep on error to avoid busy waiting

    def process_frames(self):
        """Process video frames in a background thread"""
        while self.running:
            try:
                # Get frame from video processor
                frame, timestamp = self.video_processor.get_frame()

                if frame is None:
                    time.sleep(0.01)  # Short sleep to avoid busy waiting
                    continue

                if not self.running:
                    break

                # Run detection
                try:
                    detections, inference_time = self.detector.detect(frame)

                    # Update FPS
                    if inference_time > 0:
                        self.fps = 1.0 / inference_time

                    frame_entry = {"frame": frame, "timestamp": timestamp}
                    # Queue frame, detections
                    self.frame_queue.put(frame_entry)
                    self.detections_queue.put(copy.deepcopy(detections))

                except Exception as e:
                    print(f"Error in detection processing: {e}")
                    import traceback
                    traceback.print_exc()

                    # Still show the frame even if detection fails
                    cv2.imshow("FOD Detection", frame)
                    cv2.waitKey(1)

            except Exception as e:
                print(f"Error in frame processing: {e}")
                time.sleep(0.1)  # Sleep on error to avoid busy waiting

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
        self.fps_string = f"Actual FPS: {self.video_processor.actual_fps:.1f} - Inference FPS: {self.fps:.1f}"
        self.fps_label.setText(self.fps_string)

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

            # Update GPS status with more detailed information
            if hasattr(self.alert_system, 'gps_manager') and self.alert_system.gps_manager:
                gps_manager = self.alert_system.gps_manager

                if gps_manager.connection_error:
                    # Connection error
                    self.gps_status_label.setText(f"Error: {gps_manager.connection_error[:30]}...")
                    self.gps_status_label.setStyleSheet("color: #ff5555; font-weight: bold;")  # Red for error
                    self.gps_coords_label.setText("Coordinates: Not available")
                    self.gps_coords_label.setStyleSheet("color: #888888;")

                elif gps_manager.has_valid_location():
                    # Has valid GPS fix
                    gps_info = gps_manager.get_location_dict()
                    lat = gps_info.get('latitude')
                    lon = gps_info.get('longitude')

                    # Update status to showing active
                    self.gps_status_label.setText("Status: Active (GPS Fix)")
                    self.gps_status_label.setStyleSheet("color: #00ff00; font-weight: bold;")  # Green for active

                    # Update coordinates
                    self.gps_coords_label.setText(f"Coordinates: {lat:.6f}, {lon:.6f}")
                    self.gps_coords_label.setStyleSheet("color: #00ff00;")  # Green for active

                else:
                    # GPS connected but no fix yet
                    self.gps_status_label.setText("Status: Waiting for GPS fix")
                    self.gps_status_label.setStyleSheet("color: #ffaa00;")  # Orange for waiting
                    self.gps_coords_label.setText("Coordinates: Acquiring signal...")
                    self.gps_coords_label.setStyleSheet("color: #ffaa00;")  # Orange for waiting
            else:
                # No GPS manager
                self.gps_status_label.setText("Status: Not available")
                self.gps_status_label.setStyleSheet("color: #888888;")  # Gray for inactive
                self.gps_coords_label.setText("Coordinates: Not available")
                self.gps_coords_label.setStyleSheet("color: #888888;")  # Gray for inactive

    def mouse_callback(self, event, x, y, flags, param):
        """Handle mouse events for ROI definition"""
        if not self.roi_manager:
            return

        if event == cv2.EVENT_LBUTTONDOWN:
            # Add ROI point
            self.roi_manager.add_point(x, y)
            print(f"ROI point added at ({x}, {y})")

            # If rectangle and 2 points added, complete automatically
            if self.roi_manager.roi_type == "rectangle" and len(self.roi_manager.roi_points) == 2:
                self.roi_manager.complete_roi()
                self.roi_enabled = self.roi_manager.roi_enabled

    def reset_roi(self):
        """Start drawing a new ROI"""
        if self.roi_manager:
            self.roi_manager.start_drawing()
            self.roi_enabled = False
            self.update_roi_status("Drawing new ROI - click to add points")

    def edit_roi(self):
        """Enter ROI editing mode"""
        if self.roi_manager and self.roi_manager.roi_complete:
            # Toggle between viewing and editing
            if not self.roi_manager.drawing_mode:
                self.update_roi_status("ROI edit mode - drag points to move, right-click to delete")
            else:
                self.roi_manager.drawing_mode = False
                self.update_roi_status("ROI view mode")

    def toggle_roi(self):
        """Toggle ROI on/off"""
        if self.roi_manager:
            self.roi_enabled = self.roi_manager.toggle_roi()

    def complete_roi(self):
        """Complete the current ROI drawing"""
        if self.roi_manager and self.roi_manager.drawing_mode:
            if self.roi_manager.complete_roi():
                self.roi_enabled = self.roi_manager.roi_enabled
                self.update_roi_status("ROI completed")
            else:
                self.update_roi_status("Cannot complete ROI - need at least 3 points for polygon")

    def delete_selected_point(self):
        """Delete the currently selected point in the ROI"""
        if self.roi_manager and self.roi_manager.selected_point_index >= 0:
            idx = self.roi_manager.selected_point_index
            if self.roi_manager.delete_selected_point():
                self.update_roi_status(f"Deleted point {idx}")
            else:
                self.update_roi_status("Cannot delete point - minimum points required")

    def update_roi_status(self, status_text):
        """Update the ROI status label with current state"""
        self.roi_status_label.setText(f"ROI: {status_text}")

    def on_roi_type_changed(self, roi_type):
        """Handle ROI type change"""
        if self.roi_manager:
            self.roi_manager.set_roi_type(roi_type)
            self.roi_type = roi_type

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

    def enhanced_mouse_callback(self, event, x, y, flags, param):
        """Enhanced mouse callback with drag support and visual feedback"""
        if not self.roi_manager:
            return

        # Update last mouse position for line preview
        self.last_mouse_pos = (x, y)
        self.roi_manager.last_mouse_pos = (x, y)

        # Mouse down - start potential drag or select point
        if event == cv2.EVENT_LBUTTONDOWN:
            self.mouse_down = True

            # Priority 1: Check if we're clicking on a point (for selection/dragging)
            if self.roi_manager.roi_complete:
                if self.roi_manager.select_point(x, y, distance_threshold=10):
                    self.point_drag_mode = True
                    self.update_roi_status(f"Dragging point {self.roi_manager.selected_point_index}")
                    return

            # Priority 2: Check if we're clicking on an edge (for dragging entire ROI)
            if self.roi_manager.roi_complete and self.roi_manager.is_point_near_roi(x, y):
                if self.roi_manager.start_roi_drag(x, y):
                    self.roi_drag_mode = True
                    self.update_roi_status("Dragging entire ROI")
                    return

            # Priority 3: Add a new point (only in drawing mode)
            if self.roi_manager.drawing_mode and not self.roi_manager.roi_complete:
                if self.roi_manager.add_point(x, y):
                    self.update_roi_status(f"Added point {len(self.roi_manager.roi_points) - 1}")

                    # Auto-complete rectangle if we have 2 points
                    if self.roi_manager.roi_type == "rectangle" and len(self.roi_manager.roi_points) == 2:
                        self.roi_manager.complete_roi()
                        self.roi_enabled = self.roi_manager.roi_enabled
                        self.update_roi_status("Rectangle ROI completed")

        # Mouse move - update hover state or handle dragging
        elif event == cv2.EVENT_MOUSEMOVE:
            # Update hover state for point selection
            if not self.mouse_down and self.roi_manager.roi_complete:
                # Find if we're hovering over a point
                hover_found = False
                for i, point in enumerate(self.roi_manager.roi_points):
                    dist = np.sqrt((point[0] - x) ** 2 + (point[1] - y) ** 2)
                    if dist < 10:  # Hover threshold
                        self.roi_manager.hover_point_index = i
                        hover_found = True
                        self.update_roi_status(f"Hover point {i}")
                        break

                if not hover_found:
                    self.roi_manager.hover_point_index = -1

                    # Check if hovering near edge
                    if self.roi_manager.is_point_near_roi(x, y):
                        self.update_roi_status("Hover ROI edge (click to drag)")
                    else:
                        self.update_roi_status("ROI active")

            # Handle point dragging
            if self.mouse_down and self.point_drag_mode:
                self.roi_manager.move_selected_point(x, y)

            # Handle entire ROI dragging
            elif self.mouse_down and self.roi_drag_mode:
                self.roi_manager.drag_roi_to(x, y)

            # Preview line in drawing mode
            elif self.roi_manager.drawing_mode and len(self.roi_manager.roi_points) > 0:
                self.update_roi_status(f"Drawing ROI - Click to add point")

        # Mouse up - end dragging operations
        elif event == cv2.EVENT_LBUTTONUP:
            self.mouse_down = False

            if self.point_drag_mode:
                self.point_drag_mode = False
                self.update_roi_status("Point moved")

            if self.roi_drag_mode:
                self.roi_manager.stop_roi_drag()
                self.roi_drag_mode = False
                self.update_roi_status("ROI moved")

        # Right click - context-sensitive operations
        elif event == cv2.EVENT_RBUTTONDOWN:
            # If in drawing mode with polygon, complete the polygon
            if self.roi_manager.drawing_mode and self.roi_manager.roi_type == "polygon" and len(
                    self.roi_manager.roi_points) >= 3:
                self.roi_manager.complete_roi()
                self.roi_enabled = self.roi_manager.roi_enabled
                self.update_roi_status("Polygon ROI completed (right-click)")

            # If ROI complete and hovering over point, delete it
            elif self.roi_manager.roi_complete and self.roi_manager.hover_point_index >= 0:
                if len(self.roi_manager.roi_points) > 3 or self.roi_manager.roi_type == "rectangle":
                    idx = self.roi_manager.hover_point_index
                    if self.roi_manager.delete_selected_point():
                        self.update_roi_status(f"Deleted point {idx}")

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

    def show_gps_debug(self):
        """Show GPS debug information dialog"""
        if not hasattr(self.alert_system, 'gps_manager') or not self.alert_system.gps_manager:
            QMessageBox.warning(self, "GPS Debug", "GPS manager is not available")
            return

        # Get GPS status info
        gps_status = self.alert_system.gps_manager.get_status()

        # Create debug message
        debug_msg = (
            f"GPS Status: {gps_status['connection']}\n"
            f"Has Fix: {gps_status['has_fix']}\n"
            f"Port: {gps_status['port']}\n"
            f"Last Update: {gps_status['last_update']}\n"
            f"Last Command: {gps_status['last_command']}\n\n"
            f"Error: {gps_status['error'] or 'None'}\n\n"
            f"Last Response:\n{gps_status['last_response']}"
        )

        # Show dialog
        QMessageBox.information(self, "GPS Debug Information", debug_msg)

        # Ask if user wants to run the diagnostic
        reply = QMessageBox.question(
            self,
            "GPS Diagnostic",
            "Do you want to run a full GPS diagnostic?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            # Run diagnostic
            results = self.alert_system.gps_manager.run_diagnostic()
            QMessageBox.information(self, "GPS Diagnostic Results", "\n".join(results))

# Function to use in main.py as a drop-in replacement for UIManager
def create_simple_ui(video_processor, detector, roi_manager, alert_system, gps_decoder):
    app = QApplication.instance() or QApplication(sys.argv)

    ui = SimpleFODUI(video_processor, detector, roi_manager, alert_system, gps_decoder)
    ui.show()

    return app.exec()
