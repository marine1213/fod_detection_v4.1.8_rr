import cv2
import numpy as np
from typing import List, Dict, Tuple, Any

class Crop:
    def __init__(self, target_size: int = 640, overlap_percent: float = 0.2,
                 min_crop_ratio: float = 0.6, frame_height: int = None, frame_width: int = None):
        """Initialize cropping parameters and precompute crop positions.

        Args:
            target_size: The target size for crops (both width and height)
            overlap_percent: Percentage of overlap between adjacent crops (0.0 to 0.5)
            min_crop_ratio: Minimum ratio of a crop size to target_size to consider it valid
            frame_height: Height of the input frame
            frame_width: Width of the input frame
        """
        self.target_size = target_size
        self.overlap_percent = max(0.0, min(0.5, overlap_percent))
        self.overlap_pixels = int(self.target_size * self.overlap_percent)
        self.min_crop_ratio = min_crop_ratio
        self.stride = self.target_size - self.overlap_pixels

        # Store frame dimensions
        self.frame_height = frame_height
        self.frame_width = frame_width

        # Precompute crop positions
        if self.frame_height is not None and self.frame_width is not None:
            self.x_positions = self._calculate_positions(self.frame_width)
            self.y_positions = self._calculate_positions(self.frame_height)
        else:
            self.x_positions = []
            self.y_positions = []

        # Store crop configuration
        self.crop_config = None  # Will store the configuration array
        
        # Store crop configuration for round robin
        self.round_robin_settings = None
        self._rr_index = 0

    def generate_crops(self, frame: np.ndarray) -> List[Dict[str, Any]]:
        """Generate crops using precomputed positions.

        Args:
            frame: Input frame of size (frame_height, frame_width)

        Returns:
            List of dictionaries containing:
                - 'crop': The cropped image
                - 'bbox': (x, y, width, height) coordinates of crop in original frame
        """
        height, width = frame.shape[:2]

        # If frame dimensions have changed since initialization, recalculate positions
        if height != self.frame_height or width != self.frame_width:
            self.frame_height = height
            self.frame_width = width
            self.x_positions = self._calculate_positions(width)
            self.y_positions = self._calculate_positions(height)
            self.crop_config = None

        # If this is the first run, calculate and store the crop configuration
        if self.crop_config is None:
            self.crop_config = []

            # First handle the center crop if image is large enough
            if width >= self.target_size and height >= self.target_size:
                center_x = width // 2 - self.target_size // 2
                center_y = height // 2 - self.target_size // 2
                center_x = max(0, min(center_x, width - self.target_size))
                center_y = max(0, min(center_y, height - self.target_size))
                self.crop_config.append((center_x, center_y, self.target_size, self.target_size))

            # Generate all grid crops using precomputed positions
            for y in self.y_positions:
                for x in self.x_positions:
                    right_edge = min(x + self.target_size, width)
                    bottom_edge = min(y + self.target_size, height)
                    actual_width = right_edge - x
                    actual_height = bottom_edge - y

                    # Skip crops that are too small compared to target size
                    if (actual_width < self.target_size * self.min_crop_ratio or
                            actual_height < self.target_size * self.min_crop_ratio):
                        continue

                    # Skip if this would be the same as the center crop
                    if self.crop_config:
                        center_x, center_y, _, _ = self.crop_config[0]
                        if (x, y) == (center_x, center_y):
                            continue

                    # Add edge configuration
                    if x + self.target_size == width or y + self.target_size == height:
                        self.crop_config.append((x, y, self.target_size, self.target_size))

                    if actual_width >= self.target_size * self.min_crop_ratio and actual_height >= self.target_size * self.min_crop_ratio:
                        # Ensure the crop stays within the frame boundaries
                        new_x = min(max(x, 0), width - self.target_size)
                        new_y = min(max(y, 0), height - self.target_size)

                        # If the frame is smaller than target size but meets min_ratio, adjust the crop size
                        if width < self.target_size or height < self.target_size:
                            crop_width = min(actual_width, self.target_size)
                            crop_height = min(actual_height, self.target_size)
                        else:
                            crop_width = self.target_size
                            crop_height = self.target_size

                        self.crop_config.append((new_x, new_y, crop_width, crop_height))

        # Generate crops using the precomputed configuration
        crops = []
        for config in self.crop_config:
            x, y, w, h = config
            crop = frame[y:y + h, x:x + w].copy()
            crops.append({
                'crop': crop,
                'bbox': (x, y, w, h)
            })

        return crops

    def _calculate_positions(self, dimension: int) -> List[int]:
        """Calculate grid positions along a single dimension with overlap"""
        if dimension <= self.target_size:
            return [0]

        positions = []
        current = 0
        positions.append(0)

        # Calculate middle positions with stride
        current += self.stride
        while current + self.target_size <= dimension:
            positions.append(current)
            current += self.stride

        # Always include position that ends at the edge
        if dimension > self.target_size and positions[-1] + self.target_size < dimension:
            positions.append(dimension - self.target_size)

        return positions

    def _pad_small_image(self, frame: np.ndarray) -> Dict[str, Any]:
        """Center-pad small images to target size"""
        height, width = frame.shape[:2]

        # Calculate padding
        pad_x = max(0, (self.target_size - width) // 2)
        pad_y = max(0, (self.target_size - height) // 2)

        # Create padded image
        if len(frame.shape) == 3:  # Color image
            padded = np.zeros((self.target_size, self.target_size, frame.shape[2]), dtype=frame.dtype)
        else:  # Grayscale
            padded = np.zeros((self.target_size, self.target_size), dtype=frame.dtype)

        # Place original image in center
        padded[pad_y:pad_y + height, pad_x:pad_x + width] = frame

        return {
            'crop': padded,
            'bbox': (0, 0, width, height),
            'padded': True,
            'pad_info': (pad_x, pad_y)
        }

    def visualize_crops(self, frame: np.ndarray, crops: List[Dict[str, Any]],
                        color: Tuple[int, int, int] = (0, 255, 0),
                        alpha: float = 0.3) -> np.ndarray:
        """Draw rectangles or overlays on the original image for each cropped region.

        Args:
            frame: Original input frame
            crops: List of crop dictionaries from generate_crops
            color: BGR color for visualization
            alpha: Transparency for overlays (0.0 to 1.0)

        Returns:
            Visualization image with crop regions marked
        """
        vis_img = frame.copy()
        overlay = vis_img.copy()

        # Draw all crop regions
        for i, crop_info in enumerate(crops):
            x, y, w, h = crop_info['bbox']

            # Draw filled rectangle on overlay
            cv2.rectangle(overlay, (x, y), (x + w, y + h), color, -1)

            # Draw outline and label on main image
            cv2.rectangle(vis_img, (x, y), (x + w, y + h), color, 2)
            cv2.putText(vis_img, f"Crop {i + 1}", (x + 5, y + 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

        # Blend overlay with original
        cv2.addWeighted(overlay, alpha, vis_img, 1 - alpha, 0, vis_img)

        return vis_img

    # def round_robin_generate_crop(self, frame):
    #     height, width = frame.shape[:2]
    #     crop_w = min(self.target_size, width // 2)
    #     crop_h = min(self.target_size, height // 2)

    #     if (
    #         self.round_robin_settings is None or
    #         len(self.round_robin_settings) != 4 or
    #         self.frame_height != height or
    #         self.frame_width != width
    #     ):
    #         mid_x = width // 2
    #         mid_y = height // 2

    #         # 4 crops: top-left, top-right, bottom-left, bottom-right (central area)
    #         self.round_robin_settings = [
    #             (mid_x - crop_w, mid_y - crop_h, crop_w, crop_h),  # top-left
    #             (mid_x,         mid_y - crop_h, crop_w, crop_h),   # top-right
    #             (mid_x - crop_w, mid_y,         crop_w, crop_h),   # bottom-left
    #             (mid_x,         mid_y,         crop_w, crop_h),    # bottom-right
    #         ]
    #         self.frame_height = height
    #         self.frame_width = width
    #         self._rr_index = 0

    #     config = self.round_robin_settings[self._rr_index]
    #     x, y, w, h = config
    #     x = max(0, min(x, width - w))
    #     y = max(0, min(y, height - h))
    #     crop = frame[y:y + h, x:x + w].copy()
    #     self._rr_index = (self._rr_index + 1) % 4
    #     return {'crop': crop, 'bbox': (x, y, w, h)}

    def round_robin_generate_crop(self, frame):
        height, width = frame.shape[:2]
        crop_w = self.target_size
        crop_h = self.target_size

        # Cache settings if needed
        if (self.round_robin_settings is None or
            self.frame_height != height or
            self.frame_width != width):
            self.round_robin_settings = self._compute_all_crops(width, height, crop_w, crop_h)
            self.frame_height = height
            self.frame_width = width
            self._rr_index_S = 0  # Index in S
            self._rr_index_Sremain = 0  # Index in Sremain
            self._alternate_flag = True  # True for S, False for Sremain

        crops_S, crops_Sremain = self.round_robin_settings

        # Alternate between S and Sremain
        if self._alternate_flag:
            crop_list = crops_S
            idx = self._rr_index_S
            self._rr_index_S = (self._rr_index_S + 1) % len(crops_S)
        else:
            crop_list = crops_Sremain
            idx = self._rr_index_Sremain
            self._rr_index_Sremain = (self._rr_index_Sremain + 1) % len(crops_Sremain)
        self._alternate_flag = not self._alternate_flag

        x, y, w, h = crop_list[idx]
        x = max(0, min(x, width - w))
        y = max(0, min(y, height - h))
        crop = frame[y:y + h, x:x + w].copy()
        return {'crop': crop, 'bbox': (x, y, w, h)}

    def _compute_all_crops(self, width, height, crop_w, crop_h):
        # S: central 4 quadrants
        mid_x = width // 2
        mid_y = height // 2
        S = [
            (mid_x - crop_w, mid_y - crop_h, crop_w, crop_h),  # top-left
            (mid_x,         mid_y - crop_h, crop_w, crop_h),   # top-right
            (mid_x - crop_w, mid_y,         crop_w, crop_h),   # bottom-left
            (mid_x,         mid_y,         crop_w, crop_h),    # bottom-right
        ]
        # Sremain: all grid crops except those overlapping with S significantly
        overlap_threshold = crop_w // 3  # avoid strong intersection, adjust as needed

        grid_crops = []
        x_positions = self._calculate_positions(width)
        y_positions = self._calculate_positions(height)
        for y in y_positions:
            for x in x_positions:
                crop_rect = (x, y, crop_w, crop_h)
                # Skip if too close to any S crop (i.e., overlapping center crops)
                if not any(self._rects_close(crop_rect, s, overlap_threshold) for s in S):
                    grid_crops.append(crop_rect)
        return S, grid_crops

    def _rects_close(self, r1, r2, threshold):
        x1, y1, w1, h1 = r1
        x2, y2, w2, h2 = r2
        center_1 = (x1 + w1 // 2, y1 + h1 // 2)
        center_2 = (x2 + w2 // 2, y2 + h2 // 2)
        dx = abs(center_1[0] - center_2[0])
        dy = abs(center_1[1] - center_2[1])
        return dx < threshold and dy < threshold
