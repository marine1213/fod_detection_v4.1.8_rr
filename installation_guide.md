# FOD Detection System Installation Guide

This guide provides detailed instructions for installing and setting up the FOD Detection System on an NVIDIA Jetson Orin Nano device.

## Prerequisites

- NVIDIA Jetson Orin Nano with JetPack 6.2 or later
- Ubuntu 22.04 LTS
- At least 8GB of free storage space
- RTSP-capable IP camera
- Internet connection for package installation

## Step 1: System Update

First, update your Jetson system:

```bash
sudo apt update
sudo apt upgrade -y
```

## Step 2: Install System Dependencies

Install required system packages:

```bash
# Install GStreamer and related plugins
sudo apt install -y \
    gstreamer1.0-tools \
    gstreamer1.0-plugins-base \
    gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-bad \
    gstreamer1.0-plugins-ugly \
    gstreamer1.0-libav \
    python3-gi \
    python3-gst-1.0 \
    python3-venv \
    python3-pip \
    python3-dev \
    portaudio19-dev \
    libopenblas-dev \
    build-essential \
    git
```

## Step 3: Install PyTorch and CUDA Support

Since we're using a Jetson device, we need to install the specific PyTorch version for Jetson:

```bash
# Go to your home directory
cd ~

# Download Jetson-specific PyTorch wheel
wget https://nvidia.box.com/shared/static/vnq5eiw0v0skuhwl1f7r0xnidts9myij.whl -O torch-2.0.0-cp310-cp310-linux_aarch64.whl

# Install PyTorch
pip3 install numpy
pip3 install torch-2.0.0-cp310-cp310-linux_aarch64.whl

# Install torchvision
sudo apt install -y libjpeg-dev zlib1g-dev
git clone --branch v0.15.0 https://github.com/pytorch/vision torchvision
cd torchvision
python3 setup.py install --user
```

## Step 4: Create Project Directory and Virtual Environment

```bash
# Create project directory
mkdir -p ~/fod_detection
cd ~/fod_detection

# Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate
```

## Step 5: Install Python Dependencies

```bash
# First, upgrade pip
pip install --upgrade pip

# Install the basic requirements
pip install numpy opencv-python PyYAML pillow requests tqdm

# Install UI dependencies
pip install PySide6

# Install Audio dependencies
pip install pyaudio

# Install Telegram dependencies
pip install python-telegram-bot

# Install YOLOv8
pip install ultralytics
```

## Step 6: Clone or Copy the FOD Detection System

### Option 1: Clone from Repository (if available)

```bash
git clone https://github.com/yourusername/fod-detection.git .
```

### Option 2: Manual Setup

1. Create the following directory structure:
   ```bash
   mkdir -p models ui/assets modules captured_images
   ```

2. Copy all the provided Python files to their respective locations:
   - `config.py` → root directory
   - `main.py` → root directory
   - `modules/*.py` → modules directory
   - `ui/main.qml` → ui directory

## Step 7: Configure the Application

Edit the `config.py` file to set your specific configuration:

```bash
nano config.py
```

Important settings to customize:
- Set `RTSP_URL` to your camera's RTSP stream URL
- Adjust `MODEL_PATH` if your YOLOv8 model has a different filename
- Configure Telegram settings if you want to use Telegram notifications
- Adjust detection settings based on your needs

## Step 8: Download or Train YOLOv8 Model

### Option 1: Using a Pre-trained Model

If you have a pre-trained YOLOv8 model:
```bash
# Copy your model to the models directory
cp /path/to/your/yolov8_fod_model.pt models/
```

### Option 2: Training a Custom Model

If you need to train a model with your custom FOD classes:
```bash
# From the project's virtual environment
python -c "from ultralytics import YOLO; YOLO('yolov8n.pt').train(data='path/to/your/data.yaml', epochs=100, imgsz=640)"

# Move the resulting best model to the models directory
cp runs/train/exp/weights/best.pt models/yolov8_fod_model.pt
```

## Step 9: Create Alert Sound

For the sound alert functionality, you need to add a sound file:

```bash
# Create an alert sound file (or copy from another source)
mkdir -p ui/assets
# Copy an alert sound to ui/assets/alert.wav
```

## Step 10: Test the Application

```bash
# Make sure you're in the project directory with the virtual environment activated
cd ~/fod_detection
source venv/bin/activate

# Run the application
python main.py
```

## Step 11: Setup Autostart (Optional)

To have the application start automatically when the Jetson boots:

```bash
# Create a systemd service file
sudo nano /etc/systemd/system/fod-detection.service
```

Add the following content:

```ini
[Unit]
Description=FOD Detection System
After=network.target

[Service]
User=YOUR_USERNAME
WorkingDirectory=/home/YOUR_USERNAME/fod_detection
ExecStart=/home/YOUR_USERNAME/fod_detection/venv/bin/python /home/YOUR_USERNAME/fod_detection/main.py
Restart=on-failure
RestartSec=5s

[Install]
WantedBy=multi-user.target
```

Save and enable the service:

```bash
sudo systemctl daemon-reload
sudo systemctl enable fod-detection.service
sudo systemctl start fod-detection.service
```

## Troubleshooting

### Camera Connection Issues
- Check if your RTSP URL is correct
- Verify that the camera is on the same network as the Jetson
- Try testing the RTSP stream with VLC or GStreamer directly:
  ```bash
  gst-launch-1.0 rtspsrc location="rtsp://username:password@camera_ip:port/stream" ! decodebin ! autovideosink
  ```

### TensorRT Optimization Issues
- If TensorRT optimization fails, try running with PyTorch inference instead (set `use_tensorrt=False` in `main.py`)
- Ensure your CUDA and TensorRT versions are compatible

### UI Not Displaying
- Check if PySide6 is installed correctly
- Make sure QML files are in the correct location

### Performance Issues
- Lower the camera resolution in `config.py`
- Reduce the detection confidence threshold
- Consider using a smaller YOLOv8 model (like YOLOv8n instead of YOLOv8m)

## System Maintenance

### Updating the System
Periodically update the system and Python packages:

```bash
# Update system packages
sudo apt update
sudo apt upgrade -y

# Update Python packages
source ~/fod_detection/venv/bin/activate
pip install --upgrade ultralytics opencv-python
```

### Monitoring Logs
If running as a service, check the logs with:

```bash
sudo journalctl -u fod-detection.service -f
```
