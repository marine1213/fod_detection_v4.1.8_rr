# pipeline_processor.py
import time
import cv2
import copy
import torch
from threading import Thread
from queue import Queue
from modules.object_tracker import ObjectTracker
from modules.crop import Crop

class PipelineProcessor:
    """Handles video processing, detection, and tracking"""
    
    def __init__(self, video_processor, detector, roi_manager, gps_decoder=None):
        # Core components
        self.video_processor = video_processor
        self.detector = detector
        self.roi_manager = roi_manager
        self.gps_decoder = gps_decoder
        
        # Initialize object tracker with 90 frames (3 sec at 30fps) disappearance threshold
        self.object_tracker = ObjectTracker(max_disappeared=90, iou_threshold=0.3)
        
        # Initialize cropper with specified overlap between adjacent crops
        self.cropper = Crop(target_size=640, overlap_percent=0.0)
        self.show_crop_visualization = False
        
        # FPS calculation
        self.frame_count = 0
        self.fps_update_time = time.time()
        self.fps = 0.0
        
        # Initialize Queue state for inter-thread communication
        self.frame_queue = Queue(maxsize=2)
        self.frame_queue_ui = Queue(maxsize=2)
        self.detections_queue = Queue(maxsize=2)
        self.detections_queue_ui = Queue(maxsize=2)
        self.tracked_objects_queue_ui = Queue(maxsize=2)
        
        # Threading control
        self.running = True
        self.processing_thread = None
        self.tracking_thread = None
        self.gps_thread = None
    
    def start_processing(self):
        """Start all processing threads"""
        self.processing_thread = Thread(target=self.process_frames, daemon=True)
        self.processing_thread.start()
        
        self.tracking_thread = Thread(target=self.tracking_frames, daemon=True)
        self.tracking_thread.start()
        
        if self.gps_decoder:
            self.gps_thread = Thread(target=self.gps_run, daemon=True)
            self.gps_thread.start()
    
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
                
                self._update_fps()
                
                # Create a copy of the original frame for visualization
                original_frame = frame.copy() if self.show_crop_visualization else None
                
                # Generate crops from the frame
                crops = self.cropper.generate_crops(frame)
                all_detections = []
                
                # Process each crop
                for crop_info in crops:
                    crop_img = crop_info['crop']
                    crop_bbox = crop_info['bbox']
                    
                    # Run detection on this crop
                    try:
                        detections, inference_time = self.detector.detect(crop_img)
                        
                        # Adjust detection coordinates to the original frame
                        for det in detections:
                            # Get coordinates relative to the crop
                            x1, y1, x2, y2 = det['bbox']
                            
                            # Translate to coordinates in the original frame
                            x1 += crop_bbox[0]
                            y1 += crop_bbox[1]
                            x2 += crop_bbox[0]
                            y2 += crop_bbox[1]
                            
                            # Update the detection with the new coordinates
                            det['bbox'] = (x1, y1, x2, y2)
                            
                            # Add to the combined detections list
                            all_detections.append(det)
                    except Exception as e:
                        print(f"Error in detection processing: {e}")
                        import traceback
                        traceback.print_exc()
                
                # Visualize crops on the original image if enabled
                if self.show_crop_visualization and original_frame is not None:
                    visualization = self.cropper.visualize_crops(original_frame, crops)
                    cv2.imshow("Crop Visualization", visualization)
                    cv2.waitKey(1)
                
                frame_entry = {"frame": frame, "timestamp": timestamp}
                # Queue frame, detections
                self.frame_queue.put(frame_entry)
                self.detections_queue.put(copy.deepcopy(all_detections))
                
            except Exception as e:
                print(f"Error in frame processing: {e}")
                time.sleep(0.1)  # Sleep on error to avoid busy waiting
    
    def tracking_frames(self):
        """Process tracking in a separate thread"""
        while self.running:
            try:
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
                
                # Pass tracking results to the UI
                self.tracked_objects_queue_ui.put(tracked_objects)
                
            except Exception as e:
                print(f"Error in tracking processing: {e}")
                import traceback
                traceback.print_exc()
                time.sleep(0.1)
    
    def gps_run(self):
        """Run GPS processing"""
        if self.gps_decoder:
            self.gps_decoder.run()
    
    def _update_fps(self):
        """Update the FPS calculation"""
        self.frame_count += 1
        current_time = time.time()
        elapsed = current_time - self.fps_update_time
        
        # Update FPS every second
        if elapsed > 1.0:
            self.fps = self.frame_count / elapsed
            self.fps_update_time = current_time
            self.frame_count = 0
    
    def get_fps(self):
        """Return current FPS value"""
        return self.fps
    
    def toggle_crop_visualization(self):
        """Toggle crop visualization"""
        self.show_crop_visualization = not self.show_crop_visualization
        if not self.show_crop_visualization:
            cv2.destroyWindow("Crop Visualization")
        return self.show_crop_visualization
    
    def stop(self):
        """Stop all processing threads"""
        self.running = False
        
        # Clear queues to unblock threads
        self._clear_queue(self.frame_queue)
        self._clear_queue(self.frame_queue_ui)
        self._clear_queue(self.detections_queue)
        self._clear_queue(self.detections_queue_ui)
        self._clear_queue(self.tracked_objects_queue_ui)
        
        # Wait for threads to finish
        if self.processing_thread and self.processing_thread.is_alive():
            self.processing_thread.join(timeout=1.0)
        if self.tracking_thread and self.tracking_thread.is_alive():
            self.tracking_thread.join(timeout=1.0)
        if self.gps_thread and self.gps_thread.is_alive():
            self.gps_thread.join(timeout=1.0)
        
        # Release CUDA memory if available
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    
    def _clear_queue(self, q):
        """Safely clear a queue to unblock threads"""
        try:
            while not q.empty():
                q.get_nowait()
        except:
            pass
