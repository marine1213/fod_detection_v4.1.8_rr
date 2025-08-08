# modules/report_generator.py
import os
import time
import datetime
import cv2
import numpy as np
import tempfile
from pathlib import Path
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image as ReportLabImage
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch
from io import BytesIO
import matplotlib.pyplot as plt
import logging
from PIL import Image as PILImage

# Configure logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger('ReportGenerator')


class ReportGenerator:
    """Class for generating PDF reports from tracked objects"""

    def __init__(self, telegram_notifier=None, gps_manager=None):
        self.telegram_notifier = telegram_notifier
        self.gps_manager = gps_manager  # Store GPS manager reference

        # Create output directory for reports
        try:
            # First try to use local directory
            self.report_dir = Path("report_output")
            self.report_dir.mkdir(exist_ok=True)
            logger.info(f"Using system local directory for reports: {self.report_dir}")
        except Exception as e:
            # Fallback to system temp directory
            logger.warning(f"Couldn't use local directory: {e}, using system temp")
            system_temp = tempfile.gettempdir()
            self.report_dir = Path(system_temp) / "fod_reports"
            self.report_dir.mkdir(exist_ok=True)

        logger.info(f"Initialized report generator with output dir: {self.report_dir}")

    def generate_report(self, tracked_objects, selected_objects=None, include_images=True):
        """Generate a PDF report of tracked objects

        Args:
            tracked_objects: Dictionary of tracked objects
            selected_objects: List of IDs of selected objects (if None, use all)
            include_images: Whether to include object images in the report

        Returns:
            Path to the generated PDF
        """
        logger.info(
            f"Generating report with {len(tracked_objects)} objects, {len(selected_objects) if selected_objects else 'all'} selected")

        if selected_objects is None:
            selected_objects = list(tracked_objects.keys())

        # Filter objects
        objects_to_report = {obj_id: tracked_objects[obj_id] for obj_id in selected_objects if
                             obj_id in tracked_objects}

        if not objects_to_report:
            logger.warning("No objects selected for report")
            return None

        # Create report filename with timestamp
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        report_filename = f"detection_report_{timestamp}.pdf"
        report_path = self.report_dir / report_filename

        try:
            # Generate PDF
            logger.info(f"Creating PDF at {report_path}")
            doc = SimpleDocTemplate(str(report_path), pagesize=A4)
            styles = getSampleStyleSheet()
            elements = []

            # Title
            title_style = styles["Heading1"]
            title = Paragraph(f"FOD Detection Report - {timestamp}", title_style)
            elements.append(title)
            elements.append(Spacer(1, 0.25 * inch))

            # Summary section
            logger.info("Adding summary section")
            self._add_summary_section(elements, objects_to_report, styles)

            # Object table
            logger.info("Adding object table")
            self._add_object_table(elements, objects_to_report, styles)

            # Object images (if requested)
            if include_images:
                logger.info("Adding object images")
                try:
                    self._add_object_images_in_memory(elements, objects_to_report, styles)
                except Exception as img_error:
                    logger.error(f"Error adding images to report: {img_error}", exc_info=True)
                    # Add error message to report
                    elements.append(Paragraph(f"Error including images: {img_error}", styles["Normal"]))

            # Build the PDF
            logger.info("Building PDF document")
            doc.build(elements)

            logger.info(f"Report generated: {report_path}")
            return report_path

        except Exception as e:
            logger.error(f"Failed to generate report: {e}", exc_info=True)
            return None

    def _add_summary_section(self, elements, objects, styles):
        """Add summary section to the report with GPS location information"""
        # Heading
        elements.append(Paragraph("Summary Information", styles["Heading2"]))
        elements.append(Spacer(1, 0.1 * inch))

        # Count objects by class
        class_counts = {}
        roi_count = 0
        confidence_sum = 0

        for obj in objects.values():
            # Count by class
            if obj.class_name in class_counts:
                class_counts[obj.class_name] += 1
            else:
                class_counts[obj.class_name] = 1

            # Count objects in ROI
            if obj.is_in_roi:
                roi_count += 1

            # Sum confidence for average
            confidence_sum += obj.confidence

        # Calculate average confidence
        avg_confidence = confidence_sum / len(objects) if objects else 0

        # Create summary text
        summary_text = [
            f"Total Objects Detected: {len(objects)}",
            f"Objects Inside ROI: {roi_count}",
            f"Average Confidence: {avg_confidence:.2f}",
            f"Object Types Detected: {len(class_counts)}",
            "\nBreakdown by Object Type:"
        ]

        for class_name, count in class_counts.items():
            summary_text.append(f"- {class_name}: {count}")

        # Add summary to elements
        for line in summary_text:
            elements.append(Paragraph(line, styles["Normal"]))

        # Add a pie chart of object classes
        if class_counts:
            try:
                self._add_class_chart(elements, class_counts)
            except Exception as chart_error:
                logger.error(f"Failed to create class chart: {chart_error}", exc_info=True)
                elements.append(Paragraph(f"(Chart generation failed: {chart_error})", styles["Normal"]))

        # Add GPS location information if available
        if self.gps_manager and self.gps_manager.has_valid_location():
            gps_info = self.gps_manager.get_location_dict()
            lat = gps_info.get('latitude')
            lon = gps_info.get('longitude')
            alt = gps_info.get('altitude')
            speed = gps_info.get('speed')
            timestamp = gps_info.get('timestamp')

            # Create location section
            elements.append(Paragraph("Location Information", styles["Heading3"]))
            elements.append(Spacer(1, 0.1 * inch))

            # Format GPS data
            location_text = [
                f"GPS Coordinates: {lat:.6f}° {lat >= 0 and 'N' or 'S'}, {lon:.6f}° {lon >= 0 and 'E' or 'W'}",
                f"Altitude: {alt:.1f} meters",
            ]

            if speed is not None:
                location_text.append(f"Speed: {speed:.1f} km/h")

            if timestamp:
                location_text.append(f"GPS Fix Time: {timestamp.strftime('%Y-%m-%d %H:%M:%S')}")

            # Add Google Maps URL
            maps_url = f"https://maps.google.com/?q={lat},{lon}"
            location_text.append(f"Location URL: {maps_url}")

            # Add to report
            for line in location_text:
                elements.append(Paragraph(line, styles["Normal"]))
        else:
            elements.append(Paragraph("Location: GPS data not available", styles["Normal"]))

        elements.append(Spacer(1, 0.25 * inch))

    def _add_class_chart(self, elements, class_counts):
        """Add pie chart of object classes"""
        # Create pie chart using matplotlib
        plt.figure(figsize=(6, 4))
        plt.pie(list(class_counts.values()), labels=list(class_counts.keys()), autopct='%1.1f%%')
        plt.title('Objects by Class')

        # Save chart to buffer
        img_buffer = BytesIO()
        plt.savefig(img_buffer, format='png')
        img_buffer.seek(0)

        # Add chart to report directly from memory
        chart_img = ReportLabImage(img_buffer, width=4 * inch, height=3 * inch)
        elements.append(chart_img)

        # Close matplotlib figure to free memory
        plt.close()

    def _add_object_table(self, elements, objects, styles):
        """Add table of detected objects"""
        # Heading
        elements.append(Paragraph("Detected Objects", styles["Heading2"]))
        elements.append(Spacer(1, 0.1 * inch))

        # Create table data
        table_data = [["ID", "Class", "Confidence", "In ROI", "Detection Time", "Lifetime (s)"]]

        for obj_id, obj in objects.items():
            detection_time = time.strftime('%H:%M:%S', time.localtime(obj.first_detected_time))
            lifetime = f"{obj.get_lifetime():.1f}"
            in_roi = "Yes" if obj.is_in_roi else "No"

            table_data.append([
                str(obj_id),
                obj.class_name,
                f"{obj.confidence:.2f}",
                in_roi,
                detection_time,
                lifetime
            ])

        # Create table
        if len(table_data) > 1:  # Only create if we have data
            table = Table(table_data, repeatRows=1)

            # Style the table
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ]))

            # Add alternating row colors
            for i in range(1, len(table_data)):
                if i % 2 == 0:
                    bg_color = colors.lightgrey
                else:
                    bg_color = colors.white

                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, i), (-1, i), bg_color)
                ]))

                # Highlight ROI objects
                if table_data[i][3] == "Yes":  # If in ROI
                    table.setStyle(TableStyle([
                        ('BACKGROUND', (3, i), (3, i), colors.lightcoral)
                    ]))

            elements.append(table)
        else:
            elements.append(Paragraph("No objects to display in table", styles["Normal"]))

        elements.append(Spacer(1, 0.25 * inch))

    def _add_object_images_in_memory(self, elements, objects, styles):
        """Add thumbnail images of objects using in-memory processing"""
        # Heading
        elements.append(Paragraph("Object Images", styles["Heading2"]))
        elements.append(Spacer(1, 0.1 * inch))

        # Create a placeholder image for errors
        placeholder_buffer = self._create_placeholder_image()

        # Organize objects into groups of 2 for display
        obj_items = list(objects.items())
        obj_groups = [obj_items[i:i + 2] for i in range(0, len(obj_items), 2)]

        for group in obj_groups:
            # Create data for this row
            row_data = []

            for obj_id, obj in group:
                try:
                    if hasattr(obj, 'crop') and obj.crop is not None and isinstance(obj.crop,
                                                                                    np.ndarray) and obj.crop.size > 0:
                        # Validate that crop is a proper image
                        if len(obj.crop.shape) < 2 or (len(obj.crop.shape) == 3 and obj.crop.shape[2] not in [1, 3, 4]):
                            raise ValueError(f"Invalid image format for object {obj_id}")

                        # Process image in memory
                        img_buffer = self._convert_cv_image_to_bytes(obj.crop)

                        # Create image with caption
                        img = ReportLabImage(img_buffer, width=2.5 * inch, height=2 * inch)
                        caption = f"ID: {obj_id} - {obj.class_name} (Conf: {obj.confidence:.2f})"

                        # Add to row data
                        row_data.append([img, Paragraph(caption, styles["Normal"])])
                    else:
                        # No valid image available
                        placeholder_img = ReportLabImage(placeholder_buffer, width=2 * inch, height=1.5 * inch)
                        row_data.append([
                            placeholder_img,
                            Paragraph(f"ID: {obj_id} - {obj.class_name} (No image)", styles["Normal"])
                        ])
                except Exception as e:
                    # Handle errors for individual images without failing the whole report
                    logger.error(f"Error processing image for object {obj_id}: {e}", exc_info=True)
                    placeholder_img = ReportLabImage(placeholder_buffer, width=2 * inch, height=1.5 * inch)
                    row_data.append([
                        placeholder_img,
                        Paragraph(f"ID: {obj_id} - {obj.class_name} (Image error)", styles["Normal"])
                    ])

            # Add empty cells if needed to complete the row
            while len(row_data) < 2:
                row_data.append(["", ""])

            # Create table for this row
            img_table = Table(row_data)
            img_table.setStyle(TableStyle([
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('LEFTPADDING', (0, 0), (-1, -1), 10),
                ('RIGHTPADDING', (0, 0), (-1, -1), 10),
            ]))

            elements.append(img_table)
            elements.append(Spacer(1, 0.2 * inch))

    def _create_placeholder_image(self):
        """Create a placeholder image for missing or error images"""
        # Create a simple placeholder
        width, height = 200, 150
        placeholder = np.ones((height, width, 3), dtype=np.uint8) * 200  # Light gray

        # Add text
        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(placeholder, "No Image", (30, 75), font, 1, (100, 100, 100), 2)

        # Convert to bytes
        return self._convert_cv_image_to_bytes(placeholder)

    def _convert_cv_image_to_bytes(self, cv_img):
        """Convert OpenCV image to bytes for ReportLab"""
        try:
            # Convert BGR to RGB
            if len(cv_img.shape) == 3 and cv_img.shape[2] == 3:
                rgb_img = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)
            else:
                rgb_img = cv_img  # Use as is for grayscale or other formats

            # Convert to PIL Image
            pil_img = PILImage.fromarray(rgb_img)

            # Save to memory buffer
            buffer = BytesIO()
            pil_img.save(buffer, format="JPEG", quality=85)
            buffer.seek(0)

            return buffer
        except Exception as e:
            logger.error(f"Error converting image to bytes: {e}", exc_info=True)
            # Return a minimal valid image
            minimal_buffer = BytesIO()
            PILImage.new('RGB', (10, 10), color=(200, 200, 200)).save(minimal_buffer, format="JPEG")
            minimal_buffer.seek(0)
            return minimal_buffer

    def send_report_via_telegram(self, report_path):
        """Send report via Telegram"""
        if not self.telegram_notifier:
            logger.warning("Telegram notifier not available")
            return False

        if not report_path or not os.path.exists(report_path):
            logger.error(f"Report file not found: {report_path}")
            return False

        try:
            # Format message
            message = (
                "📊 FOD Detection Report 📊\n\n"
                f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                "See attached PDF for details."
            )

            # Queue the report for sending
            self.telegram_notifier.message_queue.put({
                'timestamp': time.time(),
                'retry_count': 0,
                'document_path': str(report_path),
                'caption': message,
                'processed': False
            })

            logger.info(f"Report queued for sending via Telegram: {report_path}")
            return True

        except Exception as e:
            logger.error(f"Error sending report via Telegram: {e}", exc_info=True)
            return False
