"""AI color training for fixed-light soil reagent samples."""
from __future__ import annotations
import json, os, uuid
from pathlib import Path
import cv2
import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

ANALYTES=("pH","N","P","K")
LEVELS_BY_ANALYTE={"pH":tuple(range(1,15)),"N":(0,1,2,3,4),"P":(0,1,2,3,4),"K":(0,1,2,3,4)}
IMAGE_SIZE=96
MIN_PER_CLASS=5
ROOT=Path(os.getenv("AI_COLOR_DATA_DIR") or (Path(os.getenv("DB_PATH","users.sqlite3")).resolve().parent/"ai_color_training"))
DATASET=ROOT/"dataset"
MODELS=ROOT/"models"
REPORT=ROOT/"training_report.json"

def _decode(raw):
    if not raw or len(raw)>8*1024*1024: raise ValueError("ไฟล์ภาพว่างหรือมีขนาดเกิน 8 MB")
    image=cv2.imdecode(np.frombuffer(raw,dtype=np.uint8),cv2.IMREAD_COLOR)
    if image is None or min(image.shape[:2])<80: raise ValueError("ภาพไม่ถูกต้องหรือเล็กกว่า 80 x 80 พิกเซล")
    return image

def _roi(image):
    h,w=image.shape[:2]
    crop=image[int(h*.18):int(h*.82),int(w*.22):int(w*.78)]
    if crop.size==0: raise ValueError("แยกบริเวณตัวอย่างจากภาพไม่ได้")
    return crop

def _features(image):
    crop=_roi(image)
    spaces=(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB),cv2.cvtColor(crop,cv2.COLOR_BGR2HSV),cv2.cvtColor(crop,cv2.COLOR_BGR2LAB))
    result=[]
    for space in spaces:
        for channel in cv2.split(space):
            hist=cv2.calcHist([channel],[0],None,[16],[0,256]).flatten()
            hist=hist/max(float(hist.sum()),1.0)
            result.extend(hist.tolist())
            result.extend([float(np.mean(channel)),float(np.std(channel))])
    return np.asarray(result,dtype=np.float32)

def _cnn_input(image):
    crop=cv2.cvtColor(_roi(image),cv2.COLOR_BGR2RGB)
    return cv2.resize(crop,(IMAGE_SIZE,IMAGE_SIZE),interpolation=cv2.INTER_AREA).astype(np.float32)/255.0

def save_sample(analyte,level,raw):
    if analyte not in ANALYTES or level not in LEVELS_BY_ANALYTE[analyte]: raise ValueError("ชนิดสารหรือระดับสีไม่ถูกต้อง")
    image=_decode(raw)
    folder=DATASET/analyte/str(level); folder.mkdir(parents=True,exist_ok=True)
    path=folder/(uuid.uuid4().hex+".jpg")
    ok,buf=cv2.imencode(".jpg",image,[cv2.IMWRITE_JPEG_QUALITY,94])
    if not ok: raise ValueError("บันทึกภาพไม่สำเร็จ")
    path.write_bytes(buf.tobytes())
    return {"analyte":analyte,"level":level,"count":len(list(folder.glob("*.jpg")))}

def dataset_summary():
    samples={}
    for a in ANALYTES:
        samples[a]={str(k):len(list((DATASET/a/str(k)).glob("*.jpg"))) if (DATASET/a/str(k)).exists() else 0 for k in LEVELS_BY_ANALYTE[a]}
    report=json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.exists() else None
    return {"samples":samples,"minimum_per_level":MIN_PER_CLASS,"report":report}

def _load(a):
    feats,imgs,labels=[],[],[]
    for level in LEVELS_BY_ANALYTE[a]:
        folder=DATASET/a/str(level); files=sorted(folder.glob("*.jpg")) if folder.exists() else []
        if len(files)<MIN_PER_CLASS: raise ValueError(f"{a} ระดับ {level} มี {len(files)} ภาพ ต้องมีอย่างน้อย {MIN_PER_CLASS} ภาพ")
        for f in files:
            im=_decode(f.read_bytes()); feats.append(_features(im)); imgs.append(_cnn_input(im)); labels.append(level)
    return np.asarray(feats),np.asarray(imgs),np.asarray(labels,dtype=np.int64)

