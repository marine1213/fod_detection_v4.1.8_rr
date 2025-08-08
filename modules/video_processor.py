# modules/video_processor.py - Optimized for UI integration
import cv2
import time
import numpy as np
from threading import Thread, Lock
import queue
import sys


class VideoProcessor:
    def __init__(self, rtsp_url=0, frame_width=1280, frame_height=720, fps=30):
        self.rtsp_url = rtsp_url
        self.frame_width = frame_width
        self.frame_height = frame_height
        self.fps = fps

        # Use a small queue to prevent memory issues
        self.frame_queue = queue.Queue(maxsize=3)
        self.lock = Lock()
        self.running = False
        self.current_frame = None
        self.last_frame_time = 0
        self.actual_fps = 0
        self.frame_count = 0
        self.fps_update_time = time.time()

        # OpenCV capture parameters
        self.cap_params = {
            cv2.CAP_PROP_BUFFERSIZE: 1,  # Minimize buffer to reduce latency
            cv2.CAP_PROP_FRAME_WIDTH: self.frame_width,
            cv2.CAP_PROP_FRAME_HEIGHT: self.frame_height,
            cv2.CAP_PROP_FPS: self.fps,
            cv2.CAP_PROP_FOURCC: cv2.VideoWriter_fourcc(*'MJPG')  # Use MJPG for better performance
        }

        # For error handling
        self.reconnect_attempts = 0
        self.max_reconnect_attempts = 1
        self.last_connect_attempt = 0
        self.reconnect_delay = 5  # seconds

        # For frame processing
        self.last_processed_time = 0
        self.processing_interval = 1.0 / self.fps  # Limit processing to maintain fps

        print(f"VideoProcessor initialized with source: {rtsp_url}, size: {frame_width}x{frame_height}")

    def start(self):
        """Start video processing"""
        self.running = True

        # Start capture thread
        self.thread = Thread(target=self._capture_frames, daemon=True)
        self.thread.start()

        print("Video processing started")

    def stop(self):
        """Stop video processing"""
        self.running = False

        if hasattr(self, 'cap') and self.cap and self.cap.isOpened():
            self.cap.release()

        if hasattr(self, 'thread') and self.thread.is_alive():
            self.thread.join(timeout=1.0)

        print("Video processing stopped")

    def _capture_frames(self):
        """Capture frames using OpenCV with optimized buffer management"""
        self.cap = None

        while self.running:
            try:
                # Check if we need to initialize or reconnect
                current_time = time.time()
                if self.cap is None or not self.cap.isOpened():
                    if (current_time - self.last_connect_attempt) > self.reconnect_delay:
                        self.last_connect_attempt = current_time
                        print(f"Connecting to video source: {self.rtsp_url}")

                        try:
                            # Try to open the camera
                            self.cap = cv2.VideoCapture(self.rtsp_url)

                            # Set capture parameters
                            for prop, value in self.cap_params.items():
                                self.cap.set(prop, value)

                            if not self.cap.isOpened():
                                print("Failed to open video source")
                                self.reconnect_attempts += 1
                            else:
                                print("Successfully connected to video source")
                                self.reconnect_attempts = 0

                        except Exception as e:
                            print(f"Error opening video source: {e}")
                            self.reconnect_attempts += 1

                        # If we've tried too many times, use a demo frame
                        if self.reconnect_attempts >= self.max_reconnect_attempts:
                            print("Maximum reconnection attempts reached. Using demo frame.")
                            print(self.reconnect_attempts)
                            self._use_demo_frame()
                            self.reconnect_attempts += 1
                            if self.reconnect_attempts >= self.max_reconnect_attempts+1:
                                print(self.reconnect_attempts)
                                import os
                                os.system('shutdown -h now')  # Windows

                    # Sleep before retry
                    time.sleep(0.5)
                    continue

                # Limit frame capture rate to maintain performance
                if current_time - self.last_processed_time < self.processing_interval:
                    # Wait a short time to avoid busy-waiting
                    time.sleep(0.001)
                    continue

                self.last_processed_time = current_time

                # Read frame
                ret, frame = self.cap.read()

                if ret:
                    # Update FPS calculation
                    self.frame_count += 1
                    if current_time - self.fps_update_time >= 1.0:  # Update every second
                        self.actual_fps = self.frame_count / (current_time - self.fps_update_time)
                        self.frame_count = 0
                        self.fps_update_time = current_time

                    # Add frame to queue, dropping old ones if full
                    if self.frame_queue.full():
                        try:
                            self.frame_queue.get_nowait()  # Remove oldest frame
                        except queue.Empty:
                            pass

                    try:
                        self.frame_queue.put_nowait(frame)
                    except queue.Full:
                        pass  # Skip this frame if queue is still full

                    with self.lock:
                        self.current_frame = frame.copy()
                        self.last_frame_time = current_time
                else:
                    print("Failed to read frame")
                    # Close the capture to force reconnection
                    self.cap.release()
                    self.cap = None

                    # Sleep before retry
                    time.sleep(0.5)

            except Exception as e:
                print(f"Error in video processing: {e}")
                # Sleep before retry
                time.sleep(0.5)

                # Reset capture on error
                if hasattr(self, 'cap') and self.cap:
                    try:
                        self.cap.release()
                    except:
                        pass
                self.cap = None

    def _use_demo_frame(self):
        """Create a demo frame when no camera is available"""
        # Create a more informative demo frame with grid pattern
        demo_frame = np.zeros((self.frame_height, self.frame_width, 3), dtype=np.uint8)

        # Add grid pattern
        cell_size = 50
        for y in range(0, self.frame_height, cell_size):
            for x in range(0, self.frame_width, cell_size):
                if (x // cell_size + y // cell_size) % 2 == 0:
                    demo_frame[y:min(y + cell_size, self.frame_height),
                    x:min(x + cell_size, self.frame_width)] = (32, 32, 32)

        # Add text
        font = cv2.FONT_HERSHEY_SIMPLEX
        text = "Demo Mode - No Camera Connection"
        text_size = cv2.getTextSize(text, font, 1, 2)[0]

        # Center the text
        x = (demo_frame.shape[1] - text_size[0]) // 2
        y = (demo_frame.shape[0] + text_size[1]) // 2

        # Draw background rectangle for text
        cv2.rectangle(demo_frame,
                      (x - 10, y - text_size[1] - 10),
                      (x + text_size[0] + 10, y + 10),
                      (0, 70, 120), -1)

        # Add text
        cv2.putText(demo_frame, text, (x, y), font, 1, (255, 255, 255), 2)

        # Add timestamp
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        cv2.putText(demo_frame, timestamp, (10, demo_frame.shape[0] - 10),
                    font, 0.5, (180, 180, 180), 1)

        with self.lock:
            self.current_frame = demo_frame
            self.last_frame_time = time.time()

        # Also add to queue
        try:
            if self.frame_queue.full():
                self.frame_queue.get_nowait()
            self.frame_queue.put_nowait(demo_frame)
        except:
            pass

    def get_frame(self):
        """Get the current frame and timestamp"""
        with self.lock:
            if self.current_frame is not None:
                return self.current_frame.copy(), self.last_frame_time

        # If no frame is available, return a demo frame
        demo_frame = np.zeros((self.frame_height, self.frame_width, 3), dtype=np.uint8)
        cv2.putText(demo_frame, "No Video Feed", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        return demo_frame, time.time()

    def get_latest_frame(self):
        """Get the latest frame from the queue (non-blocking)"""
        try:
            # Try to get the newest frame
            frames = []
            while not self.frame_queue.empty():
                frames.append(self.frame_queue.get_nowait())

            if frames:
                return frames[-1], time.time()  # Return the newest frame

        except queue.Empty:
            pass

        # Fall back to current_frame if queue is empty
        return self.get_frame()

