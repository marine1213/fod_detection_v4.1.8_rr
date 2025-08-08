# modules/object_tracker.py
import cv2
import numpy as np
import time
from datetime import datetime


class TrackedObject:
    """Class representing a tracked object"""

    def __init__(self, object_id, detection, frame, timestamp):
        self.object_id = object_id
        self.class_name = detection["class_name"]
        self.confidence = detection["confidence"]
        self.bbox = detection["bbox"]
        self.first_detected_time = timestamp
        self.last_updated_time = timestamp
        self.disappear_counter = 0
        self.is_in_roi = False

        # Crop the object from the frame with padding
        x1, y1, x2, y2 = self.bbox
        pad = 20
        h, w = frame.shape[:2]
        x1_pad = max(0, x1 - pad)
        y1_pad = max(0, y1 - pad)
        x2_pad = min(w, x2 + pad)
        y2_pad = min(h, y2 + pad)

        self.crop = frame[y1_pad:y2_pad, x1_pad:x2_pad].copy()

    def update(self, detection, frame, timestamp):
        """Update the tracked object with new detection"""
        self.confidence = detection["confidence"]
        self.bbox = detection["bbox"]
        self.last_updated_time = timestamp
        self.disappear_counter = 0

        # Update the crop
        x1, y1, x2, y2 = self.bbox
        pad = 20
        h, w = frame.shape[:2]
        x1_pad = max(0, x1 - pad)
        y1_pad = max(0, y1 - pad)
        x2_pad = min(w, x2 + pad)
        y2_pad = min(h, y2 + pad)

        self.crop = frame[y1_pad:y2_pad, x1_pad:x2_pad].copy()

    def mark_disappeared(self):
        """Mark the object as disappeared in the current frame"""
        self.disappear_counter += 1

    def get_lifetime(self):
        """Get the lifetime of the object in seconds"""
        return self.last_updated_time - self.first_detected_time

    def get_status(self):
        """Get the status of the object"""
        if self.disappear_counter == 0:
            return "Currently Displayed"
        else:
            return f"Not Displayed ({self.disappear_counter} frames)"


class ObjectTracker:
    """Class for tracking objects across frames using IoU matching"""

    def __init__(self, max_disappeared=90, iou_threshold=0.3):
        self.next_object_id = 0
        self.tracked_objects = {}  # Dictionary of tracked objects keyed by ID
        self.max_disappeared = max_disappeared  # Max number of frames before removing object
        self.iou_threshold = iou_threshold  # IoU threshold for matching

    def compute_iou(self, boxA, boxB):
        """Compute the Intersection over Union (IoU) of two bounding boxes"""
        # Determine the coordinates of the intersection rectangle
        xA = max(boxA[0], boxB[0])
        yA = max(boxA[1], boxB[1])
        xB = min(boxA[2], boxB[2])
        yB = min(boxA[3], boxB[3])

        # Compute the area of intersection
        interArea = max(0, xB - xA) * max(0, yB - yA)

        # Compute the area of both bounding boxes
        boxAArea = (boxA[2] - boxA[0]) * (boxA[3] - boxA[1])
        boxBArea = (boxB[2] - boxB[0]) * (boxB[3] - boxB[1])

        # Compute the IoU
        iou = interArea / float(boxAArea + boxBArea - interArea)

        return iou

    def update(self, detections, frame, timestamp, roi_manager=None):
        """Update the tracker with new detections"""
        # If no detections, mark all objects as disappeared
        if len(detections) == 0:
            for object_id in list(self.tracked_objects.keys()):
                self.tracked_objects[object_id].mark_disappeared()

                # Remove object if disappeared for too long
                if self.tracked_objects[object_id].disappear_counter > self.max_disappeared:
                    del self.tracked_objects[object_id]

            return self.tracked_objects

        # If no objects are currently being tracked, add all detections as new objects
        if len(self.tracked_objects) == 0:
            for detection in detections:
                self.tracked_objects[self.next_object_id] = TrackedObject(
                    self.next_object_id, detection, frame, timestamp)
                self.next_object_id += 1
        else:
            # Match detections to existing objects using IoU
            object_ids = list(self.tracked_objects.keys())
            object_bboxes = [self.tracked_objects[object_id].bbox for object_id in object_ids]

            # Compute IoU for all pairs of existing objects and new detections
            matched_indices = []

            for i, detection in enumerate(detections):
                best_iou = self.iou_threshold
                best_match = -1

                for j, object_id in enumerate(object_ids):
                    iou = self.compute_iou(detection["bbox"], object_bboxes[j])

                    if iou > best_iou:
                        best_iou = iou
                        best_match = j

                if best_match != -1:
                    # We found a match
                    matched_object_id = object_ids[best_match]
                    self.tracked_objects[matched_object_id].update(detection, frame, timestamp)
                    matched_indices.append((i, matched_object_id))

            # Get the detection indices that were not matched
            unmatched_detection_indices = set(range(len(detections))) - set([i for i, _ in matched_indices])

            # Get the object IDs that were not matched
            matched_object_ids = set([object_id for _, object_id in matched_indices])
            unmatched_object_ids = set(object_ids) - matched_object_ids

            # Add new objects for unmatched detections
            for i in unmatched_detection_indices:
                self.tracked_objects[self.next_object_id] = TrackedObject(
                    self.next_object_id, detections[i], frame, timestamp)
                self.next_object_id += 1

            # Mark unmatched objects as disappeared
            for object_id in unmatched_object_ids:
                self.tracked_objects[object_id].mark_disappeared()

                # Remove object if disappeared for too long
                if self.tracked_objects[object_id].disappear_counter > self.max_disappeared:
                    del self.tracked_objects[object_id]

        # Check if objects are in ROI
        if roi_manager:
            for object_id in self.tracked_objects:
                self.tracked_objects[object_id].is_in_roi = roi_manager.is_object_in_roi(
                    self.tracked_objects[object_id].bbox)

        return self.tracked_objects