def _cnn(class_count):
    import tensorflow as tf
    model=tf.keras.Sequential([
      tf.keras.layers.Input(shape=(IMAGE_SIZE,IMAGE_SIZE,3)),
      tf.keras.layers.Conv2D(16,3,padding="same",activation="relu"),tf.keras.layers.MaxPooling2D(),
      tf.keras.layers.Conv2D(32,3,padding="same",activation="relu"),tf.keras.layers.MaxPooling2D(),
      tf.keras.layers.Conv2D(64,3,padding="same",activation="relu"),tf.keras.layers.GlobalAveragePooling2D(),
      tf.keras.layers.Dropout(.25),tf.keras.layers.Dense(32,activation="relu"),tf.keras.layers.Dense(class_count,activation="softmax")])
    model.compile(optimizer="adam",loss="sparse_categorical_crossentropy",metrics=["accuracy"])
    return model

def train_compare(analytes=None):
    import tensorflow as tf
    tf.get_logger().setLevel("ERROR")
    MODELS.mkdir(parents=True,exist_ok=True)
    report={"models":{},"minimum_per_level":MIN_PER_CLASS}
    for a in (analytes or ANALYTES):
        if a not in ANALYTES: raise ValueError("ชนิดสารไม่ถูกต้อง")
        try:
            x,xi,y=_load(a)
        except ValueError as exc:
            report.setdefault("skipped",{})[a]=str(exc)
            continue
        xt,xv,yt,yv,it,iv=train_test_split(x,y,xi,test_size=.2,random_state=42,stratify=y)
        candidates={}
        estimators={
          "random_forest":RandomForestClassifier(n_estimators=250,class_weight="balanced",random_state=42),
          "svm":make_pipeline(StandardScaler(),SVC(C=3,kernel="rbf",probability=True,class_weight="balanced",random_state=42))}
        for name,model in estimators.items():
            model.fit(xt,yt); pred=model.predict(xv)
            candidates[name]={"model":model,"accuracy":float(accuracy_score(yv,pred)),"f1":float(f1_score(yv,pred,average="macro",zero_division=0))}
        levels=LEVELS_BY_ANALYTE[a]
        label_to_index={label:i for i,label in enumerate(levels)}
        yt_index=np.asarray([label_to_index[int(v)] for v in yt],dtype=np.int64)
        yv_index=np.asarray([label_to_index[int(v)] for v in yv],dtype=np.int64)
        cnn=_cnn(len(levels))
        cnn.fit(it,yt_index,validation_split=.15,epochs=25,batch_size=16,verbose=0,
          callbacks=[tf.keras.callbacks.EarlyStopping(monitor="val_loss",patience=4,restore_best_weights=True)])
        cp_index=np.argmax(cnn.predict(iv,verbose=0),axis=1)
        cp=np.asarray([levels[int(i)] for i in cp_index])
        candidates["cnn"]={"model":cnn,"accuracy":float(accuracy_score(yv,cp)),"f1":float(f1_score(yv,cp,average="macro",zero_division=0))}
        winner=max(candidates,key=lambda n:(candidates[n]["f1"],candidates[n]["accuracy"]))
        metrics={}
        for name,c in candidates.items():
            metrics[name]={"accuracy":round(c["accuracy"],4),"macro_f1":round(c["f1"],4)}
            if name=="cnn": c["model"].save(MODELS/f"{a}_cnn.keras")
            else: joblib.dump(c["model"],MODELS/f"{a}_{name}.joblib")
        report["models"][a]={"winner":winner,"metrics":metrics,"samples":int(len(y)),"levels":list(levels)}
    if not report["models"]:
        details="; ".join(report.get("skipped",{}).values()) or "ยังไม่มีข้อมูลครบ"
        raise ValueError("ยังไม่มีชนิดสารใดมีภาพครบทุกระดับอ้างอิง: "+details)
    REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return report

def predict(analyte,raw):
    if analyte not in ANALYTES: raise ValueError("ชนิดสารไม่ถูกต้อง")
    if not REPORT.exists(): raise ValueError("ยังไม่มีโมเดลที่ฝึกแล้ว")
    meta=json.loads(REPORT.read_text(encoding="utf-8")).get("models",{}).get(analyte)
    if not meta: raise ValueError(f"ยังไม่มีโมเดลสำหรับ {analyte}")
    image=_decode(raw); winner=meta["winner"]
    if winner=="cnn":
        import tensorflow as tf
        probs=tf.keras.models.load_model(MODELS/f"{analyte}_cnn.keras").predict(np.expand_dims(_cnn_input(image),0),verbose=0)[0]
    else:
        probs=joblib.load(MODELS/f"{analyte}_{winner}.joblib").predict_proba(_features(image).reshape(1,-1))[0]
    class_index=int(np.argmax(probs)); value=int(meta["levels"][class_index]); conf=float(probs[class_index])
    return {"analyte":analyte,"value":value,"confidence":round(conf,4),"model":winner,"uncertain":conf<.70,"warning":"ความมั่นใจต่ำ ควรถ่ายซ้ำ" if conf<.70 else None}
