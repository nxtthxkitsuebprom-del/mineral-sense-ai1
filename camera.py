"""V2-style local camera worker; V1 ArduinoBridge remains the sole serial owner."""
import os, threading, time
import cv2
import numpy as np

KINDS=("pH","N","P","K")
INDEX_TO_KIND=dict(enumerate(KINDS))
STABLE_SECONDS=float(os.getenv("STABLE_SECONDS","3.0"))
ROI_SIZE=max(20,int(os.getenv("ROI_SIZE","150")))
CAMERA_ID=os.getenv("CAMERA_ID","auto").strip().lower()
REFS={
"pH":[(1,(221,23,20)),(2,(235,78,27)),(3,(249,178,52)),(4,(254,237,1)),(5,(149,193,34)),(6,(60,171,53)),(7,(80,181,123)),(8,(23,178,162)),(9,(79,189,204)),(10,(45,170,228)),(11,(27,99,175)),(12,(101,70,150)),(13,(105,45,135)),(14,(89,38,113))],
"P":[(4,(36,74,140)),(3,(19,117,178)),(2,(73,159,174)),(1,(177,222,211)),(0,(250,250,250))],
"K":[(4,(194,194,194)),(3,(207,207,207)),(2,(220,220,220)),(1,(232,232,232)),(0,(246,246,246))]}
status={"available":False,"detecting":False,"label":"กำลังรอกล้อง","scan_active":False,"position":None,"tube":None,"stable_seconds":STABLE_SECONDS,"elapsed":0.0,"last_result":None,"rgb":None,"error":None}
camera=None; latest=None
frame_lock=threading.Lock(); control_lock=threading.Lock(); worker_guard=threading.Lock()
active_position=None; scan_enabled=False; scan_cycle=0; ack_sender=None; result_callback=None; worker_started=False; saved_positions=set()

def configure_serial(send_line, update_callback):
    global ack_sender,result_callback
    with control_lock: ack_sender,result_callback=send_line,update_callback

def handle_camera_start():
    global scan_enabled,active_position,scan_cycle,saved_positions
    with control_lock:
        scan_enabled=True; active_position=None; scan_cycle+=1; saved_positions=set()
    status.update(scan_active=True,position=None,tube=None,elapsed=0.0,detecting=False,label="รอ Arduino แจ้งตำแหน่งหลอด",error=None)

def handle_camera_position(index):
    global active_position
    index=int(index)
    if index not in INDEX_TO_KIND: status.update(error=f"CAMERA_POS index ไม่ถูกต้อง: {index}"); return
    with control_lock:
        if not scan_enabled: status.update(error="ได้รับ CAMERA_POS ก่อน CAMERA_START"); return
        active_position=index
    status.update(position=index,tube=INDEX_TO_KIND[index],elapsed=0.0,detecting=False,label=f"กำลังเตรียมตรวจ {INDEX_TO_KIND[index]}",rgb=None,error=None)

def handle_camera_finished():
    global scan_enabled,active_position
    with control_lock: scan_enabled=False; active_position=None
    status.update(scan_active=False,detecting=False,label="ตรวจครบ pH / N / P / K",position=None,tube=None,elapsed=0.0)

def _open_camera():
    ids=range(5) if CAMERA_ID=="auto" else [int(CAMERA_ID)]
    for idx in ids:
        cap=cv2.VideoCapture(idx,cv2.CAP_DSHOW) if os.name=="nt" else cv2.VideoCapture(idx)
        if cap is not None and cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH,640); cap.set(cv2.CAP_PROP_FRAME_HEIGHT,480); cap.set(cv2.CAP_PROP_BUFFERSIZE,1); return cap
        if cap is not None: cap.release()
    return None

def _lab(rgb): return cv2.cvtColor(np.uint8([[list(rgb)]]),cv2.COLOR_RGB2LAB)[0,0].astype(float)
def _classify(kind,rgb):
    if kind=="N":
        sat=float(cv2.cvtColor(np.uint8([[list(rgb)]]),cv2.COLOR_RGB2HSV)[0,0][1])
        v=0 if sat<=55 else 1 if sat<=90 else 2 if sat<=145 else 3 if sat<=190 else 4
        return float(v),f"N{v} · "+["ขาดแคลนวิกฤต","ขาดแคลน","พอใช้","เพียงพอ","มากเกินไป"][v]
    refs=REFS[kind]; v,_=min(refs,key=lambda it:float(np.linalg.norm(_lab(rgb)-_lab(it[1]))))
    if kind=="pH": return float(v),f"pH {v}"
    return float(v),f"{kind}{v} · "+["ขาดแคลนวิกฤต","ขาดแคลน","พอใช้","เพียงพอ","มากเกินไป"][int(v)]

