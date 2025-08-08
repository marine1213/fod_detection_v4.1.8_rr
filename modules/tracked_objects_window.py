# modules/tracked_objects_window.py
from PySide6.QtCore import Qt, Signal, Slot, QSize
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QWidget, QCheckBox, QFrame, QSizePolicy,
    QProgressBar, QMessageBox, QGridLayout
)
from PySide6.QtGui import QPixmap, QImage, QFont, QColor
import cv2
import numpy as np
import time
import logging
from modules.report_generator import ReportGenerator

# Configure logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger('TrackedObjectsWindow')


class TrackedObjectsWindow(QDialog):
    """Window for managing tracked objects and generating reports"""

    def __init__(self, parent=None, telegram_notifier=None):
        super().__init__(parent)

        # Store telegram notifier for sending reports
        self.telegram_notifier = telegram_notifier

        # Initialize report generator
        self.report_generator = ReportGenerator(telegram_notifier)

        # Initialize state
        self.tracked_objects = {}
        self.object_checkboxes = {}

        # Set up UI
        self.setWindowTitle("Tracked Objects")
        self.setMinimumSize(800, 600)

        # Main layout
        main_layout = QVBoxLayout(self)

        # Header with buttons
        header_layout = QHBoxLayout()

        # Report button
        self.gen_report_btn = QPushButton("Generate Report")
        self.gen_report_btn.setMinimumHeight(40)
        self.gen_report_btn.clicked.connect(self.generate_report)
        header_layout.addWidget(self.gen_report_btn)

        # Send to Telegram button
        self.send_telegram_btn = QPushButton("Send to Telegram")
        self.send_telegram_btn.setMinimumHeight(40)
        self.send_telegram_btn.clicked.connect(self.send_report_to_telegram)
        self.send_telegram_btn.setEnabled(False)  # Disabled until report is generated
        header_layout.addWidget(self.send_telegram_btn)

        # Select All button
        self.select_all_btn = QPushButton("Select All")
        self.select_all_btn.setMinimumHeight(40)
        self.select_all_btn.clicked.connect(self.select_all_objects)
        header_layout.addWidget(self.select_all_btn)

        # Deselect All button (additional useful feature)
        self.deselect_all_btn = QPushButton("Deselect All")
        self.deselect_all_btn.setMinimumHeight(40)
        self.deselect_all_btn.clicked.connect(self.deselect_all_objects)
        header_layout.addWidget(self.deselect_all_btn)

        main_layout.addLayout(header_layout)

        # Status label
        self.status_label = QLabel("No objects available")
        self.status_label.setStyleSheet("font-size: 14px; color: #888888;")
        self.status_label.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(self.status_label)

        # Progress bar (hidden by default)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)

        # Scroll area for objects
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setMinimumHeight(400)

        # Container for scroll area content
        self.scroll_content = QWidget()
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_area.setWidget(self.scroll_content)

        main_layout.addWidget(self.scroll_area)

        # Initial setup
        self.last_report_path = None

        logger.info("Tracked Objects Window initialized")

    def update_objects(self, tracked_objects):
        """Update the list of tracked objects"""
        self.tracked_objects = tracked_objects
        self.refresh_object_list()

    def refresh_object_list(self):
        """Refresh the object list in the UI"""
        # Clear existing layout
        while self.scroll_layout.count():
            item = self.scroll_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        # Reset checkboxes dict
        self.object_checkboxes = {}

        if not self.tracked_objects:
            self.status_label.setText("No objects available")
            return

        # Update status
        self.status_label.setText(f"Found {len(self.tracked_objects)} tracked objects")

        # Add objects to scroll area
        for obj_id, obj in self.tracked_objects.items():
            try:
                # Create frame for this object
                obj_frame = QFrame()
                obj_frame.setFrameShape(QFrame.StyledPanel)
                obj_frame.setStyleSheet("background-color: #5d5214; margin-bottom: 10px;")

                obj_layout = QHBoxLayout(obj_frame)

                # Checkbox for selection
                checkbox = QCheckBox()
                checkbox.setChecked(True)  # Default to selected
                checkbox.setStyleSheet("color: #2bfd30;")
                self.object_checkboxes[obj_id] = checkbox
                obj_layout.addWidget(checkbox)

                # Image thumbnail if available
                if (hasattr(obj, 'crop') and obj.crop is not None and
                        isinstance(obj.crop, np.ndarray) and obj.crop.size > 0):
                    try:
                        # Convert OpenCV BGR to RGB for Qt
                        rgb_crop = cv2.cvtColor(obj.crop, cv2.COLOR_BGR2RGB)
                        h, w, ch = rgb_crop.shape
                        qt_img = QImage(rgb_crop.data, w, h, w * ch, QImage.Format_RGB888)

                        # Create pixmap and scale to thumbnail size
                        pixmap = QPixmap.fromImage(qt_img)
                        pixmap = pixmap.scaled(100, 80, Qt.KeepAspectRatio)

                        # Add to layout
                        img_label = QLabel()
                        img_label.setPixmap(pixmap)
                        img_label.setFixedSize(QSize(120, 100))
                        img_label.setAlignment(Qt.AlignCenter)
                        obj_layout.addWidget(img_label)
                    except Exception as img_error:
                        logger.error(f"Error displaying image for object {obj_id}: {img_error}")
                        # Fall back to "No Image" label
                        no_img_label = QLabel("Image Error")
                        no_img_label.setStyleSheet("color: #ff5555;")
                        no_img_label.setFixedSize(QSize(120, 100))
                        no_img_label.setAlignment(Qt.AlignCenter)
                        obj_layout.addWidget(no_img_label)
                else:
                    # No image available
                    no_img_label = QLabel("No Image")
                    no_img_label.setStyleSheet("color: #888888;")
                    no_img_label.setFixedSize(QSize(120, 100))
                    no_img_label.setAlignment(Qt.AlignCenter)
                    obj_layout.addWidget(no_img_label)

                # Object info
                info_layout = QVBoxLayout()

                # ID and class
                id_class_label = QLabel(f"ID: {obj_id} - {obj.class_name}")
                id_class_label.setStyleSheet("color: white; font-weight: bold; font-size: 14px;")
                info_layout.addWidget(id_class_label)

                # Confidence
                conf_label = QLabel(f"Confidence: {obj.confidence:.2f}")
                conf_label.setStyleSheet("color: #cccccc;")
                info_layout.addWidget(conf_label)

                # Detection time
                detect_time = time.strftime('%H:%M:%S', time.localtime(obj.first_detected_time))
                time_label = QLabel(f"Detected: {detect_time}, Lifetime: {obj.get_lifetime():.1f}s")
                time_label.setStyleSheet("color: #cccccc;")
                info_layout.addWidget(time_label)

                # ROI status with color indicator
                roi_label = QLabel("In ROI: " + ("Yes" if obj.is_in_roi else "No"))
                roi_label.setStyleSheet(
                    "color: #ff5555; font-weight: bold;" if obj.is_in_roi else "color: #cccccc;"
                )
                info_layout.addWidget(roi_label)

                obj_layout.addLayout(info_layout)
                obj_layout.addStretch()

                # Add to scroll area
                self.scroll_layout.addWidget(obj_frame)
            except Exception as e:
                logger.error(f"Error adding object {obj_id} to list: {e}")
                # Add an error entry instead
                error_widget = QLabel(f"Error displaying object {obj_id}: {str(e)}")
                error_widget.setStyleSheet("color: #ff5555;")
                self.scroll_layout.addWidget(error_widget)

        # Add stretch at the end to push all items to the top
        self.scroll_layout.addStretch()

    def select_all_objects(self):
        """Select all objects in the list"""
        for checkbox in self.object_checkboxes.values():
            checkbox.setChecked(True)

    def deselect_all_objects(self):
        """Deselect all objects in the list"""
        for checkbox in self.object_checkboxes.values():
            checkbox.setChecked(False)

    def get_selected_objects(self):
        """Get list of currently selected object IDs"""
        return [obj_id for obj_id, checkbox in self.object_checkboxes.items()
                if checkbox.isChecked()]

    def generate_report(self):
        """Generate PDF report for selected objects"""
        selected_ids = self.get_selected_objects()

        if not selected_ids:
            QMessageBox.warning(self, "No Selection",
                                "Please select at least one object for the report.")
            return

        # Show progress
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(10)
        self.gen_report_btn.setEnabled(False)
        self.status_label.setText("Generating report...")

        try:
            logger.info(f"Generating report for {len(selected_ids)} objects")

            # Generate the report
            self.progress_bar.setValue(50)
            report_path = self.report_generator.generate_report(
                self.tracked_objects, selected_ids)

            if report_path:
                self.last_report_path = report_path
                self.send_telegram_btn.setEnabled(True)
                self.status_label.setText(f"Report generated: {report_path}")
                self.progress_bar.setValue(100)

                # Show success message
                QMessageBox.information(self, "Report Generated",
                                        f"Report saved to: {report_path}")
            else:
                self.status_label.setText("Failed to generate report")
                self.progress_bar.setValue(0)

                # Show error message
                QMessageBox.critical(self, "Report Generation Failed",
                                     "Unable to generate the report. Check the logs for details.")

        except Exception as e:
            logger.error(f"Error generating report: {e}", exc_info=True)
            self.status_label.setText(f"Error: {str(e)}")
            self.progress_bar.setValue(0)

            # Show error message
            QMessageBox.critical(self, "Error", f"Error generating report: {str(e)}")

        finally:
            # Reset UI
            self.progress_bar.setVisible(False)
            self.gen_report_btn.setEnabled(True)

    def send_report_to_telegram(self):
        """Send the generated report via Telegram"""
        if not self.last_report_path:
            QMessageBox.warning(self, "No Report",
                                "Please generate a report first.")
            return

        if not self.telegram_notifier:
            QMessageBox.warning(self, "Telegram Not Available",
                                "Telegram notification is not available.")
            return

        # Show progress
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(10)
        self.send_telegram_btn.setEnabled(False)
        self.status_label.setText("Sending report via Telegram...")

        try:
            # Send the report
            self.progress_bar.setValue(50)
            success = self.report_generator.send_report_via_telegram(self.last_report_path)

            if success:
                self.progress_bar.setValue(100)
                self.status_label.setText("Report sent to Telegram")

                # Show success message
                QMessageBox.information(self, "Report Sent",
                                        "The report has been sent via Telegram.")
            else:
                self.status_label.setText("Failed to send report")
                self.progress_bar.setValue(0)

                # Show error message
                QMessageBox.critical(self, "Send Failed",
                                     "Unable to send the report via Telegram.")

        except Exception as e:
            logger.error(f"Error sending report: {e}", exc_info=True)
            self.status_label.setText(f"Error: {str(e)}")
            self.progress_bar.setValue(0)

            # Show error message
            QMessageBox.critical(self, "Error", f"Error sending report: {str(e)}")

        finally:
            # Reset UI
            self.progress_bar.setVisible(False)
            self.send_telegram_btn.setEnabled(True)
