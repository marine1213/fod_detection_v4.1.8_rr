#!/usr/bin/env python3
# main.py - Optimized version with layered UI and acceleration
import os
import sys
import gc  # Garbage collection for memory management
import signal
import atexit
import traceback
from pathlib import Path

# Force garbage collection at start
gc.collect()

# Add some debug info
print("=== FOD Detection System Debug ===")
print(f"Python version: {sys.version}")
print(f"Current directory: {os.getcwd()}")

# Setup paths
BASE_DIR = Path(__file__).resolve().parent
UI_DIR = BASE_DIR / "ui"
MODELS_DIR = BASE_DIR / "models"
MODULES_DIR = BASE_DIR / "modules"
GPS_DIR = BASE_DIR / "gps"

# Ensure directories exist
UI_DIR.mkdir(exist_ok=True)
MODELS_DIR.mkdir(exist_ok=True)
GPS_DIR.mkdir(exist_ok=True)
(UI_DIR / "assets").mkdir(exist_ok=True)

# Add modules directory to path
sys.path.append(str(BASE_DIR))

# Import configuration
try:
    from config import (
        RTSP_URL, FRAME_WIDTH, FRAME_HEIGHT, FPS,
        MODEL_PATH, CONFIDENCE_THRESHOLD, IOU_THRESHOLD, DEVICE,
        TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_THREAD_ID,
        TEMP_IMAGE_DIR, PERMANENT_IMAGE_DIR
    )

    print("Config loaded successfully")
except Exception as e:
    print(f"Error loading config: {e}")
    # Set default values
    RTSP_URL = 0  # Default camera
    FRAME_WIDTH, FRAME_HEIGHT = 640, 480
    FPS = 30
    MODEL_PATH = "models/yolov8n.pt"
    CONFIDENCE_THRESHOLD, IOU_THRESHOLD = 0.5, 0.45
    DEVICE = "cuda:0"
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_THREAD_ID = None, None, None
    TEMP_IMAGE_DIR, PERMANENT_IMAGE_DIR = "/tmp/fod_detection", "captured_images"
    print("Using default configuration values")


# Import modules with better isolation and import control
def load_modules():
    """Load modules with better isolation and import control"""
    modules = {}

    try:
        print("Importing video_processor...")
        from modules.video_processor import VideoProcessor
        modules['VideoProcessor'] = VideoProcessor
        
        print("Importing gps_decoder...")
        from modules.gps_decoder import GPSDecoder
        modules['GPSDecoder'] = GPSDecoder
        
        print("Importing detection...")
        from modules.detection import FODDetector
        modules['FODDetector'] = FODDetector

        print("Importing roi_manager...")
        from modules.roi_manager import ROIManager
        modules['ROIManager'] = ROIManager

        print("Importing telegram_notifier...")
        from modules.telegram_notifier import TelegramNotifier
        modules['TelegramNotifier'] = TelegramNotifier

        print("Importing alert_system...")
        from modules.alert_system import AlertSystem
        modules['AlertSystem'] = AlertSystem

        print("Importing object_tracker...")
        from modules.object_tracker import ObjectTracker
        modules['ObjectTracker'] = ObjectTracker

        # Import UI manager last to avoid circular imports
        print("Importing ui_manager...")
        # from modules.ui_manager import UIManager
        from modules.simple_ui_manager import create_simple_ui
        modules['simple_ui_manager'] = create_simple_ui
        
        return modules
    except Exception as e:
        print(f"Error importing modules: {e}")
        traceback.print_exc()
        sys.exit(1)


def print_qt_version():
    """Print the Qt version being used"""
    try:
        from PySide6.QtCore import qVersion
        print(f"Using Qt version: {qVersion()}")
    except Exception as e:
        print(f"Could not determine Qt version: {e}")


def check_cuda_support():
    """Check for CUDA support on the system"""
    try:
        import torch
        cuda_available = torch.cuda.is_available()
        if cuda_available:
            device_name = torch.cuda.get_device_name(0)
            device_count = torch.cuda.device_count()
            cuda_version = torch.version.cuda if hasattr(torch.version, 'cuda') else "Unknown"
            print(f"CUDA is available: {device_name} (Device count: {device_count}, Version: {cuda_version})")
        else:
            print("CUDA is not available")

        # Check OpenCV CUDA support
        import cv2
        opencv_cuda = cv2.cuda.getCudaEnabledDeviceCount() > 0
        if opencv_cuda:
            print(f"OpenCV CUDA acceleration is available (Devices: {cv2.cuda.getCudaEnabledDeviceCount()})")
        else:
            print("OpenCV CUDA acceleration is not available")

        return cuda_available, opencv_cuda
    except Exception as e:
        print(f"Error checking CUDA support: {e}")
        return False, False


def check_gstreamer_support():
    """Check for GStreamer support"""
    try:
        import gi
        gi.require_version('Gst', '1.0')
        from gi.repository import Gst

        # Initialize GStreamer
        Gst.init(None)

        # Check version
        major, minor, micro, nano = Gst.version()
        print(f"GStreamer is available: version {major}.{minor}.{micro}.{nano}")
        return True
    except Exception as e:
        print(f"GStreamer is not available: {e}")
        return False


