"""Low-latency USB camera sender for MINERAL SENSE AI."""
import os
import time
import threading
import urllib.error
import urllib.request
import cv2

BACKEND = os.getenv("CAMERA_BACKEND_URL", "https://mineral-sense-ai1.onrender.com").rstrip("/")
API_KEY = os.getenv("API_KEY", "").strip()
CAMERA_INDEX = int(os.getenv("CAMERA_INDEX", "0"))
WIDTH = int(os.getenv("CAMERA_WIDTH", "640"))
HEIGHT = int(os.getenv("CAMERA_HEIGHT", "480"))
SEND_FPS = max(1, min(15, int(os.getenv("CAMERA_FPS", "10"))))
JPEG_QUALITY = max(40, min(90, int(os.getenv("CAMERA_JPEG_QUALITY", "65"))))
UPLOAD_URL = BACKEND + "/api/camera/frame"
_latest_jpeg = None
_frame_lock = threading.Lock()
_running = True


def camera_reader():
    global _latest_jpeg, _running
    camera = None
    while _running:
        if camera is None or not camera.isOpened():
            if camera is not None:
                camera.release()
            camera = cv2.VideoCapture(CAMERA_INDEX)
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
            camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            if not camera.isOpened():
                print("ไม่พบกล้อง USB กำลังลองใหม่ใน 2 วินาที")
                camera.release()
                camera = None
                time.sleep(2)
                continue
            print(f"เชื่อมต่อกล้องแล้ว ({WIDTH}x{HEIGHT})")
        ok, frame = camera.read()
        if not ok:
            print("อ่านภาพไม่ได้ กำลังเชื่อมต่อกล้องใหม่")
            camera.release()
            camera = None
            time.sleep(1)
            continue
        frame = cv2.resize(frame, (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA)
        encoded, buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY])
        if encoded:
            with _frame_lock:
                _latest_jpeg = buffer.tobytes()
    if camera is not None:
        camera.release()


def send_frame(jpeg, opener):
    req = urllib.request.Request(UPLOAD_URL, data=jpeg, headers={
        "Content-Type": "image/jpeg", "X-API-Key": API_KEY,
        "User-Agent": "MINERAL-SENSE-AI-Camera/2.0",
    }, method="POST")
    with opener.open(req, timeout=3) as response:
        return response.status


def main():
    global _running
    if not API_KEY:
        raise SystemExit("กรุณาตั้งค่า API_KEY จาก Environment Variables ก่อนเริ่มโปรแกรม")
    print("MINERAL SENSE AI · Low Latency USB Camera")
    print("ปลายทาง:", UPLOAD_URL)
    print(f"เป้าหมาย {SEND_FPS} FPS · {WIDTH}x{HEIGHT} · JPEG {JPEG_QUALITY}")
    print("กด Ctrl+C เพื่อหยุดส่งภาพ")
    reader = threading.Thread(target=camera_reader, daemon=True)
    reader.start()
    opener = urllib.request.build_opener()
    interval = 1.0 / SEND_FPS
    errors = 0
    try:
        while True:
            started = time.monotonic()
            with _frame_lock:
                jpeg = _latest_jpeg
            if jpeg is None:
                time.sleep(0.02)
                continue
            try:
                send_frame(jpeg, opener)
                if errors:
                    print("เชื่อมต่อกลับมาแล้ว ส่งภาพต่อได้")
                errors = 0
            except urllib.error.HTTPError as exc:
                errors += 1
                print("เซิร์ฟเวอร์ตอบกลับ HTTP:", exc.code)
                if exc.code in (401, 403):
                    print("ตรวจสอบ API_KEY ใน Render และหน้าต่าง CMD")
                    time.sleep(3)
                else:
                    time.sleep(0.15)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                errors += 1
                if errors == 1 or errors % 5 == 0:
                    print("ส่งภาพไม่สำเร็จ:", str(exc))
                time.sleep(0.1)
            time.sleep(max(0, interval - (time.monotonic() - started)))
    except KeyboardInterrupt:
        print("\nกำลังหยุดส่งภาพ...")
    finally:
        _running = False
        reader.join(timeout=3)
        print("หยุดส่งภาพแล้ว")


if __name__ == "__main__":
    main()
