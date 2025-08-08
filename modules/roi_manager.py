# modules/roi_manager.py
import cv2
import numpy as np
from config import DEFAULT_ROI_TYPE


class ROIManager:
    def __init__(self, roi_type=DEFAULT_ROI_TYPE):
        self.roi_type = roi_type  # "polygon" or "rectangle"
        self.roi_points = []
        self.roi_complete = False
        self.roi_enabled = False
        self.drawing_mode = False
        self.selected_point_index = -1
        self.drag_roi = False
        self.drag_start_pos = None
        self.hover_point_index = -1
        self.last_mouse_pos = (0, 0)
        self.min_point_distance = 10

    def set_roi_type(self, roi_type):
        """Set the ROI type (polygon or rectangle)"""
        if roi_type in ["polygon", "rectangle"]:
            self.roi_type = roi_type
            self.reset_roi()
        else:
            raise ValueError("ROI type must be 'polygon' or 'rectangle'")

    def add_point(self, x, y):
        """Add a point to the ROI with validation"""
        if not self.drawing_mode or self.roi_complete:
            return False

        if self.roi_type == "rectangle" and len(self.roi_points) >= 2:
            return False

        # Validate minimum distance from other points
        for point in self.roi_points:
            dist = np.sqrt((point[0] - x) ** 2 + (point[1] - y) ** 2)
            if dist < self.min_point_distance:
                return False

        self.roi_points.append((x, y))

        # For rectangle, complete ROI after adding the second point
        if self.roi_type == "rectangle" and len(self.roi_points) == 2:
            self.complete_roi()

        return True

    def complete_roi(self):
        """Complete the ROI definition with validation"""
        if not self.drawing_mode:
            return False

        if (self.roi_type == "polygon" and len(self.roi_points) >= 3) or \
                (self.roi_type == "rectangle" and len(self.roi_points) == 2):
            # Check for self-intersection in polygon
            if self.roi_type == "polygon" and self._is_self_intersecting():
                return False

            self.roi_complete = True
            self.roi_enabled = True
            self.drawing_mode = False
            return True
        return False

    def reset_roi(self):
        """Reset the ROI"""
        self.roi_points = []
        self.roi_complete = False
        self.roi_enabled = False

    def toggle_roi(self):
        """Toggle ROI on/off"""
        if self.roi_complete:
            self.roi_enabled = not self.roi_enabled
        return self.roi_enabled

    def is_point_in_roi(self, point):
        """Check if a point is inside the ROI"""
        if not self.roi_enabled or not self.roi_complete:
            return False

        x, y = point

        if self.roi_type == "rectangle":
            if len(self.roi_points) != 2:
                return False

            x1, y1 = self.roi_points[0]
            x2, y2 = self.roi_points[1]

            # Ensure x1,y1 is top-left and x2,y2 is bottom-right
            x_min, x_max = min(x1, x2), max(x1, x2)
            y_min, y_max = min(y1, y2), max(y1, y2)

            return x_min <= x <= x_max and y_min <= y <= y_max

        elif self.roi_type == "polygon":
            if len(self.roi_points) < 3:
                return False

            # Convert points to numpy array for cv2.pointPolygonTest
            contour = np.array(self.roi_points, dtype=np.int32).reshape((-1, 1, 2))

            # cv2.pointPolygonTest returns positive value if point is inside
            result = cv2.pointPolygonTest(contour, (x, y), False)
            return result >= 0

        return False

    def is_object_in_roi(self, bbox):
        """Check if an object (defined by its bounding box) is inside the ROI"""
        if not self.roi_enabled or not self.roi_complete:
            return False

        x1, y1, x2, y2 = bbox

        # Check if any corner of the bounding box is inside the ROI
        corners = [
            (x1, y1),  # top-left
            (x2, y1),  # top-right
            (x1, y2),  # bottom-left
            (x2, y2)  # bottom-right
        ]

        for corner in corners:
            if self.is_point_in_roi(corner):
                return True

        # Check if center of the bounding box is inside the ROI
        center_x = (x1 + x2) // 2
        center_y = (y1 + y2) // 2

        return self.is_point_in_roi((center_x, center_y))

    def draw_roi(self, frame):
        """Enhanced ROI drawing with editing indicators"""
        if not self.roi_points:
            return frame

        result = frame.copy()
        roi_color = (0, 255, 0) if self.roi_enabled else (0, 0, 255)
        roi_thickness = 2

        # Draw differently based on current state
        if self.drawing_mode and not self.roi_complete:
            # Draw lines between existing points
            for i in range(len(self.roi_points) - 1):
                cv2.line(result, self.roi_points[i], self.roi_points[i + 1], (255, 255, 0), roi_thickness)

            # Draw preview line to current mouse position
            if len(self.roi_points) > 0 and hasattr(self, 'last_mouse_pos'):
                cv2.line(result, self.roi_points[-1], self.last_mouse_pos, (255, 255, 0), 1, cv2.LINE_DASH)

            # Draw closing line for polygon if we have enough points
            if self.roi_type == "polygon" and len(self.roi_points) >= 2:
                cv2.line(result, self.roi_points[-1], self.roi_points[0], (255, 255, 0), 1, cv2.LINE_DASH)

        elif self.roi_type == "rectangle" and len(self.roi_points) == 2:
            x1, y1 = self.roi_points[0]
            x2, y2 = self.roi_points[1]
            cv2.rectangle(result, (x1, y1), (x2, y2), roi_color, roi_thickness)

            # Display dimensions
            width = abs(x2 - x1)
            height = abs(y2 - y1)
            area = width * height
            dim_text = f"{width}x{height}px ({area} px²)"
            cv2.putText(result, dim_text, (min(x1, x2), min(y1, y2) - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, roi_color, 1)

        elif self.roi_type == "polygon":
            # Draw lines between points
            for i in range(len(self.roi_points)):
                pt1 = self.roi_points[i]
                pt2 = self.roi_points[(i + 1) % len(self.roi_points)]
                cv2.line(result, pt1, pt2, roi_color, roi_thickness)

            # Display area
            if self.roi_complete:
                area = self.calculate_roi_area()
                area_text = f"Area: {int(area)} px²"
                text_pos = self.roi_points[0]
                cv2.putText(result, area_text, (text_pos[0], text_pos[1] - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, roi_color, 1)

        # Draw points
        for i, point in enumerate(self.roi_points):
            # Different visualization for selected point
            if i == self.selected_point_index:
                cv2.circle(result, point, 6, (0, 0, 255), -1)  # Red for selected
            elif i == self.hover_point_index:
                cv2.circle(result, point, 6, (255, 165, 0), -1)  # Orange for hover
            else:
                cv2.circle(result, point, 5, roi_color, -1)

            # Add point indices for reference
            cv2.putText(result, str(i), (point[0] + 7, point[1] + 7),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

        return result

    def start_drawing(self):
        """Enter ROI drawing mode"""
        self.reset_roi()
        self.drawing_mode = True
        self.roi_complete = False
        return True

    def stop_drawing(self):
        """Exit ROI drawing mode"""
        self.drawing_mode = False
        if len(self.roi_points) < 3 and self.roi_type == "polygon":
            # Incomplete polygon, reset
            self.reset_roi()
            return False
        return True

    def select_point(self, x, y, distance_threshold=10):
        """Select a point for editing"""
        if not self.roi_points or not self.roi_complete:
            return False

        closest_dist = float('inf')
        closest_idx = -1

        for i, point in enumerate(self.roi_points):
            dist = np.sqrt((point[0] - x) ** 2 + (point[1] - y) ** 2)
            if dist < closest_dist and dist < distance_threshold:
                closest_dist = dist
                closest_idx = i

        self.selected_point_index = closest_idx
        return closest_idx != -1

    def move_selected_point(self, x, y):
        """Move the selected point to a new position"""
        if self.selected_point_index < 0 or self.selected_point_index >= len(self.roi_points):
            return False

        # Validate point position (avoid self-intersection)
        if self.roi_type == "polygon" and len(self.roi_points) > 3:
            # Check with a simplified algorithm to avoid self-intersection
            # For complete implementation, use a proper polygon self-intersection algorithm
            pass

        self.roi_points[self.selected_point_index] = (x, y)
        return True

    def start_roi_drag(self, x, y):
        """Start dragging the entire ROI"""
        if not self.roi_complete or not self.is_point_near_roi(x, y):
            return False

        self.drag_roi = True
        self.drag_start_pos = (x, y)
        return True

    def drag_roi_to(self, x, y):
        """Drag the entire ROI to a new position"""
        if not self.drag_roi or not self.drag_start_pos:
            return False

        dx = x - self.drag_start_pos[0]
        dy = y - self.drag_start_pos[1]

        # Move all points
        for i in range(len(self.roi_points)):
            self.roi_points[i] = (self.roi_points[i][0] + dx, self.roi_points[i][1] + dy)

        self.drag_start_pos = (x, y)
        return True

    def stop_roi_drag(self):
        """Stop dragging the ROI"""
        self.drag_roi = False
        self.drag_start_pos = None
        return True

    def delete_selected_point(self):
        """Delete the currently selected point"""
        if self.selected_point_index < 0 or len(self.roi_points) <= 3:
            return False

        del self.roi_points[self.selected_point_index]
        self.selected_point_index = -1
        return True

    def add_point_between(self, index1, index2, x, y):
        """Add a new point between two existing points"""
        if index1 < 0 or index2 < 0 or index1 >= len(self.roi_points) or index2 >= len(self.roi_points):
            return False

        # Insert at the higher index
        insert_idx = max(index1, index2)
        self.roi_points.insert(insert_idx, (x, y))
        return True

    def is_point_near_roi(self, x, y, threshold=10):
        """Check if a point is near the ROI perimeter for selection"""
        if not self.roi_points or len(self.roi_points) < 2:
            return False

        # Check distance to each edge
        for i in range(len(self.roi_points)):
            p1 = self.roi_points[i]
            p2 = self.roi_points[(i + 1) % len(self.roi_points)]

            # Calculate point-to-line distance
            line_len = np.sqrt((p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2)
            if line_len == 0:
                continue

            # Distance formula for point to line segment
            dist = np.abs((p2[1] - p1[1]) * x - (p2[0] - p1[0]) * y + p2[0] * p1[1] - p2[1] * p1[0]) / line_len

            if dist < threshold:
                # Check if point is between the endpoints
                dot = (x - p1[0]) * (p2[0] - p1[0]) + (y - p1[1]) * (p2[1] - p1[1])
                if 0 <= dot <= line_len ** 2:
                    return True

        return False

    def calculate_roi_area(self):
        """Calculate the area of the ROI in pixels"""
        if not self.roi_complete or len(self.roi_points) < 3:
            return 0

        if self.roi_type == "rectangle" and len(self.roi_points) == 2:
            x1, y1 = self.roi_points[0]
            x2, y2 = self.roi_points[1]
            return abs(x2 - x1) * abs(y2 - y1)

        # For polygon, use Shoelace formula
        area = 0
        for i in range(len(self.roi_points)):
            x1, y1 = self.roi_points[i]
            x2, y2 = self.roi_points[(i + 1) % len(self.roi_points)]
            area += x1 * y2 - x2 * y1

        return abs(area) / 2.0

    def _is_self_intersecting(self):
        """Check if the polygon is self-intersecting"""
        # Simple implementation - can be improved with more robust algorithms
        if len(self.roi_points) < 4:  # Triangles can't self-intersect
            return False

        # For now, we'll return False to avoid complexity
        # In a full implementation, check all line segments for intersection
        return False