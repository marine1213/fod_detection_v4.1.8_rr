// Layered UI Architecture QML with camera view
import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Window 2.15
import QtQuick.Layouts 1.15

Window {
    id: mainWindow
    visible: true
    width: 1280
    height: 800
    title: "FOD Detection System"
    color: "#1e1e1e"

    // Static Layer - These elements don't change frequently
    Rectangle {
        id: staticLayer
        anchors.fill: parent
        color: "transparent"

        // App header with logo
        Rectangle {
            id: headerBar
            width: parent.width
            height: 60
            color: "#2a2a2a"

            RowLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 10

                // Logo placeholder
                Rectangle {
                    width: 40
                    height: 40
                    color: "#3a3a3a"
                    radius: 5

                    Text {
                        anchors.centerIn: parent
                        text: "FOD"
                        color: "#00ff00"
                        font.bold: true
                    }
                }

                Text {
                    text: "Foreign Object Debris Detection System"
                    color: "white"
                    font.pixelSize: 20
                    font.bold: true
                    Layout.fillWidth: true
                }

                // FPS counter
                Text {
                    text: "FPS: " + uiManager.fps.toFixed(1)
                    color: "#00ff00"
                    font.pixelSize: 16
                }
            }
        }

        // Alert panel
        Rectangle {
            id: alertPanel
            width: parent.width
            height: 50
            anchors.top: headerBar.bottom
            color: "#aa3a3a3a"
            visible: false

            RowLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 10

                Image {
                    Layout.preferredWidth: 24
                    Layout.preferredHeight: 24
                    source: "qrc:/ui/assets/alert_icon.png"
                    fillMode: Image.PreserveAspectFit
                    sourceSize.width: 24
                    sourceSize.height: 24
                }

                Text {
                    id: alertText
                    text: "Alert: Object detected"
                    color: "#ff5555"
                    font.pixelSize: 16
                    font.bold: true
                    Layout.fillWidth: true
                }

                Button {
                    text: "Dismiss"
                    onClicked: alertPanel.visible = false
                }
            }
        }

        // Quick action bar
        Rectangle {
            id: quickActionBar
            width: parent.width
            height: 80
            anchors.bottom: parent.bottom
            color: "#2a2a2a"

            RowLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 20
                anchors.horizontalCenter: parent.horizontalCenter

                Button {
                    text: "Define ROI"
                    Layout.preferredWidth: 150
                    Layout.preferredHeight: 60
                    onClicked: uiManager.resetROI()
                }

                Button {
                    text: "Toggle ROI"
                    Layout.preferredWidth: 150
                    Layout.preferredHeight: 60
                    onClicked: uiManager.toggleROI()
                }

                Button {
                    text: "Switch ROI Type"
                    Layout.preferredWidth: 180
                    Layout.preferredHeight: 60
                    onClicked: uiManager.switchROIType()
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 60
                    color: "#3a3a3a"
                    radius: 5

                    Text {
                        anchors.centerIn: parent
                        width: parent.width - 20
                        text: uiManager.detectionText
                        color: "white"
                        font.pixelSize: 14
                        wrapMode: Text.WordWrap
                        horizontalAlignment: Text.AlignHCenter
                    }
                }
            }
        }
    }

    // Dynamic Layer - Camera view with detections
    Item {
        id: dynamicLayer
        anchors.top: staticLayer.top
        anchors.topMargin: 60 + (alertPanel.visible ? alertPanel.height : 0)
        anchors.bottom: quickActionBar.top
        width: parent.width

        // Main camera view
        Rectangle {
            id: cameraViewContainer
            anchors.fill: parent
            color: "#000000"

            Image {
                id: cameraFrame
                anchors.centerIn: parent
                width: Math.min(parent.width, parent.height * (16/9))
                height: Math.min(parent.height, parent.width * (9/16))
                cache: false
                source: "image://frameProvider/frame"
                fillMode: Image.PreserveAspectFit
            }

            // Mouse area for ROI definition
            MouseArea {
                anchors.fill: cameraFrame
                onClicked: {
                    // Convert click coordinates to frame coordinates
                    var frameX = Math.round((mouseX / cameraFrame.width) * 1280);
                    var frameY = Math.round((mouseY / cameraFrame.height) * 720);
                    uiManager.addROIPoint(frameX, frameY);
                }
            }
        }

        // Refresh button to force frame update
        Button {
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 10
            text: "Refresh"
            onClicked: {
                cameraFrame.source = "";
                cameraFrame.source = "image://frameProvider/frame?" + new Date().getTime();
            }
        }
    }

    // Connections for signals
    Connections {
        target: uiManager

        function onFrameUpdated() {
            // Update image when frame changes
            cameraFrame.source = "";
            cameraFrame.source = "image://frameProvider/frame?" + new Date().getTime();
        }

        function onAlertReceived(alertMsg, detectionInfo) {
            alertText.text = alertMsg + ": " + detectionInfo;
            alertPanel.visible = true;
        }
    }
}
