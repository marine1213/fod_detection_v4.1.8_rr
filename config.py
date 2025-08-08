# config.py
#rtsp://service:WSS4Bosch!@172.24.65.10:554/Stream/Channels/101 & 8151730241:AAHEKbx7vn-cSIp5S8pz8ksdCzbzYFr3DWc & 1002462420011
#rtsp://admin:dcba123654@192.168.102.15:554/Stream/Channels/101 & 8024609045:AAH5wG3c6mdO0RYx8ACnLnTiJU7k2wx8ZAw & 1002495575128"
# Camera settings
RTSP_URL = "/media/niacctv/DataYolov8/video/20250706_201328_80DB_B8A44FB46EBD.mkv"
#RTSP_URL = "/media/niacctv/DataYolov8/video/GH010748_video_only.mp4"
#RTSP_URL = "rtsp://service:Tban4Bosch$@172.16.14.10:554/Stream/Channels/101"
#RTSP_URL = "rtsp://root:123456a!@172.24.65.12/axis-media/media.amp"

FRAME_WIDTH = 1280
FRAME_HEIGHT = 720
FPS = 30

# Detection settings
MODEL_PATH = "models/best_camfod_ford_1007_2025.pt"
#MODEL_PATH = "ultralytics/cfg/models/spd.yaml"
#MODEL_PATH = "models/best_camfod_ford_1007_2025.fp16.engine"

CONFIDENCE_THRESHOLD = 0.25
IOU_THRESHOLD = 0.45
DEVICE = "cuda:0"  # Use GPU for inference

# Additional TensorRT settings
TENSORRT_ENABLED = True           # Enable TensorRT optimization
TENSORRT_PRECISION = "fp16"       # Precision: 'fp32', 'fp16', or 'int8'
TENSORRT_WORKSPACE_SIZE = 8       # Workspace size in GB
TENSORRT_DYNAMIC_BATCH = False    # Whether to use dynamic batch size

# UI settings
UI_WIDTH = 1280
UI_HEIGHT = 1200
BOUNDING_BOX_COLORS = {
    # Metals (Reds)
    "Bolt": (0, 0, 255),  # Red
    "Screw": (0, 69, 255),  # Orange-Red
    "Nail": (0, 128, 255),  # Orange
    "Nut": (0, 165, 255),  # Yellow-Orange
    "BoltNutSet": (0, 215, 255),  # Yellow
    "BoltWasher": (0, 255, 255),  # Yellow-Green
    "Washer": (0, 255, 170),  # Green-Yellow
    "Eyebolt": (0, 255, 85),  # Light Green

    # Tools (Blues)
    "AdjustableWrench": (255, 0, 0),  # Blue
    "Wrench": (255, 85, 0),  # Light Blue
    "Screwdriver": (255, 170, 0),  # Cyan
    "Pliers": (255, 255, 0),  # Yellow-Blue
    "Hammer": (170, 255, 0),  # Green-Blue
    "Cutter": (85, 255, 0),  # Bluish Green
    "Scissors": (0, 255, 0),  # Green

    # Parts (Purples)
    "MetalPart": (150, 0, 150),  # Purple
    "MetalSheet": (180, 0, 120),  # Light Purple
    "PlasticPart": (200, 0, 200),  # Magenta
    "ClampPart": (210, 0, 180),  # Pink-Purple
    "AdjustableClamp": (220, 0, 220),  # Pink
    "LuggagePart": (180, 105, 255),  # Lavender
    "LuggageTag": (193, 182, 255),  # Light Lavender

    # Consumables (Teals)
    "Wire": (80, 208, 255),  # Aqua
    "Tape": (50, 205, 205),  # Teal
    "Hose": (50, 170, 170),  # Dark Teal
    "PaintChip": (0, 128, 128),  # Dark Cyan
    "Label": (60, 170, 255),  # Sky Blue

    # Other (Browns/Grays)
    "Battery": (42, 42, 165),  # Brown
    "SodaCan": (0, 69, 130),  # Dark Brown
    "Rock": (72, 72, 72),  # Dark Gray
    "Wood": (87, 139, 210),  # Light Brown
    "FuelCap": (45, 82, 160),  # Dark Blue-Brown
    "Copper": (60, 125, 235),  # Copper Brown
    "Metallic shine": (205, 250, 255),  # White-Blue
    "AsphaltCrack": (40, 40, 40),  # Very Dark Gray
    "FaucetHandle": (32, 165, 218),  # Orange-Brown
    "Tie-Wrap": (120, 219, 220),  # Light Teal
    "Pitot cover": (0, 165, 255),  # Orange
    "NutShell": (0, 104, 155),  # Dark Orange
    "Pen": (30, 105, 210),  # Reddish Brown

    # Default (for any unlisted classes)
    "default": (255, 255, 0)  # Cyan (BGR format)
}

# Alert settings
ALERT_SOUND_PATH = "ui/assets/alert.mp3"
ENABLE_SOUND_ALERTS = True
ENABLE_POPUP_ALERTS = True
ENABLE_TELEGRAM_ALERTS = True

# Telegram settings
TELEGRAM_BOT_TOKEN = "8151730241:AAHEKbx7vn-cSIp5S8pz8ksdCzbzYFr3DWc" #"8024609045:AAH5wG3c6mdO0RYx8ACnLnTiJU7k2wx8ZAw"
TELEGRAM_CHAT_ID = "-1002462420011" #"-1002495575128"
TELEGRAM_THREAD_ID = 2  # Optional, for supergroups

TELEGRAM_MAX_RETRIES = 3            # Maximum retry attempts for failed messages
TELEGRAM_RETRY_DELAY = 5            # Initial delay between retries (seconds)
TELEGRAM_REQUEST_TIMEOUT = 15       # Timeout for Telegram API calls (seconds)
TELEGRAM_NETWORK_CHECK_URL = "https://api.telegram.org"  # URL for network connectivity check
TELEGRAM_ENABLE_MARKDOWN = True     # Enable Markdown formatting in messages
TELEGRAM_IMAGE_QUALITY = 85         # JPEG quality for image compression (0-100)
TELEGRAM_MAX_IMAGES = 3             # Maximum number of images to send per alert
TELEGRAM_OFFLINE_QUEUE_SIZE = 50    # Maximum size of offline message queue
TELEGRAM_OFFLINE_STORAGE = "telegram_queue.json"  # File to store queued messages

# Temporary storage
TEMP_IMAGE_DIR = "/dev/shm/fod_detection"
PERMANENT_IMAGE_DIR = "captured_images"

# ROI settings
DEFAULT_ROI_TYPE = "polygon"  # "polygon" or "rectangle"

# Model class names
CLASS_NAMES = [
    "AdjustableClamp", "AdjustableWrench", "Battery", "Bolt", "BoltNutSet",
    "BoltWasher", "ClampPart", "Cutter", "FuelCap", "Hammer", "Hose", "Label",
    "LuggagePart", "LuggageTag", "MetalPart", "MetalSheet", "Nail", "Nut",
    "PaintChip", "Pen", "PlasticPart", "Pliers", "Rock", "Screw", "Screwdriver",
    "SodaCan", "Tape", "Washer", "Wire", "Wood", "Wrench", "Copper", "Metallic shine",
    "Eyebolt", "AsphaltCrack", "FaucetHandle", "Tie-Wrap", "Pitot cover",
    "Scissors", "NutShell"
]
