# modules/file_manager.py
from PySide6.QtCore import Qt, Signal, Slot, QSize
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QWidget, QCheckBox, QFrame, QSizePolicy,
    QProgressBar, QMessageBox, QGridLayout, QFileDialog, QGroupBox
)
from PySide6.QtGui import QFont, QIcon
import os
import shutil
import time
import logging
import sys
import subprocess
from datetime import datetime
from pathlib import Path
from config import TEMP_IMAGE_DIR, PERMANENT_IMAGE_DIR

# Configure logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger('FileManager')


class FileItem:
    """Represents a file with its properties and selection state"""

    def __init__(self, path, category):
        self.path = Path(path)
        self.name = self.path.name
        self.category = category
        self.size = self.path.stat().st_size
        self.mtime = self.path.stat().st_mtime
        self.selected = False

    def format_size(self):
        """Format file size in human-readable format"""
        size = self.size
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.2f} {unit}"
            size /= 1024.0
        return f"{size:.2f} TB"

    def format_date(self):
        """Format modification time as a readable date"""
        return datetime.fromtimestamp(self.mtime).strftime("%Y-%m-%d %H:%M:%S")


class FileManagerWindow(QDialog):
    """Window for managing files created by the application"""

    def __init__(self, parent=None):
        super().__init__(parent)

        # Initialize state
        self.files = []
        self.file_checkboxes = {}
        self.category_groups = {}
        self.category_checkboxes = {}

        # Set up UI
        self.setWindowTitle("File Manager")
        self.setMinimumSize(900, 700)

        # Main layout
        main_layout = QVBoxLayout(self)

        # Header with title
        header_frame = QFrame()
        header_frame.setFrameShape(QFrame.StyledPanel)
        header_frame.setStyleSheet("background-color: #2a2a2a;")
        header_layout = QHBoxLayout(header_frame)

        title_label = QLabel("FOD Detection System - File Manager")
        title_label.setStyleSheet("color: white; font-size: 18px; font-weight: bold;")
        header_layout.addWidget(title_label)

        main_layout.addWidget(header_frame)

        # Button panel with controls
        button_panel = QFrame()
        button_panel.setFrameShape(QFrame.StyledPanel)
        button_panel.setStyleSheet("background-color: #333333;")
        button_layout = QHBoxLayout(button_panel)

        # Button styles
        button_style = "font-size: 14px; padding: 8px 16px; min-width: 120px;"
        danger_style = button_style + "background-color: #aa3a3a; color: white;"
        primary_style = button_style + "background-color: #3a6aaa; color: white;"

        # Select All button
        self.select_all_btn = QPushButton("Select All")
        self.select_all_btn.setMinimumHeight(40)
        self.select_all_btn.setStyleSheet(button_style)
        self.select_all_btn.clicked.connect(self.select_all_files)
        button_layout.addWidget(self.select_all_btn)

        # Deselect button
        self.deselect_btn = QPushButton("Deselect")
        self.deselect_btn.setMinimumHeight(40)
        self.deselect_btn.setStyleSheet(button_style)
        self.deselect_btn.clicked.connect(self.deselect_all_files)
        button_layout.addWidget(self.deselect_btn)

        # Delete button
        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setMinimumHeight(40)
        self.delete_btn.setStyleSheet(danger_style)
        self.delete_btn.clicked.connect(self.delete_selected_files)
        button_layout.addWidget(self.delete_btn)

        # Export to USB button
        self.export_btn = QPushButton("Export to USB")
        self.export_btn.setMinimumHeight(40)
        self.export_btn.setStyleSheet(primary_style)
        self.export_btn.clicked.connect(self.export_to_usb)
        button_layout.addWidget(self.export_btn)

        # Refresh button
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setMinimumHeight(40)
        self.refresh_btn.setStyleSheet(button_style)
        self.refresh_btn.clicked.connect(self.refresh_file_list)
        button_layout.addWidget(self.refresh_btn)

        main_layout.addWidget(button_panel)

        # Status label
        self.status_label = QLabel("Loading files...")
        self.status_label.setStyleSheet("font-size: 14px; color: #888888;")
        self.status_label.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(self.status_label)

        # Progress bar (hidden by default)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)

        # Scroll area for files
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setMinimumHeight(500)

        # Container for scroll area content
        self.scroll_content = QWidget()
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_area.setWidget(self.scroll_content)

        main_layout.addWidget(self.scroll_area)

        # Load files on initialization
        self.refresh_file_list()

    def refresh_file_list(self):
        """Refresh the list of files"""
        # Show loading state
        self.status_label.setText("Loading files...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(10)

        # Clear existing layout
        while self.scroll_layout.count():
            item = self.scroll_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        # Reset state
        self.files = []
        self.file_checkboxes = {}
        self.category_groups = {}
        self.category_checkboxes = {}

        try:
            # Load files by category
            self.load_files_by_category()

            # Update progress
            self.progress_bar.setValue(50)

            # Display files by category
            self.display_files_by_category()

            # Update status
            total_size = sum(file.size for file in self.files)
            formatted_size = self._format_size(total_size)
            self.status_label.setText(f"Found {len(self.files)} files ({formatted_size})")

            # Complete progress
            self.progress_bar.setValue(100)
            self.progress_bar.setVisible(False)

        except Exception as e:
            logger.error(f"Error loading files: {e}", exc_info=True)
            self.status_label.setText(f"Error loading files: {str(e)}")
            self.progress_bar.setVisible(False)

    def load_files_by_category(self):
        """Load files and categorize them"""
        # Define base directories
        app_dir = Path.cwd()
        permanent_dir = app_dir / PERMANENT_IMAGE_DIR
        temp_dir = Path(TEMP_IMAGE_DIR)
        report_dir = app_dir / "report_output"
        log_dir = app_dir

        # Ensure directories exist
        permanent_dir.mkdir(exist_ok=True)
        report_dir.mkdir(exist_ok=True)

        # Find captured images
        if permanent_dir.exists():
            for file_path in permanent_dir.glob('**/*.*'):
                if file_path.is_file() and self._is_image_file(file_path):
                    self.files.append(FileItem(file_path, "Captured Images"))

        # Find temporary images
        if temp_dir.exists():
            for file_path in temp_dir.glob('**/*.*'):
                if file_path.is_file() and self._is_image_file(file_path):
                    self.files.append(FileItem(file_path, "Temporary Images"))

        # Find PDF reports from report_generator's directory
        try:
            # First try system temp
            import tempfile
            system_temp = Path(tempfile.gettempdir()) / "fod_reports"
            if system_temp.exists():
                for file_path in system_temp.glob('*.pdf'):
                    if file_path.is_file():
                        self.files.append(FileItem(file_path, "PDF Reports"))
        except:
            pass

        # Then try local report dir
        if report_dir.exists():
            for file_path in report_dir.glob('*.pdf'):
                if file_path.is_file():
                    self.files.append(FileItem(file_path, "PDF Reports"))

        # Find log files
        for file_path in log_dir.glob('*.log'):
            if file_path.is_file():
                self.files.append(FileItem(file_path, "Log Files"))

    def display_files_by_category(self):
        """Display files organized by category"""
        # Group files by category
        categories = {}
        for file in self.files:
            if file.category not in categories:
                categories[file.category] = []
            categories[file.category].append(file)

        # Sort categories by name
        sorted_categories = sorted(categories.keys())

        # Add files by category
        for category in sorted_categories:
            # Create group box for this category
            group_box = QGroupBox(f"{category} ({len(categories[category])})")
            group_box.setStyleSheet("QGroupBox { font-weight: bold; font-size: 14px; }")
            self.category_groups[category] = group_box

            # Layout for this category
            category_layout = QVBoxLayout(group_box)

            # Add header row
            header_widget = QWidget()
            header_layout = QHBoxLayout(header_widget)
            header_layout.setContentsMargins(0, 0, 0, 0)

            # Add select all checkbox for this category
            select_all_cb = QCheckBox()
            select_all_cb.setChecked(False)
            select_all_cb.stateChanged.connect(lambda state, cat=category: self.toggle_category_selection(cat, state))
            self.category_checkboxes[category] = select_all_cb
            header_layout.addWidget(select_all_cb, 0)

            # Header labels
            header_layout.addWidget(QLabel("Filename"), 4)
            header_layout.addWidget(QLabel("Size"), 1)
            header_layout.addWidget(QLabel("Date Modified"), 2)

            category_layout.addWidget(header_widget)

            # Add separator line
            line = QFrame()
            line.setFrameShape(QFrame.HLine)
            line.setFrameShadow(QFrame.Sunken)
            category_layout.addWidget(line)

            # Sort files by date (newest first)
            sorted_files = sorted(categories[category], key=lambda x: x.mtime, reverse=True)

            # Add file rows
            for file in sorted_files:
                file_widget = QWidget()
                file_layout = QHBoxLayout(file_widget)
                file_layout.setContentsMargins(0, 0, 0, 0)

                # Add checkbox
                checkbox = QCheckBox()
                checkbox.setChecked(False)
                checkbox.stateChanged.connect(lambda state, f=file: self.toggle_file_selection(f, state))
                self.file_checkboxes[file.path] = checkbox
                file_layout.addWidget(checkbox, 0)

                # File name
                file_label = QLabel(file.name)
                file_label.setToolTip(str(file.path))
                file_layout.addWidget(file_label, 4)

                # File size
                size_label = QLabel(file.format_size())
                file_layout.addWidget(size_label, 1)

                # File date
                date_label = QLabel(file.format_date())
                file_layout.addWidget(date_label, 2)

                category_layout.addWidget(file_widget)

            # Add to main layout
            self.scroll_layout.addWidget(group_box)

        # Add stretch at the end
        self.scroll_layout.addStretch()

    def toggle_file_selection(self, file, state):
        """Toggle selection state for a file"""
        file.selected = bool(state)

    def toggle_category_selection(self, category, state):
        """Toggle selection for all files in a category"""
        select_all = bool(state)
        for file in self.files:
            if file.category == category:
                if file.path in self.file_checkboxes:
                    self.file_checkboxes[file.path].setChecked(select_all)
                file.selected = select_all

    def select_all_files(self):
        """Select all files"""
        for category, checkbox in self.category_checkboxes.items():
            checkbox.setChecked(True)

    def deselect_all_files(self):
        """Deselect all files"""
        for category, checkbox in self.category_checkboxes.items():
            checkbox.setChecked(False)

    def delete_selected_files(self):
        """Delete selected files with confirmation"""
        selected_files = [f for f in self.files if f.selected]

        if not selected_files:
            QMessageBox.information(self, "No Selection",
                                    "Please select at least one file to delete.")
            return

        # Show backup confirmation dialog
        backup_msgbox = QMessageBox(self)
        backup_msgbox.setWindowTitle("Backup Confirmation")
        backup_msgbox.setText(f"You are about to delete {len(selected_files)} files.")
        backup_msgbox.setInformativeText("Backup before deleting?")
        backup_yes_btn = backup_msgbox.addButton("Yes", QMessageBox.YesRole)
        backup_no_btn = backup_msgbox.addButton("No", QMessageBox.NoRole)
        backup_cancel_btn = backup_msgbox.addButton("Cancel", QMessageBox.RejectRole)
        backup_msgbox.setDefaultButton(backup_yes_btn)

        backup_msgbox.exec()

        if backup_msgbox.clickedButton() == backup_yes_btn:
            # User wants to backup first, cancel deletion
            QMessageBox.information(self, "Deletion Cancelled",
                                    "Delete operation cancelled. Please use 'Export to USB' to backup your files first.")
            return
        elif backup_msgbox.clickedButton() == backup_cancel_btn:
            # User cancelled the operation
            return
        elif backup_msgbox.clickedButton() == backup_no_btn:
            # User chose not to backup, show final warning
            confirm_msgbox = QMessageBox(self)
            confirm_msgbox.setWindowTitle("Delete Confirmation")
            confirm_msgbox.setIcon(QMessageBox.Warning)
            confirm_msgbox.setText(f"Are you sure you want to delete {len(selected_files)} files without backup?")
            confirm_msgbox.setInformativeText("This action cannot be undone!")
            confirm_msgbox.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
            confirm_msgbox.setDefaultButton(QMessageBox.No)

            if confirm_msgbox.exec() != QMessageBox.Yes:
                return

        # Proceed with deletion
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        try:
            self.status_label.setText(f"Deleting {len(selected_files)} files...")

            # Delete files
            deleted_count = 0
            for i, file in enumerate(selected_files):
                try:
                    os.remove(file.path)
                    deleted_count += 1
                except Exception as e:
                    logger.error(f"Error deleting {file.path}: {e}")

                # Update progress
                progress = int((i + 1) / len(selected_files) * 100)
                self.progress_bar.setValue(progress)

            # Refresh file list
            self.refresh_file_list()

            QMessageBox.information(self, "Delete Complete",
                                    f"Successfully deleted {deleted_count} of {len(selected_files)} files.")

        except Exception as e:
            logger.error(f"Error during deletion: {e}", exc_info=True)
            QMessageBox.critical(self, "Delete Error",
                                 f"Error during deletion: {str(e)}")

        finally:
            self.progress_bar.setVisible(False)

    def export_to_usb(self):
        """Export selected files to a USB drive"""
        selected_files = [f for f in self.files if f.selected]

        if not selected_files:
            QMessageBox.information(self, "No Selection",
                                    "Please select at least one file to export.")
            return

        # Show USB connection dialog
        usb_msgbox = QMessageBox(self)
        usb_msgbox.setWindowTitle("USB Drive")
        usb_msgbox.setText("Please connect a USB drive.")
        usb_msgbox.setInformativeText("Click 'Continue' after connecting the USB drive.")
        usb_msgbox.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        usb_msgbox.button(QMessageBox.Ok).setText("Continue")

        if usb_msgbox.exec() != QMessageBox.Ok:
            return

        # Detect USB drives
        usb_drives = self.detect_usb_drives()

        if not usb_drives:
            QMessageBox.warning(self, "No USB Drive",
                                "No USB drive detected. Please connect a USB drive and try again.")
            return

        # If multiple drives, let user select one
        selected_drive = None
        if len(usb_drives) == 1:
            selected_drive = usb_drives[0]
        else:
            # Create selection dialog
            from PySide6.QtWidgets import QDialog, QVBoxLayout, QRadioButton, QDialogButtonBox

            class DriveSelectDialog(QDialog):
                def __init__(self, drives, parent=None):
                    super().__init__(parent)
                    self.setWindowTitle("Select USB Drive")
                    layout = QVBoxLayout(self)

                    self.radio_buttons = []
                    for drive in drives:
                        radio = QRadioButton(f"{drive['mountpoint']} - {drive['device']} ({drive['fstype']})")
                        radio.setProperty("drive", drive)
                        self.radio_buttons.append(radio)
                        layout.addWidget(radio)

                    if self.radio_buttons:
                        self.radio_buttons[0].setChecked(True)

                    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
                    buttons.accepted.connect(self.accept)
                    buttons.rejected.connect(self.reject)
                    layout.addWidget(buttons)

                def get_selected_drive(self):
                    for radio in self.radio_buttons:
                        if radio.isChecked():
                            return radio.property("drive")
                    return None

            dialog = DriveSelectDialog(usb_drives, self)
            if dialog.exec() == QDialog.Accepted:
                selected_drive = dialog.get_selected_drive()
            else:
                return

        if not selected_drive:
            return

        # Create backup folder
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_folder = os.path.join(selected_drive['mountpoint'], f"FOD_Backup_{timestamp}")

        try:
            os.makedirs(backup_folder, exist_ok=True)
        except Exception as e:
            QMessageBox.critical(self, "Folder Creation Error",
                                 f"Could not create backup folder: {str(e)}")
            return

        # Start export
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText(f"Exporting {len(selected_files)} files to USB...")

        try:
            # Create category subfolders
            categories = set(f.category for f in selected_files)
            for category in categories:
                category_folder = os.path.join(backup_folder, category.replace(" ", "_"))
                os.makedirs(category_folder, exist_ok=True)

            # Copy files
            copied_count = 0
            for i, file in enumerate(selected_files):
                try:
                    # Create category folder
                    dest_folder = os.path.join(backup_folder, file.category.replace(" ", "_"))

                    # Create any additional subfolders to maintain structure
                    rel_path = file.path.relative_to(Path.cwd()) if str(file.path).startswith(
                        str(Path.cwd())) else Path(file.path.name)
                    parent_folder = rel_path.parent

                    if parent_folder and str(parent_folder) != ".":
                        full_dest_folder = os.path.join(dest_folder, str(parent_folder))
                        os.makedirs(full_dest_folder, exist_ok=True)
                        dest_file = os.path.join(full_dest_folder, file.path.name)
                    else:
                        dest_file = os.path.join(dest_folder, file.path.name)

                    # Copy file
                    shutil.copy2(file.path, dest_file)
                    copied_count += 1

                except Exception as e:
                    logger.error(f"Error copying {file.path}: {e}")

                # Update progress
                progress = int((i + 1) / len(selected_files) * 100)
                self.progress_bar.setValue(progress)

            # Show success message
            QMessageBox.information(self, "Export Complete",
                                    f"Successfully exported {copied_count} of {len(selected_files)} files to:\n{backup_folder}")

        except Exception as e:
            logger.error(f"Error during export: {e}", exc_info=True)
            QMessageBox.critical(self, "Export Error",
                                 f"Error during export: {str(e)}")

        finally:
            self.progress_bar.setVisible(False)
            self.status_label.setText(f"Found {len(self.files)} files")

    def detect_usb_drives(self):
        """Detect connected USB drives"""
        usb_drives = []

        try:
            # On Linux, use specific approach for Jetson
            if sys.platform.startswith('linux'):
                # Method 1: Try using /proc/mounts
                try:
                    with open('/proc/mounts', 'r') as f:
                        mounts = f.readlines()

                    for mount in mounts:
                        parts = mount.split()
                        if len(parts) >= 2:
                            device = parts[0]
                            mountpoint = parts[1]

                            # Check if likely a USB drive (filter out system partitions)
                            if (('/media/' in mountpoint or '/mnt/' in mountpoint) and
                                    os.access(mountpoint, os.W_OK)):
                                usb_drives.append({
                                    'device': device,
                                    'mountpoint': mountpoint,
                                    'fstype': parts[2] if len(parts) > 2 else 'unknown'
                                })
                except Exception as e:
                    logger.error(f"Error reading /proc/mounts: {e}")

                # Method 2: Try using 'lsblk' command if available
                if not usb_drives:
                    try:
                        output = subprocess.check_output(['lsblk', '-o', 'NAME,MOUNTPOINT,FSTYPE', '-n', '-l']).decode(
                            'utf-8')
                        for line in output.splitlines():
                            parts = line.strip().split()
                            if len(parts) >= 3:
                                device = f"/dev/{parts[0]}"
                                mountpoint = parts[1]
                                fstype = parts[2]

                                if mountpoint and mountpoint != "None" and os.access(mountpoint, os.W_OK):
                                    usb_drives.append({
                                        'device': device,
                                        'mountpoint': mountpoint,
                                        'fstype': fstype
                                    })
                    except Exception as e:
                        logger.error(f"Error using lsblk: {e}")

            # On Windows
            elif sys.platform.startswith('win'):
                # List drives and detect removable ones
                import ctypes
                drives = []
                bitmask = ctypes.windll.kernel32.GetLogicalDrives()
                for letter in range(65, 91):  # A-Z
                    if bitmask & 1:
                        drives.append(chr(letter))
                    bitmask >>= 1

                for drive in drives:
                    drive_path = f"{drive}:\\"
                    try:
                        # Get drive type (2 = removable drive)
                        drive_type = ctypes.windll.kernel32.GetDriveTypeW(drive_path)
                        if drive_type == 2:  # DRIVE_REMOVABLE
                            # Check if the drive is accessible
                            if os.access(drive_path, os.W_OK):
                                usb_drives.append({
                                    'device': drive_path,
                                    'mountpoint': drive_path,
                                    'fstype': 'unknown'
                                })
                    except Exception as e:
                        logger.error(f"Error checking drive {drive_path}: {e}")

        except Exception as e:
            logger.error(f"Error detecting USB drives: {e}")

        return usb_drives

    def _is_image_file(self, file_path):
        """Check if a file is an image based on extension"""
        image_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.gif', '.tiff', '.webp'}
        return file_path.suffix.lower() in image_extensions

    def _format_size(self, size_bytes):
        """Format size in human-readable format"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.2f} TB"