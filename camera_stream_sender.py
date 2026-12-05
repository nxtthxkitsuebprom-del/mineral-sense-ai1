"""Send a local USB camera preview to the MINERAL SENSE AI Render dashboard.

Run on the computer physically connected to the USB camera. The API key is read
from the environment and is never printed or written to disk.
"""
import os
import time
import urllib.error
import urllib.request

import cv2


BACKEND = os.getenv("CAMERA_BACKEND_URL", "https://mineral-sense-ai1.onrender.com").rstrip("/")
API_KEY = os.getenv("API_KEY", "").strip()
CAMERA_INDEX = int(os.getenv("CAMERA_INDEX", "0"))
FPS = max(1, min(15, int(os.getenv("CAMERA_FPS", "8"))))
JPEG_QUALITY = max(40, min(95, int(os.getenv("CAMERA_JPEG_QUALITY", "75"))))
UPLOAD_URL = BACKEND + "/api/camera/frame"


def open_camera():
    camera = cv2.VideoCapture(CAMERA_INDEX)
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    camera.set(cv2.CAP_PROP_FPS, FPS)
    if not camera.isOpened():
        camera.release()
        return None
    return camera


def send_frame(jpeg):
    request = urllib.request.Request(
        UPLOAD_URL,
        data=jpeg,
        headers={
            "Content-Type": "image/jpeg",
            "X-API-Key": API_KEY,
            "User-Agent": "MINERAL-SENSE-AI-Camera/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        return response.status


def main():
    if not API_KEY:
        raise SystemExit("กรุณาตั้งค่า API_KEY จาก Environment Variables ก่อนเริ่มโปรแกรม")
    print("MINERAL SENSE AI USB camera sender")
    print("ปลายทาง:", UPLOAD_URL)
    print("กด Ctrl+C เพื่อหยุดส่งภาพ")

    camera = None
    frame_interval = 1.0 / FPS
    try:
        while True:
            if camera is None or not camera.isOpened():
                if camera is not None:
                    camera.release()
                camera = open_camera()
                if camera is None:
                    print("ไม่พบกล้อง USB; ลองเชื่อมต่อใหม่ใน 3 วินาที")
                    time.sleep(3)
                    continue

            started = time.monotonic()
            ok, frame = camera.read()
            if not ok:
                print("อ่านภาพจากกล้องไม่สำเร็จ; กำลังเชื่อมต่อใหม่")
                camera.release()
                camera = None
                time.sleep(1)
                continue

            encoded, buffer = cv2.imencode(
                ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY]
            )
            if encoded:
                try:
                    send_frame(buffer.tobytes())
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    print("ส่งภาพไม่สำเร็จ:", str(exc))
                    time.sleep(2)

            elapsed = time.monotonic() - started
            time.sleep(max(0, frame_interval - elapsed))
    except KeyboardInterrupt:
        print("\nหยุดส่งภาพแล้ว")
    finally:
        if camera is not None:
            camera.release()


if __name__ == "__main__":
    main()
