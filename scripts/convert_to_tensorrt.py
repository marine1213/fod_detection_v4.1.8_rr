#!/usr/bin/env python3
# tools/convert_to_tensorrt.py - Fixed for compatibility with older Ultralytics versions
import os
import sys
import argparse
import time
import logging
import shutil
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).resolve().parent.parent))

# Configure logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger('TensorRT_Converter')


def parse_args():
    parser = argparse.ArgumentParser(description='Convert YOLOv8 model to TensorRT format')
    parser.add_argument('--model', type=str, required=True,
                        help='Path to the YOLOv8 PyTorch model (.pt)')
    parser.add_argument('--precision', type=str, default='fp16', choices=['fp32', 'fp16', 'int8'],
                        help='Precision for TensorRT model (fp32, fp16, int8)')
    parser.add_argument('--img-size', type=int, default=1280,
                        help='Input image size')
    parser.add_argument('--batch-size', type=int, default=1,
                        help='Batch size for the model')
    parser.add_argument('--workspace', type=int, default=8,
                        help='Workspace size in GB')
    parser.add_argument('--output-dir', type=str, default=None,
                        help='Output directory (default: same as model directory)')
    return parser.parse_args()


def main():
    args = parse_args()

    # Import dependencies here to avoid loading them if there's an argument error
    try:
        import torch
        from ultralytics import YOLO
    except ImportError as e:
        logger.error(f"Error importing required packages: {e}")
        logger.error("Please install the required packages: pip install torch ultralytics")
        return 1

    # Check CUDA availability
    if not torch.cuda.is_available():
        logger.error("CUDA is not available. TensorRT conversion requires CUDA.")
        return 1

    # Validate model path
    model_path = Path(args.model)
    if not model_path.exists():
        logger.error(f"Model not found: {model_path}")
        return 1

    # Set output directory
    if args.output_dir:
        output_dir = Path(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
    else:
        output_dir = model_path.parent

    # Output engine path with precision
    engine_path = output_dir / f"{model_path.stem}.{args.precision}.engine"

    logger.info(f"Converting model: {model_path}")
    logger.info(f"Output engine: {engine_path}")
    logger.info(f"Precision: {args.precision}")
    logger.info(f"Image size: {args.img_size}")
    logger.info(f"CUDA Device: {torch.cuda.get_device_name(0)}")

    try:
        # Load YOLO model
        logger.info("Loading YOLO model...")
        model = YOLO(model_path)

        # Start conversion timer
        start_time = time.time()

        # Map precision
        half = (args.precision == "fp16")
        int8_mode = (args.precision == "int8")

        # Use Ultralytics export function directly
        logger.info(f"Exporting model to TensorRT with {args.precision} precision...")

        # Export using the export method - compatible with most Ultralytics versions
        success = model.export(
            format="engine",
            half=half,
            int8=int8_mode,
            device=0,  # Use first CUDA device
            simplify=True,
            workspace=args.workspace,
            imgsz=args.img_size,
            batch=args.batch_size,
            verbose=True
        )

        # Check for export success
        if not success:
            logger.error("Export failed.")
            return 1

        # Get the exported file (default location)
        default_engine_path = model_path.with_suffix('.engine')

        # Move to the desired location with precision in the filename
        if default_engine_path.exists():
            logger.info(f"Moving engine from {default_engine_path} to {engine_path}")
            shutil.copy2(default_engine_path, engine_path)

            # Verify engine file size
            engine_size_mb = engine_path.stat().st_size / (1024 * 1024)
            logger.info(f"Engine file size: {engine_size_mb:.2f} MB")

            if engine_size_mb < 0.1:
                logger.warning("Engine file seems too small. Conversion might have failed.")
                return 1

            # Conversion completed
            conversion_time = time.time() - start_time
            logger.info(f"Conversion completed in {conversion_time:.2f} seconds.")
            logger.info(f"TensorRT engine saved to: {engine_path}")
            return 0
        else:
            logger.error(f"Expected engine file not found: {default_engine_path}")
            return 1

    except Exception as e:
        logger.error(f"Error during conversion: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
