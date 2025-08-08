# modules/visualization_utils.py
import cv2
import time
import numpy as np
from datetime import datetime
from config import BOUNDING_BOX_COLORS


def annotate_frame(frame, detections, roi_manager=None, alert_info=None,
                   include_timestamp=True, fps_string=None, gps_string=None):
    """
    Annotate frame with detections, ROI, timestamp, GPS, and alert information

    Args:
        frame: Original frame to annotate
        detections: List of detections to draw
        roi_manager: ROI manager object for drawing ROI
        alert_info: Optional string with alert information to display
        include_timestamp: Whether to include timestamp overlay
        fps_string: FPS information string
        gps_string: GPS location information
    """
    # Make a copy to avoid modifying the original frame
    annotated_frame = frame.copy()

    # 1. Draw ROI if available
    if roi_manager and roi_manager.roi_enabled:
        annotated_frame = roi_manager.draw_roi(annotated_frame)

    # 2. Draw bounding boxes and labels for all detections
    for detection in detections:
        class_id = detection.get("class_id", 0)
        class_name = detection.get("class_name", "Unknown")
        confidence = detection.get("confidence", 0.0)
        bbox = detection.get("bbox", (0, 0, 0, 0))
        triggered_alert = detection.get("triggered_alert", False)

        # Extract bounding box coordinates
        x1, y1, x2, y2 = bbox

        # Determine color based on class (default to yellow if not found)
        color = BOUNDING_BOX_COLORS.get(class_name, BOUNDING_BOX_COLORS.get("default", (0, 255, 255)))

        # Use a thicker line for objects that triggered the alert
        thickness = 4 if triggered_alert else 2

        # Draw bounding box
        cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, thickness)

        # For alert-triggering objects, add a highlight effect
        if triggered_alert:
            # Draw a second, outer box with red color
            highlight_color = (0, 0, 255)  # Red in BGR
            cv2.rectangle(annotated_frame,
                          (x1 - 5, y1 - 5),
                          (x2 + 5, y2 + 5),
                          highlight_color,
                          2)

            # Add small triangular warning indicators at corners
            warning_size = 10
            # Top-left
            cv2.fillPoly(annotated_frame, [np.array([(x1, y1),
                                                     (x1 + warning_size, y1),
                                                     (x1, y1 + warning_size)])],
                         highlight_color)
            # Bottom-right
            cv2.fillPoly(annotated_frame, [np.array([(x2, y2),
                                                     (x2 - warning_size, y2),
                                                     (x2, y2 - warning_size)])],
                         highlight_color)

        # Draw label with confidence
        label = f"{class_name}: {confidence:.2f}"
        if triggered_alert:
            label = "⚠️ " + label  # Add warning emoji to triggering objects

        label_size, baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2)
        y1_label = max(y1, label_size[1] + 10)

        # Draw label background (with different color for triggers)
        bg_color = (0, 0, 255) if triggered_alert else color  # Red background for triggers
        cv2.rectangle(
            annotated_frame,
            (x1, y1_label - label_size[1] - 10),
            (x1 + label_size[0], y1_label),
            bg_color,
            cv2.FILLED
        )

        # Draw label text (white for triggers, black for others)
        text_color = (255, 255, 255) if triggered_alert else (0, 0, 0)
        cv2.putText(
            annotated_frame,
            label,
            (x1, y1_label - 7),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            text_color,
            2
        )

    # 3. Add timestamp at the bottom of the frame
    if include_timestamp:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cv2.putText(
            annotated_frame,
            timestamp,
            (10, annotated_frame.shape[0] - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (255, 255, 255),
            2
        )

    # 3.1. Add GPS location information if available
    if gps_string:
        # Position GPS text above timestamp
        y_pos = annotated_frame.shape[0] - 65
        cv2.putText(
            annotated_frame,
            gps_string,
            (10, y_pos),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (255, 255, 255),
            2
        )

    # 3.2. Add FPS information if provided (adjust position based on GPS overlay)
    if fps_string:
        y_pos = annotated_frame.shape[0] - 35
        cv2.putText(
            annotated_frame,
            fps_string,
            (10, y_pos),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (255, 255, 255),
            2
        )

    # 4. Add alert information if provided
    if alert_info:
        # Draw semi-transparent background for alert text
        overlay = annotated_frame.copy()
        cv2.rectangle(
            overlay,
            (0, 0),
            (annotated_frame.shape[1], 40),
            (0, 0, 255),
            cv2.FILLED
        )

        # Apply transparency
        alpha = 0.7
        annotated_frame = cv2.addWeighted(overlay, alpha, annotated_frame, 1 - alpha, 0)

        # Draw alert text
        cv2.putText(
            annotated_frame,
            f"ALERT: {alert_info}",
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (255, 255, 255),
            2
        )

    return annotated_frame

def create_tracking_panel(frame, tracked_objects, panel_width=300):
    """
    Create a tracking panel with information about tracked objects

    Args:
        frame: Original frame to append the panel to
        tracked_objects: Dictionary of tracked objects
        panel_width: Width of the tracking panel

    Returns:
        Frame with tracking panel appended to the right
    """
    h, w = frame.shape[:2]

    # Create a composite frame with the panel on the right
    composite = np.zeros((h, w + panel_width, 3), dtype=np.uint8)
    composite[:, :w] = frame

    # Fill the panel with dark gray
    composite[:, w:] = (50, 50, 50)

    # Add title to the panel
    cv2.putText(composite, "Object Tracking Panel", (w + 10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

    # Add tracking information
    total_objects = len(tracked_objects)
    cv2.putText(composite, f"Total Objects: {total_objects}", (w + 10, 60),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)

    # Sort objects by is_in_roi first, then by confidence
    sorted_objects = sorted(tracked_objects.values(),
                            key=lambda obj: (not obj.is_in_roi, obj.disappear_counter, -obj.confidence))

    # Display tracked objects
    y_offset = 90
    for obj in sorted_objects:
        # Skip if we're running out of space
        if y_offset > h - 100:
            cv2.putText(composite, f"+ {len(sorted_objects) - (y_offset - 90) // 150} more objects",
                        (w + 10, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
            break

        # Determine border color based on status
        border_color = (0, 255, 0)  # Green for current objects
        text_color = (255, 255, 255)  # White for text

        if obj.disappear_counter > 0:
            border_color = (0, 165, 255)  # Orange for disappeared objects

        if obj.is_in_roi:
            border_color = (0, 0, 255)  # Red for objects in ROI

        # Object header with ID and class
        header_bg = np.zeros((25, panel_width, 3), dtype=np.uint8)
        header_bg[:] = (70, 70, 70)
        composite[y_offset - 25:y_offset, w:w + panel_width] = header_bg

        cv2.putText(composite, f"ID: {obj.object_id} - {obj.class_name}",
                    (w + 10, y_offset - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.6, text_color, 1)

        # Resize the crop to fit in the panel
        if obj.crop is not None:
            crop_h, crop_w = obj.crop.shape[:2]
            display_w = panel_width - 20
            display_h = int(crop_h * (display_w / crop_w))

            # Limit height for very tall crops
            if display_h > 100:
                display_h = 100
                display_w = int(crop_w * (display_h / crop_h))

            try:
                resized_crop = cv2.resize(obj.crop, (display_w, display_h))

                # Draw border around crop
                bordered_crop = cv2.copyMakeBorder(resized_crop, 2, 2, 2, 2,
                                                   cv2.BORDER_CONSTANT, value=border_color)

                # Place on composite
                h_crop, w_crop = bordered_crop.shape[:2]
                panel_x = w + 10

                # Ensure we don't go outside the frame
                if y_offset + h_crop < h:
                    composite[y_offset:y_offset + h_crop, panel_x:panel_x + w_crop] = bordered_crop
            except Exception as e:
                print(f"Error resizing crop for object {obj.object_id}: {e}")

            # Add object details
            details_y = y_offset + display_h + 5

            # Confidence
            conf_text = f"Confidence: {obj.confidence:.2f}"
            cv2.putText(composite, conf_text, (w + 10, details_y + 15),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, text_color, 1)

            # Detection time
            time_text = f"Detected: {time.strftime('%H:%M:%S', time.localtime(obj.first_detected_time))}"
            cv2.putText(composite, time_text, (w + 10, details_y + 35),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, text_color, 1)

            # Lifetime
            lifetime_text = f"Lifetime: {obj.get_lifetime():.1f}s"
            cv2.putText(composite, lifetime_text, (w + 10, details_y + 55),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, text_color, 1)

            # Status
            status_text = obj.get_status()
            status_color = (0, 255, 0) if obj.disappear_counter == 0 else (0, 165, 255)
            cv2.putText(composite, status_text, (w + 10, details_y + 75),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, status_color, 1)

            # Update y_offset for next object (add spacing)
            y_offset += display_h + 110

            # Draw separator line
            cv2.line(composite, (w, y_offset - 20), (w + panel_width, y_offset - 20),
                     (100, 100, 100), 1)

    return composite
