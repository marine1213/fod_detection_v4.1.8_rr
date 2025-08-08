# Save as test_frame_provider.py in your project directory
import sys
import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickImageProvider


class TestFrameProvider(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.Image)
        # Create a test pattern
        self.test_frame = self.create_test_pattern(640, 480)
        print("Test frame provider initialized")

    def create_test_pattern(self, width, height):
        # Create a color test pattern
        frame = np.zeros((height, width, 3), dtype=np.uint8)

        # Add color bars
        bar_width = width // 7
        colors = [
            (255, 0, 0),  # Red
            (0, 255, 0),  # Green
            (0, 0, 255),  # Blue
            (255, 255, 0),  # Yellow
            (0, 255, 255),  # Cyan
            (255, 0, 255),  # Magenta
            (255, 255, 255)  # White
        ]

        for i, color in enumerate(colors):
            x1 = i * bar_width
            x2 = (i + 1) * bar_width
            frame[:, x1:x2] = color

        # Add text
        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(frame, "TEST PATTERN", (width // 4, height // 2),
                    font, 1.5, (0, 0, 0), 2)

        # Convert BGR to RGB for Qt
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # Convert to QImage
        bytes_per_line = 3 * width
        image = QImage(frame_rgb.data.tobytes(), width, height,
                       bytes_per_line, QImage.Format_RGB888)

        return image

    def requestImage(self, id, size, requestedSize):
        print(f"Test image requested: {id}")
        return self.test_frame.copy()


def main():
    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()

    # Add the test frame provider
    provider = TestFrameProvider()
    engine.addImageProvider("testProvider", provider)

    # Create a minimal QML file
    qml_content = """
    import QtQuick 2.15
    import QtQuick.Controls 2.15
    import QtQuick.Window 2.15

    Window {
        visible: true
        width: 800
        height: 600
        title: "Frame Provider Test"
        color: "#1a1a1a"

        Rectangle {
            anchors.fill: parent
            color: "black"

            Image {
                id: testImage
                anchors.centerIn: parent
                width: 640
                height: 480
                cache: false
                source: "image://testProvider/test"

                Timer {
                    interval: 1000
                    running: true
                    repeat: true
                    onTriggered: {
                        parent.source = ""
                        parent.source = "image://testProvider/test?" + Date.now()
                    }
                }
            }

            Text {
                anchors.bottom: parent.bottom
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottomMargin: 20
                text: "If you see a color test pattern, the image provider is working correctly"
                color: "white"
                font.pixelSize: 16
            }
        }
    }
    """

    # Write the QML to a temporary file
    import tempfile
    temp_qml = tempfile.NamedTemporaryFile(delete=False, suffix=".qml")
    temp_qml.write(qml_content.encode())
    temp_qml.close()

    # Load the QML file
    engine.load(temp_qml.name)

    if not engine.rootObjects():
        print("Failed to load QML")
        return 1

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())