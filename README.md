# Foreign Object Debris (FOD) Detection System

A real-time application for detecting Foreign Object Debris (FOD) on runways using YOLOv8, deployed on the NVIDIA Jetson Orin Nano. This system integrates an IP camera, performs real-time video processing, and features an optimized user interface with multi-modal alerts.

## Features

- Real-time object detection using YOLOv8 and TensorRT optimization
- Efficient video processing with GStreamer integration
- Region of Interest (ROI) definition using polygon or rectangle shapes
- Multi-modal alerts (visual, sound, Telegram notifications)
- Lightweight, optimized UI for embedded devices using Qt/QML
- Support for RTSP camera feeds
- Detection of 40 different FOD classes

## System Requirements

- NVIDIA Jetson Orin Nano with JetPack 6.2 or later
- Ubuntu 22.04 or compatible
- Python 3.10+
- RTSP IP Camera
- CUDA 12.6+
- TensorRT 10.3.0+
- OpenCV 4.8.0+

## Directory Structure

```
fod_detection/
├── main.py                    # Main application entry point
├── config.py                  # Configuration parameters
├── requirements.txt           # Dependencies
├── models/                    # For model files
├── ui/                        # QML UI files
│   ├── main.qml               # Main UI file
│   ├── assets/                # UI assets (images, sounds)
├── modules/
│   ├── detection.py           # YOLOv8 detection module
│   ├── video_processor.py     # Video processing module
│   ├── alert_system.py        # Alert system module
│   ├── roi_manager.py         # ROI definition and management
│   ├── telegram_notifier.py   # Telegram integration
│   ├── ui_manager.py          # UI management
```

## Installation

1. Clone this repository:
   ```bash
   git clone https://github.com/yourusername/fod-detection.git
   cd fod-detection
   ```

2. Create and activate a Python virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Install system dependencies:
   ```bash
   sudo apt-get update
   sudo apt-get install -y python3-gi gstreamer1.0-plugins-{good,bad,ugly} portaudio19-dev
   ```

5. Download the YOLOv8 model and place it in the `models/` directory:
   ```bash
   mkdir -p models
   # Download your custom YOLOv8 model here
   # cp /path/to/yolov8_fod_model.pt models/
   ```

6. Configure the application by editing `config.py`:
   - Update the RTSP URL for your camera
   - Configure Telegram BOT_TOKEN and CHAT_ID if needed
   - Adjust detection thresholds and other parameters

## Usage

1. Run the application:
   ```bash
   python main.py
   ```

2. Interface controls:
   - Click "Define ROI" to start defining a Region of Interest
   - Click on the camera view to add points to the ROI (polygon) or define corners (rectangle)
   - Click "Complete ROI" when finished
   - Use "Toggle ROI" to enable/disable the defined ROI
   - Alerts will be triggered when objects are detected within the active ROI

## ROI Definition

The system supports two types of ROI:
- **Polygon**: Define by clicking multiple points to form a closed polygon
- **Rectangle**: Define by clicking two points (top-left and bottom-right corners)

## Alert System

Alerts are triggered when objects are detected within the defined ROI:
- Visual popup with detection information
- Audio alert (if enabled)
- Telegram notification with image (if configured)

## Performance Optimization

The application uses several techniques to optimize performance:
- TensorRT model optimization
- GStreamer pipeline for efficient video processing
- Layered UI architecture with partial updates
- Multi-threading for video processing, detection, and alerts

## Troubleshooting

- If the application fails to start, check the RTSP URL in `config.py`
- Ensure the YOLOv8 model file exists in the `models/` directory
- Check system requirements, especially CUDA and TensorRT versions
- For Telegram alerts, verify that your bot token and chat ID are correct

## License

[Your License Here]

## Acknowledgments

- [Ultralytics YOLOv8](https://github.com/ultralytics/ultralytics)
- [NVIDIA Jetson](https://developer.nvidia.com/embedded/jetson)
- [PySide6 (Qt for Python)](https://wiki.qt.io/Qt_for_Python)