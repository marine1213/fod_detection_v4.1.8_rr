# roi_interaction.py
import numpy as np
import cv2

class ROIInteraction:
    def __init__(self, roi_manager, status_callback=None):
        self.roi_manager = roi_manager
        self.status_callback = status_callback
                
        # Initialize mouse state tracking
        self.mouse_down = False
        self.roi_drag_mode = False
        self.point_drag_mode = False
        self.last_mouse_pos = (0, 0)

        self.load_roi()

    def mouse_callback(self, event, x, y, flags, param):
        """Handle mouse events for ROI definition"""
        if not self.roi_manager:
            return

        if event == cv2.EVENT_LBUTTONDOWN:
            # Add ROI point
            self.roi_manager.add_point(x, y)
            print(f"ROI point added at ({x}, {y})")

            # If rectangle and 2 points added, complete automatically
            if self.roi_manager.roi_type == "rectangle" and len(self.roi_manager.roi_points) == 2:
                self.roi_manager.complete_roi()
                self.roi_enabled = self.roi_manager.roi_enabled

    def enhanced_mouse_callback(self, event, x, y, flags, param):
        """Enhanced mouse callback with drag support and visual feedback"""
        if not self.roi_manager:
            return

        # Update last mouse position for line preview
        self.last_mouse_pos = (x, y)
        self.roi_manager.last_mouse_pos = (x, y)

        # Mouse down - start potential drag or select point
        if event == cv2.EVENT_LBUTTONDOWN:
            self.mouse_down = True
            print("Clicked: (",x,y,")")

            # Priority 1: Check if we're clicking on a point (for selection/dragging)
            if self.roi_manager.roi_complete:
                if self.roi_manager.select_point(x, y, distance_threshold=10):
                    self.point_drag_mode = True
                    self.update_roi_status(f"Dragging point {self.roi_manager.selected_point_index}")
                    return

            # Priority 2: Check if we're clicking on an edge (for dragging entire ROI)
            if self.roi_manager.roi_complete and self.roi_manager.is_point_near_roi(x, y):
                if self.roi_manager.start_roi_drag(x, y):
                    self.roi_drag_mode = True
                    self.update_roi_status("Dragging entire ROI")
                    return

            # Priority 3: Add a new point (only in drawing mode)
            if self.roi_manager.drawing_mode and not self.roi_manager.roi_complete:
                if self.roi_manager.add_point(x, y):
                    self.update_roi_status(f"Added point {len(self.roi_manager.roi_points) - 1}")

                    # Auto-complete rectangle if we have 2 points
                    if self.roi_manager.roi_type == "rectangle" and len(self.roi_manager.roi_points) == 2:
                        self.roi_manager.complete_roi()
                        self.roi_enabled = self.roi_manager.roi_enabled
                        self.update_roi_status("Rectangle ROI completed")

        # Mouse move - update hover state or handle dragging
        elif event == cv2.EVENT_MOUSEMOVE:
            # Update hover state for point selection
            if not self.mouse_down and self.roi_manager.roi_complete:
                # Find if we're hovering over a point
                hover_found = False
                for i, point in enumerate(self.roi_manager.roi_points):
                    dist = np.sqrt((point[0] - x) ** 2 + (point[1] - y) ** 2)
                    if dist < 10:  # Hover threshold
                        self.roi_manager.hover_point_index = i
                        hover_found = True
                        self.update_roi_status(f"Hover point {i}")
                        break

                if not hover_found:
                    self.roi_manager.hover_point_index = -1

                    # Check if hovering near edge
                    if self.roi_manager.is_point_near_roi(x, y):
                        self.update_roi_status("Hover ROI edge (click to drag)")
                    else:
                        self.update_roi_status("ROI active")

            # Handle point dragging
            if self.mouse_down and self.point_drag_mode:
                self.roi_manager.move_selected_point(x, y)

            # Handle entire ROI dragging
            elif self.mouse_down and self.roi_drag_mode:
                self.roi_manager.drag_roi_to(x, y)

            # Preview line in drawing mode
            elif self.roi_manager.drawing_mode and len(self.roi_manager.roi_points) > 0:
                self.update_roi_status(f"Drawing ROI - Click to add point")

        # Mouse up - end dragging operations
        elif event == cv2.EVENT_LBUTTONUP:
            self.mouse_down = False

            if self.point_drag_mode:
                self.point_drag_mode = False
                self.update_roi_status("Point moved")

            if self.roi_drag_mode:
                self.roi_manager.stop_roi_drag()
                self.roi_drag_mode = False
                self.update_roi_status("ROI moved")

        # Right click - context-sensitive operations
        elif event == cv2.EVENT_RBUTTONDOWN:
            # If in drawing mode with polygon, complete the polygon
            if self.roi_manager.drawing_mode and self.roi_manager.roi_type == "polygon" and len(
                    self.roi_manager.roi_points) >= 3:
                self.roi_manager.complete_roi()
                self.roi_enabled = self.roi_manager.roi_enabled
                self.update_roi_status("Polygon ROI completed (right-click)")

            # If ROI complete and hovering over point, delete it
            elif self.roi_manager.roi_complete and self.roi_manager.hover_point_index >= 0:
                if len(self.roi_manager.roi_points) > 3 or self.roi_manager.roi_type == "rectangle":
                    idx = self.roi_manager.hover_point_index
                    if self.roi_manager.delete_selected_point():
                        self.update_roi_status(f"Deleted point {idx}")


    def reset_roi(self):
        """Start drawing a new ROI"""
        if self.roi_manager:
            self.roi_manager.start_drawing()
            self.roi_enabled = False
            self.update_roi_status("Drawing new ROI - click to add points")

    def edit_roi(self):
        """Enter ROI editing mode"""
        if self.roi_manager and self.roi_manager.roi_complete:
            # Toggle between viewing and editing
            if not self.roi_manager.drawing_mode:
                self.update_roi_status("ROI edit mode - drag points to move, right-click to delete")
            else:
                self.roi_manager.drawing_mode = False
                self.update_roi_status("ROI view mode")

    def toggle_roi(self):
        """Toggle ROI on/off"""
        if self.roi_manager:
            self.roi_enabled = self.roi_manager.toggle_roi()

    def complete_roi(self):
        """Complete the current ROI drawing"""
        if self.roi_manager and self.roi_manager.drawing_mode:
            if self.roi_manager.complete_roi():
                self.roi_enabled = self.roi_manager.roi_enabled
                self.update_roi_status("ROI completed")
                self.save_roi_to_file()
            else:
                self.update_roi_status("Cannot complete ROI - need at least 3 points for polygon")

    def delete_selected_point(self):
        """Delete the currently selected point in the ROI"""
        if self.roi_manager and self.roi_manager.selected_point_index >= 0:
            idx = self.roi_manager.selected_point_index
            if self.roi_manager.delete_selected_point():
                self.update_roi_status(f"Deleted point {idx}")
            else:
                self.update_roi_status("Cannot delete point - minimum points required")

    def on_roi_type_changed(self, roi_type):
        """Handle ROI type change"""
        if self.roi_manager:
            self.roi_manager.set_roi_type(roi_type)
            self.roi_type = roi_type
    
    def load_roi(self):
        """Load ROI từ các điểm hard-coded (ví dụ polygon 4 điểm)"""
        if self.roi_manager:
            try:
                with open('roi_config.txt', 'r') as f:
                    points = []
                    for line in f:
                        x, y = map(int, line.strip().split(','))
                        points.append((x, y))
                if len(points) >= 3:
                    polygon_points = [(0, 0), (2669, 25), (2688, 1456), (18, 1471)]
                    self.roi_manager.set_roi_type("polygon")
                    self.roi_manager.roi_points = points
                    self.roi_manager.roi_enabled = True
                    self.roi_manager.drawing_mode = True       # Cực kỳ quan trọng!
                    self.complete_roi()
                else:
                    self.update_roi_status("ROI config file invalid!")
            except Exception as e:
                self.update_roi_status(f"Error loading ROI config: {e}")

    def save_roi_to_file(self):
        if self.roi_manager and self.roi_manager.roi_complete:
            with open('roi_config.txt', 'w') as f:
                for x, y in self.roi_manager.roi_points:
                    f.write(f"{x},{y}\n")

    def update_roi_status(self, string_status):
        self.status_callback(string_status);