def enhanced_cleanup():
    """Enhanced cleanup function for safe application exit"""
    print("=== Enhanced Cleanup: Safely shutting down FOD Detection System ===")

    try:
        # These components may be used in the cleanup process and should be
        # referenced using globals to ensure they're the same instances
        global video_processor, detector, alert_system, roi_manager

        # Stop video processing
        if 'video_processor' in globals() and video_processor is not None:
            print("Stopping video processor...")
            video_processor.stop()

        # Clean up any Telegram notifications
        if 'alert_system' in globals() and alert_system is not None:
            if hasattr(alert_system, 'telegram_notifier') and alert_system.telegram_notifier is not None:
                print("Saving pending Telegram notifications...")
                if hasattr(alert_system.telegram_notifier, 'stop_queue_processor'):
                    alert_system.telegram_notifier.stop_queue_processor()
                elif hasattr(alert_system.telegram_notifier, 'save_queued_messages'):
                    alert_system.telegram_notifier.save_queued_messages()

        # Release CUDA resources from detector
        if 'detector' in globals() and detector is not None:
            print("Cleaning up detector resources...")
            if hasattr(detector, '__del__'):
                try:
                    detector.__del__()
                except:
                    pass

        # Close all OpenCV windows
        import cv2
        print("Closing all OpenCV windows...")
        cv2.destroyAllWindows()

        # Release CUDA memory if available
        try:
            import torch
            if torch.cuda.is_available():
                print("Releasing CUDA memory...")
                torch.cuda.empty_cache()
        except Exception as e:
            print(f"Error releasing CUDA memory: {e}")

        # Cleanup GPIO nếu có
        try:
            import RPi.GPIO as GPIO
            GPIO.cleanup()
            print("GPIO đã được dọn dẹp")
        except  Exception as e:
             print(f"Error releasing GPIO memory: {e}")

        # Force garbage collection as a final step
        print("Forcing garbage collection...")
        gc.collect()

        print("Enhanced cleanup completed successfully")

    except Exception as e:
        print(f"Error during enhanced cleanup: {e}")
        traceback.print_exc()


def main():
    try:
        # Load modules
        print("Loading modules...")
        modules = load_modules()
        
        gps_decoder = modules['GPSDecoder']()

        # Global references for cleanup
        global video_processor, detector, alert_system, roi_manager

        # Initialize video processor first
        print("Initializing video processor...")
        try:
            video_processor = modules['VideoProcessor'](
                rtsp_url=RTSP_URL,
                frame_width=FRAME_WIDTH,
                frame_height=FRAME_HEIGHT,
                fps=FPS
            )
        except Exception as e:
            print(f"Warning: Error initializing video processor: {e}")
            print("Using default camera fallback")
            video_processor = modules['VideoProcessor'](
                rtsp_url=0,  # Use default camera
                frame_width=FRAME_WIDTH,
                frame_height=FRAME_HEIGHT,
                fps=FPS
            )

        # Initialize detector with TensorRT support if available
        print("Initializing FOD detector...")
        try:
            # Check if TensorRT is enabled in config
            use_tensorrt = getattr(config, 'TENSORRT_ENABLED', True)
            precision = getattr(config, 'TENSORRT_PRECISION', "fp16")

            detector = modules['FODDetector'](use_tensorrt=use_tensorrt, precision=precision)

            # Check if TensorRT is actually being used
            acceleration_info = detector.get_acceleration_info()
            if acceleration_info["tensorrt"]:
                print(f"TensorRT acceleration enabled with {acceleration_info['precision']} precision")
            else:
                print("Using PyTorch model (TensorRT not available)")
        except Exception as e:
            print(f"Warning: Error initializing detector: {e}")
            detector = modules['FODDetector'](use_tensorrt=False)

        # Initialize other components
        print("Initializing ROI manager...")
        roi_manager = modules['ROIManager']()

        print("Initializing Telegram notifier...")
        try:
            telegram_notifier = modules['TelegramNotifier'](
                bot_token=TELEGRAM_BOT_TOKEN,
                chat_id=TELEGRAM_CHAT_ID,
                thread_id=TELEGRAM_THREAD_ID
            )
        except Exception as e:
            print(f"Warning: Error initializing Telegram notifier: {e}")
            telegram_notifier = None

        print("Initializing alert system...")
        alert_system = modules['AlertSystem'](telegram_notifier, roi_manager)

        # Ensure directories exist
        Path(TEMP_IMAGE_DIR).mkdir(parents=True, exist_ok=True)
        Path(PERMANENT_IMAGE_DIR).mkdir(parents=True, exist_ok=True)

        # Force garbage collection before starting UI
        print("Running garbage collection...")
        gc.collect()

        # Start video processing
        print("Starting video processing...")
        video_processor.start()

        # Setup enhanced cleanup handlers
        # Register the enhanced cleanup function
        atexit.register(enhanced_cleanup)

        # Register signal handlers for graceful exit
        def signal_handler(sig, frame):
            print(f"Received signal {sig}, initiating safe shutdown...")
            enhanced_cleanup()
            sys.exit(0)

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        # ====== Use the simplified UI ======
        from modules.simple_ui_manager import create_simple_ui
        print("FOD Detection System ready! Starting simplified UI...")
        exit_code = create_simple_ui(video_processor, detector, roi_manager, alert_system, gps_decoder)
        # ====================================

        # Clean up - will call the enhanced_cleanup via atexit
        return exit_code

    except Exception as e:
        print(f"Unhandled exception in main: {e}")
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Critical error: {e}")
        traceback.print_exc()
        # Even on critical error, try to clean up
        try:
            enhanced_cleanup()
        except:
            pass
        sys.exit(1)
