#!/usr/bin/env python3
# tools/convert_to_tensorrt.py - Utility to convert YOLOv8 models to TensorRT format
import os
import sys
import argparse
import time
import logging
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
    parser.add_argument('--workspace', type=int, default=8,
                        help='Workspace size in GB')
    parser.add_argument('--batch-size', type=int, default=1,
                        help='Batch size for the model')
    parser.add_argument('--dynamic', action='store_true',
                        help='Use dynamic batch size')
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

    # Output engine path
    engine_path = output_dir / f"{model_path.stem}.{args.precision}.engine"

    logger.info(f"Converting model: {model_path}")
    logger.info(f"Output engine: {engine_path}")
    logger.info(f"Precision: {args.precision}")
    logger.info(f"CUDA Device: {torch.cuda.get_device_name(0)}")

    try:
        # Load YOLO model
        logger.info("Loading YOLO model...")
        model = YOLO(model_path)

        # Start conversion timer
        start_time = time.time()

        # Check if the model supports export
        if not hasattr(model, 'export'):
            logger.error("Model doesn't support direct export. Please use a newer version of Ultralytics.")
            return 1

        # Map precision
        half = args.precision == 'fp16'
        int8 = args.precision == 'int8'

        # Export to TensorRT
        logger.info(f"Exporting to TensorRT with {args.precision} precision...")

        success = model.export(
            format="engine",
            half=half,
            int8=int8,
            device=0,  # Use first CUDA device
            simplify=True,
            workspace=args.workspace,
            batch=args.batch_size,
            dynamic=args.dynamic,
            verbose=True,
            imgsz=640  # Default YOLO image size
        )

        # Check for export success
        if not success:
            logger.error("Export failed.")
            return 1

        # Get the exported file (default location)
        exported_path = model_path.with_suffix('.engine')

        # Move to the specified output path if different
        if exported_path != engine_path and exported_path.exists():
            logger.info(f"Moving engine from {exported_path} to {engine_path}")
            os.rename(exported_path, engine_path)

        # Conversion completed
        conversion_time = time.time() - start_time
        logger.info(f"Conversion completed in {conversion_time:.2f} seconds.")
        logger.info(f"TensorRT engine saved to: {engine_path}")

        return 0

    except Exception as e:
        logger.error(f"Error during conversion: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())