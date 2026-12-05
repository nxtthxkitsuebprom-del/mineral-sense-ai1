# เปิดใช้กล้องและ Arduino บนเครื่อง MINERAL SENSE AI

ระบบกล้องถูกรวมไว้ในหน้า Dashboard ของ V1 แล้ว โดยใช้กล้อง/ROI worker และลำดับตรวจแบบ V2 แต่ให้ `arduino_serial_bridge.py` ของ V1 เป็นเจ้าของพอร์ต Serial เพียงตัวเดียว และบันทึกผลผ่าน API/ฐานข้อมูล V1 เดิม

## 1) ติดตั้งบน Notebook Windows 11

เปิด PowerShell ในโฟลเดอร์โปรเจกต์ แล้วรัน:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r requirements-hardware.txt
```

สร้างไฟล์ `.env` ในโฟลเดอร์เดียวกับ `app.py` และกำหนดค่า (แทนค่าตัวอย่างด้วยค่าจริง):

```dotenv
ENABLE_LOCAL_HARDWARE=1
ARDUINO_PORT=COM5
ARDUINO_BAUD=115200
CAMERA_ID=0
API_KEY=ใส่คีย์สุ่มที่ยาวและเป็นความลับ
FLASK_SECRET_KEY=ใส่คีย์สุ่มอีกชุดหนึ่ง
COOKIE_SECURE=false
STABLE_SECONDS=3.0
ROI_SIZE=150
```

- เปลี่ยน `COM5` ให้ตรงกับพอร์ต Arduino ที่เห็นใน Windows Device Manager
- เปลี่ยน `CAMERA_ID=0` เป็น 1 หรือ 2 หากกล้อง USB ใช้หมายเลขอื่น
- `ROI_X` และ `ROI_Y` เป็นพิกัดจุดกึ่งกลาง ROI หน่วยพิกเซล หากไม่กำหนด ระบบใช้กึ่งกลางภาพ
- อย่าเผยแพร่ไฟล์ `.env` หรือค่า `API_KEY`

เริ่มระบบ:

```powershell
python app.py
```

เปิด `http://127.0.0.1:4000` แล้วเข้าสู่ระบบ หน้า Dashboard จะแสดงภาพสดพร้อมสถานะตรวจจับและผล pH/N/P/K ในหน้าเดียวกัน

## 2) ย้ายไปรันบน Raspberry Pi 5

ติดตั้ง dependencies จาก `requirements.txt` และ `requirements-hardware.txt` แล้วกำหนด `.env` เช่น:

```dotenv
ENABLE_LOCAL_HARDWARE=1
ARDUINO_PORT=/dev/ttyACM0
ARDUINO_BAUD=115200
CAMERA_ID=0
API_KEY=คีย์เดียวกับที่ตั้งในระบบนี้
FLASK_SECRET_KEY=คีย์สุ่มที่เป็นความลับ
COOKIE_SECURE=false
```

หาก Arduino ปรากฏเป็น `/dev/ttyUSB0` ให้แก้ `ARDUINO_PORT` ให้ตรงกับเครื่องจริง ควรรัน Gunicorn เพียง 1 worker เพราะระบบกล้องและสถานะ login ใช้หน่วยความจำร่วมกัน:

```bash
gunicorn app:app --workers 1 --threads 8 --timeout 120
```

## 3) ข้อควรทราบ

- ค่า `ENABLE_LOCAL_HARDWARE` ต้องเป็น 1 เฉพาะเครื่องที่ต่อกล้องและ Arduino จริงเท่านั้น; บน Render/cloud ให้ปิดไว้
- ปิดโปรแกรมอื่นที่กำลังเปิดกล้องหรือ COM port เดียวกันก่อนเริ่มระบบ
- ค่า N/P/K จากสีเป็นระดับ 0–4 และค่า pH เป็นการประมาณจากสีอ้างอิง ต้องสอบเทียบกับน้ำยาจริง แสง และกล้องของเครื่องก่อนใช้ตัดสินใจด้านการเกษตร
- เมื่อเปิดใช้งานกล้องแต่ไม่พบภาพ ให้ตรวจ `CAMERA_ID`; หาก Serial ไม่เชื่อมต่อ ให้ตรวจ `ARDUINO_PORT`, baud rate และสาย USB
