import RPi.GPIO as GPIO
import threading
import time
from datetime import datetime
import os
import cv2

class GPIOButtonController:
    def __init__(self):
        self.pin_save = 31      # Pin cho nút lưu ảnh
        self.pin_shutdown = 33  # Pin cho nút tắt máy
        self.callback_save = None
        self.callback_shutdown = None
        self.setup_gpio()
        
    def setup_gpio(self):
        """Thiết lập GPIO"""
        GPIO.setmode(GPIO.BOARD)
        GPIO.setup(self.pin_save, GPIO.IN)
        GPIO.setup(self.pin_shutdown, GPIO.IN)
        
        # Thiết lập ngắt
        GPIO.add_event_detect(self.pin_save, GPIO.FALLING, 
                             callback=self._handle_save_button, 
                             bouncetime=300)
        GPIO.add_event_detect(self.pin_shutdown, GPIO.FALLING, 
                             callback=self._handle_shutdown_button, 
                             bouncetime=300)
    
    def _handle_save_button(self, channel):
        """Xử lý khi nút lưu được bấm"""
        if self.callback_save:
            threading.Thread(target=self.callback_save, daemon=True).start()
    
    def _handle_shutdown_button(self, channel):
        """Xử lý khi nút tắt máy được bấm"""
        if self.callback_shutdown:
            threading.Thread(target=self.callback_shutdown, daemon=True).start()
    
    def set_save_callback(self, callback):
        """Thiết lập callback cho nút lưu"""
        self.callback_save = callback
    
    def set_shutdown_callback(self, callback):
        """Thiết lập callback cho nút tắt máy"""
        self.callback_shutdown = callback
    
    def cleanup(self):
        """Dọn dẹp GPIO"""
        GPIO.cleanup()