def _camera_worker():
    global camera,latest
    samples=[]; stable_since=None; last_cycle=-1
    while True:
        try:
            if camera is None or not camera.isOpened():
                if camera is not None: camera.release()
                camera=_open_camera()
                if camera is None:
                    status.update(available=False,detecting=False,label="ไม่พบกล้อง",error="ตรวจสอบ CAMERA_ID / USB")
                    time.sleep(1); continue
            ok,frame=camera.read()
            if not ok or frame is None: status.update(available=False,error="อ่านภาพจากกล้องไม่สำเร็จ"); time.sleep(.1); continue
            h,w=frame.shape[:2]; cx=int(os.getenv("ROI_X",str(w//2))); cy=int(os.getenv("ROI_Y",str(h//2))); half=ROI_SIZE//2
            x1,y1=max(0,cx-half),max(0,cy-half); x2,y2=min(w,cx+half),min(h,cy+half)
            roi=frame[y1:y2,x1:x2]; rgb=tuple(int(v) for v in np.median(cv2.cvtColor(roi,cv2.COLOR_BGR2RGB).reshape(-1,3),axis=0))
            display=frame.copy(); cv2.rectangle(display,(x1,y1),(x2,y2),(40,220,130),2); cv2.putText(display,"ROI",(x1,max(20,y1-8)),cv2.FONT_HERSHEY_SIMPLEX,.6,(40,220,130),2)
            with control_lock: enabled,pos,cycle=scan_enabled,active_position,scan_cycle; sender,callback=ack_sender,result_callback
            if cycle!=last_cycle: samples=[]; stable_since=None; last_cycle=cycle
            if enabled and pos is not None and pos not in saved_positions:
                kind=INDEX_TO_KIND[pos]; value,label=_classify(kind,rgb); now=time.monotonic()
                if stable_since is None: stable_since=now
                samples=(samples+[value])[-30:]; elapsed=now-stable_since
                status.update(detecting=True,available=True,position=pos,tube=kind,elapsed=round(min(elapsed,STABLE_SECONDS),1),rgb=list(rgb),label=f"กำลังตรวจ {kind}: {label}")
                cv2.putText(display,f"{kind}: {value:g}",(x1,min(h-10,y2+28)),cv2.FONT_HERSHEY_SIMPLEX,.7,(40,220,130),2)
                if elapsed>=STABLE_SECONDS and len(samples)>=5:
                    final=round(float(np.median(samples)),2); key={"pH":"ph","N":"n","P":"p","K":"k"}[kind]
                    try:
                        if callback is None or callback({key:final},source="camera") is not True: raise RuntimeError("V1 ไม่ยืนยันการบันทึกผล")
                        saved_positions.add(pos); status.update(detecting=False,elapsed=STABLE_SECONDS,last_result={"type":kind,"value":final,"level":label},label=f"ตรวจ {kind} สำเร็จ: {final:.2f}",error=None)
                        if sender is None: raise RuntimeError("ยังไม่มี Serial ACK sender")
                        sender(pos)
                    except Exception as exc: status.update(detecting=False,label=f"บันทึกผล {kind} ไม่สำเร็จ",error=str(exc))
                    samples=[]; stable_since=None
            else:
                if not enabled or pos is None: samples=[]; stable_since=None
                status.update(available=True,detecting=False)
            with frame_lock: latest=display
            time.sleep(.025)
        except Exception as exc: status.update(available=False,detecting=False,error=f"Camera worker: {exc}"); time.sleep(.25)

def start_camera():
    global worker_started
    with worker_guard:
        if worker_started: return
        worker_started=True
    threading.Thread(target=_camera_worker,daemon=True,name="mineral-camera").start()

def camera_stream():
    while True:
        with frame_lock: frame=None if latest is None else latest.copy()
        if frame is None: time.sleep(.1); continue
        ok,encoded=cv2.imencode(".jpg",frame)
        if ok: yield b"--frame\\r\\nContent-Type: image/jpeg\\r\\n\\r\\n"+encoded.tobytes()+b"\\r\\n"
        time.sleep(.05)
