# ตั้งค่ากล้อง USB สำหรับ MINERAL SENSE AI

ระบบนี้แยกการส่งภาพออกจากการวิเคราะห์ pH/N/P/K เดิม ภาพจะถูกเก็บไว้เป็นเฟรมล่าสุดในหน่วยความจำของ Flask เท่านั้น ไม่บันทึกเป็นไฟล์วิดีโอ

## 1. ตั้งค่า Render

ใน Render Dashboard > Environment ตรวจสอบว่ามีตัวแปร `API_KEY` อยู่แล้ว (ตาม `render.yaml`) หากยังไม่มี ให้สร้างค่าแบบสุ่มที่ยาวและคาดเดายาก จากนั้นบันทึกค่าไว้เป็นความลับ

หลัง Deploy โค้ดสาขานี้แล้ว ให้ใช้ URL:
`https://mineral-sense-ai1.onrender.com`

## 2. ติดตั้งบนเครื่องที่ต่อกล้อง USB

ต้องติดตั้ง Python 3 และ OpenCV บนเครื่องกล้อง:

```bash
python -m pip install opencv-python
```

Windows PowerShell:
```powershell
$env:CAMERA_BACKEND_URL="https://mineral-sense-ai1.onrender.com"
$env:API_KEY="ใส่ค่า API_KEY เดียวกับใน Render"
$env:CAMERA_INDEX="0"
$env:CAMERA_FPS="8"
python camera_stream_sender.py
```

Linux/macOS:
```bash
export CAMERA_BACKEND_URL="https://mineral-sense-ai1.onrender.com"
export API_KEY="ใส่ค่า API_KEY เดียวกับใน Render"
export CAMERA_INDEX="0"
export CAMERA_FPS="8"
python camera_stream_sender.py
```

อย่าใส่ API Key ลงในซอร์สโค้ดหรือส่งให้ผู้อื่น หากมีหลายกล้องให้ลองเปลี่ยน `CAMERA_INDEX` เป็น 1 หรือ 2

## 3. ดูภาพสด

เข้าสู่ระบบ Dashboard ตามปกติ ภาพสดจะปรากฏในส่วน “ภาพสดจากกล้อง USB” สถานะจะตรวจทุก 3 วินาที หากไม่มีเฟรมใหม่เกิน 8 วินาทีจะแสดงว่าออฟไลน์

## หมายเหตุ

- ส่งภาพ JPEG สูงสุด 15 FPS (ค่าเริ่มต้น 8 FPS) และขนาดไม่เกิน 2 MB ต่อเฟรม
- Endpoint รับภาพใช้ `X-API-Key`; การดูสถานะและสตรีมต้องล็อกอิน Dashboard
- เฟรมล่าสุดอยู่ในหน่วยความจำของ process เท่านั้น เมื่อ Render restart จะต้องรอให้โปรแกรมกล้องส่งเฟรมใหม่
- Render ต้องทำงานเป็น worker เดียวตามการตั้งค่าปัจจุบัน เพราะเฟรมไม่ได้แชร์ข้าม worker
