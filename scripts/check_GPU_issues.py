import cv2
cap = cv2.VideoCapture('rtsp://admin:dcba123654@192.168.102.15:554/Stream/Channels/101')  # or your RTSP URL
while True:
    ret, frame = cap.read()
    if ret:
        cv2.imshow('Test', frame)
    if cv2.waitKey(1) == 27:  # ESC key
        break
cap.release()
cv2.destroyAllWindows()
