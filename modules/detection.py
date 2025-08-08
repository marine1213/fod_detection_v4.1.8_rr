# modules/detection.py
import os
import cv2
import numpy as np
import torch
import time
import logging
from pathlib import Path
from ultralytics import YOLO
from config import MODEL_PATH, CONFIDENCE_THRESHOLD, IOU_THRESHOLD, DEVICE, CLASS_NAMES

# Set up logging
logging.basicConfig(level=logging.INFO, 
                   format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger('FODDetector')

class FODDetector:
    def __init__(self, use_tensorrt=True, precision="fp16"):
        init_start_time = time.time()
        
        self.use_tensorrt = use_tensorrt
        self.precision = precision
        self.device = DEVICE
        self.conf_threshold = CONFIDENCE_THRESHOLD
        self.iou_threshold = IOU_THRESHOLD
        self.model = None
        self.class_names = CLASS_NAMES
        
        # Prepare model paths
        self.model_path = Path(MODEL_PATH)
        
        # Check for pre-converted TensorRT model
        self.engine_path = None
        
        trt_check_start = time.time()
        if self.use_tensorrt:
            trt_path = self.model_path.parent / f"{self.model_path.stem}.{self.precision}.engine"
            if trt_path.exists():
                self.engine_path = trt_path
                logger.info(f"Found pre-converted TensorRT engine: {self.engine_path}")
        trt_check_time = time.time() - trt_check_start
        print(f"TensorRT engine check took {trt_check_time:.4f} seconds")
        
        # Check CUDA availability
        cuda_check_start = time.time()
        self.cuda_available = torch.cuda.is_available()
        if self.cuda_available:
            logger.info(f"CUDA is available: {torch.cuda.get_device_name(0)}")
            self.device = "cuda:0"
        else:
            logger.info("CUDA is not available, using CPU")
            self.use_tensorrt = False
            self.device = "cpu"
        cuda_check_time = time.time() - cuda_check_start
        print(f"CUDA check took {cuda_check_time:.4f} seconds")
        
        # Check OpenCV CUDA support
        opencv_check_start = time.time()
        self.opencv_cuda = cv2.cuda.getCudaEnabledDeviceCount() > 0
        if self.opencv_cuda:
            logger.info("OpenCV CUDA acceleration is available")
        else:
            logger.info("OpenCV CUDA acceleration is not available")
        opencv_check_time = time.time() - opencv_check_start
        print(f"OpenCV CUDA check took {opencv_check_time:.4f} seconds")
        
        # Load the model
        model_load_start = time.time()
        self.load_model()
        model_load_time = time.time() - model_load_start
        print(f"Model loading took {model_load_time:.4f} seconds")
        
        init_total_time = time.time() - init_start_time
        print(f"Total initialization took {init_total_time:.4f} seconds")

    def load_model(self):
        """Load the YOLOv8 model with TensorRT if available"""
        load_start_time = time.time()
        try:
            # If we have a pre-converted TensorRT engine, use it
            if self.use_tensorrt and self.engine_path and self.engine_path.exists():
                logger.info(f"Loading TensorRT engine: {self.engine_path}")
                trt_load_start = time.time()
                
                # Different Ultralytics versions handle this differently
                try:
                    # Try newer style with format argument
                    self.model = YOLO(self.engine_path, task='detect')
                    logger.info("TensorRT engine loaded successfully with task parameter")
                except TypeError:
                    try:
                        # Try direct loading
                        self.model = YOLO(self.engine_path)
                        logger.info("TensorRT engine loaded directly")
                    except Exception as e:
                        logger.error(f"Failed to load TensorRT engine: {e}")
                        # Fall back to original model
                        self.model = YOLO(self.model_path)
                        logger.info("Falling back to PyTorch model")
                        self.use_tensorrt = False
                
                trt_load_time = time.time() - trt_load_start
                print(f"TensorRT engine loading took {trt_load_time:.4f} seconds")
            else:
                # Load the PyTorch model
                pytorch_load_start = time.time()
                logger.info(f"Loading PyTorch model: {self.model_path}")
                self.model = YOLO(self.model_path)
                
                # If TensorRT is requested but no engine found, let user know
                if self.use_tensorrt:
                    logger.info("TensorRT acceleration requested but no pre-converted engine found.")
                    logger.info("Please use convert_to_tensorrt.py to create an engine file for better performance.")
                    # We'll still use the PyTorch model
                    self.use_tensorrt = False
                
                pytorch_load_time = time.time() - pytorch_load_start
                print(f"PyTorch model loading took {pytorch_load_time:.4f} seconds")
                
            logger.info("Model loaded successfully")
        except Exception as e:
            logger.error(f"Error loading model: {e}")
            
            # Try as a fallback to just load the PyTorch model
            fallback_start = time.time()
            try:
                self.model = YOLO(self.model_path)
                self.use_tensorrt = False
                logger.info("Falling back to PyTorch model due to error")
                fallback_time = time.time() - fallback_start
                print(f"Fallback model loading took {fallback_time:.4f} seconds")
            except Exception as e2:
                logger.error(f"Fatal error loading model: {e2}")
                raise
        
        total_load_time = time.time() - load_start_time
        print(f"Total model loading took {total_load_time:.4f} seconds")

    def detect(self, frame):
        """
        Detect objects in a frame
        
        Args:
            frame: BGR image frame from OpenCV
            
        Returns:
            List of detections, each containing class_id, confidence, bounding box
        """
        start_time = time.time()
        detections = []
        
        try:
            # Preprocessing time measurement
            preprocess_start = time.time()
            # No explicit preprocessing in this code
            preprocess_time = time.time() - preprocess_start
            #print(f"Preprocessing took {preprocess_time:.4f} seconds")
            
            # Run inference using the loaded model
            inference_start = time.time()
            results = self.model.predict(
                frame,
                conf=self.conf_threshold,
                iou=self.iou_threshold,
                device=self.device,
                verbose=False
            )
            raw_inference_time = time.time() - inference_start
            #print(f"Raw inference took {raw_inference_time:.4f} seconds")
            
            # Process results
            postprocess_start = time.time()
            for result in results:
                boxes = result.boxes
                for box in boxes:
                    # Extract data
                    x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                    confidence = box.conf[0].cpu().numpy()
                    class_id = int(box.cls[0].cpu().numpy())
                    
                    # Add class_name directly to the detection
                    class_name = self.get_class_name(class_id)
                    
                    detections.append({
                        "class_id": class_id,
                        "class_name": class_name,
                        "confidence": float(confidence),
                        "bbox": (int(x1), int(y1), int(x2), int(y2))
                    })
            postprocess_time = time.time() - postprocess_start
            #print(f"Postprocessing took {postprocess_time:.4f} seconds")
            
        except Exception as e:
            logger.error(f"Error during detection: {e}")
            error_recovery_start = time.time()
            
            # If we're using TensorRT and it fails, try reloading with PyTorch model
            if self.use_tensorrt:
                logger.info("Detection with TensorRT failed. Falling back to PyTorch model.")
                self.use_tensorrt = False
                
                try:
                    # Reload the model as PyTorch
                    model_reload_start = time.time()
                    self.model = YOLO(self.model_path)
                    model_reload_time = time.time() - model_reload_start
                    #print(f"Model reload took {model_reload_time:.4f} seconds")
                    
                    # Try again with PyTorch
                    fallback_inference_start = time.time()
                    results = self.model.predict(
                        frame,
                        conf=self.conf_threshold,
                        iou=self.iou_threshold,
                        device=self.device,
                        verbose=False
                    )
                    fallback_inference_time = time.time() - fallback_inference_start
                    #print(f"Fallback inference took {fallback_inference_time:.4f} seconds")
                    
                    fallback_postprocess_start = time.time()
                    for result in results:
                        boxes = result.boxes
                        for box in boxes:
                            # Extract data
                            x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                            confidence = box.conf[0].cpu().numpy()
                            class_id = int(box.cls[0].cpu().numpy())
                            
                            # Add class_name directly to the detection
                            class_name = self.get_class_name(class_id)
                            
                            detections.append({
                                "class_id": class_id,
                                "class_name": class_name,
                                "confidence": float(confidence),
                                "bbox": (int(x1), int(y1), int(x2), int(y2))
                            })
                    fallback_postprocess_time = time.time() - fallback_postprocess_start
                    #print(f"Fallback postprocessing took {fallback_postprocess_time:.4f} seconds")
                    
                except Exception as e2:
                    logger.error(f"Fatal error during fallback detection: {e2}")
            
            error_recovery_time = time.time() - error_recovery_start
            print(f"Error recovery took {error_recovery_time:.4f} seconds")
            
        total_inference_time = time.time() - start_time
        #print(f"Total detection time: {total_inference_time:.4f} seconds")
        #print(f"Detections found: {len(detections)}")
        
        return detections, total_inference_time
        
    def get_class_name(self, class_id):
        """Get class name from class ID"""
        if self.model and hasattr(self.model, 'names'):
            return self.model.names.get(class_id, f"Class_{class_id}")
        elif 0 <= class_id < len(self.class_names):
            return self.class_names[class_id]
        else:
            return f"Class_{class_id}"
            
    def get_acceleration_info(self):
        """Get information about what acceleration is being used"""
        info = {
            "model": "YOLOv8",
            "device": self.device,
            "cuda_available": self.cuda_available,
            "opencv_cuda": self.opencv_cuda,
            "tensorrt": self.use_tensorrt,
            "precision": self.precision if self.use_tensorrt else "none"
        }
        return info
        
    def __del__(self):
        """Clean up resources"""
        cleanup_start = time.time()
        try:
            # Clean up PyTorch model
            if hasattr(self, 'model'):
                del self.model
                
            # Force CUDA garbage collection
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                
            cleanup_time = time.time() - cleanup_start
            print(f"Model cleanup took {cleanup_time:.4f} seconds")
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
