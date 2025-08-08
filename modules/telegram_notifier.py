# modules/telegram_notifier.py - Fixed for python-telegram-bot v20+ async API
import os
import sys
import time
import logging
import threading
import cv2
from datetime import datetime
import queue
import telebot
from telebot import apihelper
#version moi: thay python-telegram-bot bawngf pyTelegramBotAPI

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('telegram_alerts.log')
    ]
)
logger = logging.getLogger('TelegramNotifier')

# Import configuration
from config import (
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_THREAD_ID
)

# Default values
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_DELAY = 5
DEFAULT_IMAGE_QUALITY = 85


class TelegramNotifier:
    """Telegram notification system with proper async handling."""

    def __init__(self, bot_token=TELEGRAM_BOT_TOKEN, chat_id=TELEGRAM_CHAT_ID, thread_id=TELEGRAM_THREAD_ID):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.thread_id = thread_id

        # Message queue
        self.message_queue = queue.Queue()
        self.processing_active = False

        # Start queue processing thread
        self.start_queue_processor()

        logger.info("TelegramNotifier initialized")

    def start_queue_processor(self):
        """Start the background thread for processing the message queue."""
        self.processing_active = True
        self.queue_processor_thread = threading.Thread(
            target=self._process_queue,
            daemon=True
        )
        self.queue_processor_thread.start()
        logger.info("Message queue processor started")

    def send_alert(self, image_path=None, detection_info="Unknown detection", location="Unknown",
                   images=None, priority=1, gps_info=None):
        """Queue an alert to be sent to Telegram with GPS location data."""
        # Add to queue
        self.message_queue.put({
            'timestamp': time.time(),
            'retry_count': 0,
            'image_path': image_path,
            'images': images or [],
            'detection_info': detection_info,
            'location': location,
            'gps_info': gps_info or {},
            'processed': False
        })

        logger.info(f"Alert queued: {detection_info} at {location}")

    def _process_queue(self):
        """Async queue processor that runs in the background thread's event loop."""
        # Create a bot instance for this event loop
        
        # Cấu hình proxy SOCKS5
        apihelper.proxy = {
            'http': 'socks5h://127.0.0.1:10808',
            'https': 'socks5h://127.0.0.1:10808'
        }

        # Khởi tạo bot của bạn
        bot = telebot.TeleBot(self.bot_token)

        # Gửi tin nhắn thử nghiệm
        bot.send_message(self.chat_id, 'Bot đã kết nối qua proxy SOCKS5 thành công!')
        logger.info("Telegram bot created")
        
        while self.processing_active:
            try:
                # Process messages if we have any
                if not self.message_queue.empty():
                    # Get next message
                    message = self.message_queue.get()

                    # Try to send the message
                    success = self._send_message_async(bot, message)

                    if not success:
                        # If we haven't exceeded max retries, requeue
                        max_retries = getattr(self, 'max_retries', DEFAULT_MAX_RETRIES)
                        if message['retry_count'] < max_retries:
                            message['retry_count'] += 1
                            # Add back to queue with delay
                            self.message_queue.put(message)
                            retry_delay = getattr(self, 'retry_delay', DEFAULT_RETRY_DELAY)
                            logger.info(f"Message requeued for retry {message['retry_count']}")
                            time.sleep(retry_delay)  # Async delay
                        else:
                            logger.error(f"Failed to send message after {max_retries} retries")
                else:
                    # No messages to process, sleep to avoid busy waiting
                    time.sleep(1.0)

            except Exception as e:
                logger.error(f"Error in async queue processor: {e}")
                time.sleep(2.0)

    def _send_message_async(self, bot, message):
        """Send a message to Telegram using async API with GPS coordinates."""
        if not bot:
            logger.warning("Cannot send message: Bot not available")
            return False

        try:
            # Check if this is a document message (PDF report)
            if 'document_path' in message and os.path.exists(message['document_path']):
                # Send document with caption
                try:
                    with open(message['document_path'], 'rb') as document_file:
                        if self.thread_id:
                            bot.send_document(
                                chat_id=self.chat_id,
                                document=document_file,
                                caption=message.get('caption', 'FOD Detection Report'),
                                message_thread_id=self.thread_id
                            )
                        else:
                            bot.send_document(
                                chat_id=self.chat_id,
                                document=document_file,
                                caption=message.get('caption', 'FOD Detection Report')
                            )
                    logger.info(f"Document sent to Telegram: {message['document_path']}")
                    return True
                except Exception as doc_error:
                    logger.error(f"Error sending document: {doc_error}")
                    return False

            # Check if we have an image
            image_path = message.get('image_path')
            has_image = image_path and os.path.exists(image_path)

            # Format the message text with GPS coordinates if available
            text = message.get('caption', '')
            if not text:
                # Add GPS location if available
                gps_info = message.get('gps_info', {})
                location_str = message.get('location', 'Unknown')

                # If we have GPS coordinates, format them and include Google Maps link
                if gps_info and 'latitude' in gps_info and 'longitude' in gps_info:
                    lat = gps_info['latitude']
                    lon = gps_info['longitude']
                    google_maps_link = f"https://maps.google.com/?q={lat},{lon}"
                    location_str = f"{location_str}\n📍 GPS: {lat:.6f}, {lon:.6f}\n🗺️ [View on Google Maps]({google_maps_link})"

                text = (
                    f"🚨 FOD DETECTION ALERT 🚨\n\n"
                    f"Objects Detected: {message.get('detection_info', 'Unknown')}\n"
                    f"Location: {location_str}\n"
                    f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                )

            # Send message with image(s) if available
            if has_image:
                try:
                    # Prepare image for sending
                    with open(image_path, 'rb') as photo_file:
                        # Send with proper awaiting
                        if self.thread_id:
                            bot.send_photo(
                                chat_id=self.chat_id,
                                photo=photo_file,
                                caption=text,
                                message_thread_id=self.thread_id
                            )
                        else:
                            bot.send_photo(
                                chat_id=self.chat_id,
                                photo=photo_file,
                                caption=text
                            )
                except Exception as img_error:
                    logger.error(f"Error sending image: {img_error}")
                    # Fallback to text-only
                    if self.thread_id:
                        bot.send_message(
                            chat_id=self.chat_id,
                            text=text,
                            message_thread_id=self.thread_id
                        )
                    else:
                        bot.send_message(
                            chat_id=self.chat_id,
                            text=text
                        )
            else:
                # Send text-only message
                if self.thread_id:
                    bot.send_message(
                        chat_id=self.chat_id,
                        text=text,
                        message_thread_id=self.thread_id
                    )
                else:
                    bot.send_message(
                        chat_id=self.chat_id,
                        text=text
                    )

            # Send additional images if any
            try:
                additional_images = message.get('images', [])
                for img_path in additional_images:
                    if img_path and os.path.exists(img_path) and img_path != image_path:
                        with open(img_path, 'rb') as photo_file:
                            if self.thread_id:
                                bot.send_photo(
                                    chat_id=self.chat_id,
                                    photo=photo_file,
                                    message_thread_id=self.thread_id
                                )
                            else:
                                bot.send_photo(
                                    chat_id=self.chat_id,
                                    photo=photo_file
                                )
                            # Small delay between sending images to avoid rate limits
                            time.sleep(0.5)
            except Exception as e:
                logger.error(f"Error sending additional images: {e}")

            logger.info("Alert sent to Telegram successfully")
            return True

        except Exception as e:
            logger.error(f"Error sending message: {e}")
            return False

    def __del__(self):
        """Clean up resources."""
        self.processing_active = False
        if hasattr(self, 'queue_processor_thread') and self.queue_processor_thread.is_alive():
            self.queue_processor_thread.join(timeout=1.0)
        logger.info("TelegramNotifier cleanup completed")
