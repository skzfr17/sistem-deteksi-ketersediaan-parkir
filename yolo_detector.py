import cv2
import numpy as np
from ultralytics import YOLO
from collections import deque

# ==========================
# KONFIGURASI DASAR SISTEM
# ==========================

# Jenis kendaraan yang akan dideteksi oleh sistem
# Hanya mobil dan motor
VEHICLE_CLASSES = {"mobil", "motor"}

COLOR_CAR = (255, 165, 0)           # warna untuk mobil (biru)
COLOR_MOTORCYCLE = (255, 0, 255)    # warna untuk motor (ungu)
COLOR_EMPTY = (255, 255, 255)       # slot kosong (putih)
COLOR_OCCUPIED = (0, 255, 0)        # Slot terisi (hijau)
COLOR_ANOMALY = (0, 255, 255)       # kondisi anomaly (kuning)
COLOR_VIOLATION = (0, 0, 255)       # kondisi pelanggaran (motor dalam slot) (merah)

# ==========================
# FUNGSI UTILITAS
# ==========================

def bbox_centroid(bbox):
        """
        Menghitung titik tengah (centroid) dari bounding box kendaraan
        """
        x1, y1, x2, y2 = bbox
        return int((x1+x2)/2), int((y1+y2)/2)

def polygon_centroid(poly):
    """
    Menghitung titik tengah (centroid) slot parkir
    """
    x = poly[:, 0]
    y = poly[:, 1]
    return int(np.mean(x)), int(np.mean(y))


def polygon_bbox_iou(slot_poly, bbox, frame_shape):
        """
        Menghitung Intersection over Union (IoU) antara polygon slot parkir dan bounding box kendaraan
        """
        mask_slot = np.zeros(frame_shape[:2], dtype=np.uint8)
        mask_bbox = np.zeros(frame_shape[:2], dtype=np.uint8)

    # Buat mask polygon
        cv2.fillPoly(mask_slot, [slot_poly.astype(np.int32)], 255)

    # Buat mask bounding box
        x1, y1, x2, y2 = map(int, bbox)
        cv2.rectangle(mask_bbox, (x1, y1), (x2, y2), 255, -1)

    # Hitung intersection & union
        inter = cv2.bitwise_and(mask_slot, mask_bbox)
        union = cv2.bitwise_or(mask_slot, mask_bbox)

        inter_area = cv2.countNonZero(inter)
        union_area = cv2.countNonZero(union) + 1e-6

        return inter_area / union_area



# ==========================
# MAIN CLASS
# ==========================
class YoloParkingDetector:
    def __init__(self, model_path, slot_data, conf_threshold=0.6):

        """
        Inisialisasi sistem

        Parameter:
            model_path(str): path model YOLO
            slot_data(list): data koordinat slot parkir (poligon)
            conf_threhsold(float): batas minimum confidence deteksi
        """
        
        self.model = YOLO(model_path)
        self.conf_threshold = conf_threshold
        self.frame_shape = None

        #=================================
        # DATA SLOT PARKIR
        #=================================
        self.slots = []
        for slot in slot_data:
            poly = np.array(
                [[p["x"], p["y"]] for p in slot["points"]],
                dtype=np.float32
            )
            self.slots.append({
                "id": slot["label"],
                "polygon_orig": poly.copy(),
                "polygon": poly.copy()
            })

        self.scaled = False
        self.vehicle_buffer = deque(maxlen=3)
        self.slot_status = {}

    # ==========================
    # SCALE SLOT
    # ==========================
    def set_scale(self, video_w, video_h, json_w, json_h):
        if self.scaled:
            return

        sx, sy = video_w / json_w, video_h / json_h
        for s in self.slots:
            s["polygon"] = np.array(
                [[int(x * sx), int(y * sy)] for x, y in s["polygon_orig"]],
                dtype=np.int32
            )

        self.scaled = True

    # ==========================
    # DETEKSI OLEH YOLO
    # ==========================
    def detect(self, frame):
        results = self.model(frame, conf=self.conf_threshold, verbose=False)
        vehicles = []

        for r in results:
            if r.boxes is None:
                continue

            for b in r.boxes:
                cls = self.model.names[int(b.cls[0])]
                if cls not in VEHICLE_CLASSES:
                    continue

                conf = float(b.conf[0])
                if conf < self.conf_threshold:
                    continue

                x1, y1, x2, y2 = b.xyxy[0].cpu().numpy()
                vehicles.append({
                    "class": cls,
                    "coords": [x1, y1, x2, y2],
                    "conf": float(b.conf[0])
                })

        self.vehicle_buffer.append(vehicles)
        return self._smooth()
    

    #==================================
    # SMOOTHING DETEKSI
    #==================================
    def _smooth(self):
        all_v = [v for f in self.vehicle_buffer for v in f]
        merged = []

        for v in all_v:
            added = False
            for m in merged:
                if self._iou(v["coords"], m["coords"]) > 0.3:
                    m["coords"] = [(a + b) / 2 for a, b in zip(m["coords"], v["coords"])]
                    m["conf"] = max(m["conf"], v["conf"])
                    added = True
                    break
            if not added:
                merged.append(v.copy())

        return [m for m in merged if self.conf_threshold < m["conf"]]

    #================================
    # PERHITUNGAN IOU
    #================================
    # Menghitung tingkat overlap antar bounding box kendaraan

    def _iou(self, a, b):
        xA, yA = max(a[0], b[0]), max(a[1], b[1])
        xB, yB = min(a[2], b[2]), min(a[3], b[3])
        inter = max(0, xB - xA) * max(0, yB - yA)
        areaA = (a[2] - a[0]) * (a[3] - a[1])
        areaB = (b[2] - b[0]) * (b[3] - b[1])
        return inter / (areaA + areaB - inter + 1e-6)
    

    # ==========================
    # CHECK OCCUPANCY
    # ==========================
    def check_occupied(self, vehicles, frame, iou_threshold=0.2):
        """
        Menentukan status slot parkir (kosong/terisi) menggunakan 
        IoU antara polygon slot parkir dengan bounding box
        dengan IoU_threshold = 0.2
        """
        if self.frame_shape is None:
            self.frame_shape = frame.shape

        occupied = set()
        self.slot_status = {}

        for s in self.slots:
            status = "kosong"
            for v in vehicles:
                iou = polygon_bbox_iou(s["polygon"], v["coords"], self.frame_shape)
                if iou >= iou_threshold:
                    status = "terisi"
                    occupied.add(s["id"])
                    break

            self.slot_status[s["id"]] = status

        return occupied


    #===================================
    # DETEKSI ANOMALI
    #===================================
    def detect_anomaly(self, vehicles):
        anomaly_slots = set()
        vehicle_count = len(vehicles)
        slot_count = len(self.slots)

        # Menghitung kepadatan kendaraan terhadap jumlah slot
        density = vehicle_count / slot_count

        # Menentukan mode analisis berdasarkan kepadatan
        if density >= 0.6:
            mode = "DENSE"   
        else:
            mode = "SPARSE"  

        for v in vehicles:
            cx, cy = bbox_centroid(v["coords"])
            centroid_hits = []
            iou_hits = []

            for s in self.slots:
                # Mode padat: gunakan centroid + IoU
                if mode == "DENSE":
                    inside = cv2.pointPolygonTest(
                        s["polygon"], (cx, cy), False
                    )
                    if inside >= 0:
                        centroid_hits.append(s["id"])

                # Semua mode: cek overlap IoU
                iou = polygon_bbox_iou(
                    s["polygon"], v["coords"], self.frame_shape
                )

                if iou >= 0.08:
                    iou_hits.append(s["id"])

            # Logika deteksi anomali
            # Jika satu kendaraan menempati 2 slot maka dikategorikan sebagai Anomali
            if mode == "DENSE":
                if len(set(centroid_hits) & set(iou_hits)) >= 2:
                    anomaly_slots.update(set(centroid_hits) & set(iou_hits))
            else :
                if len(iou_hits) >= 2:
                    anomaly_slots.update(iou_hits)
        
        return anomaly_slots

    #====================================
    # TEMPORAL FILTER ANOMALI
    #====================================
    # Menstabilkan deteksi anomali agar tidak berubah-ubah antar frame

    def temporal_filter(self, anomaly_slots):
        for slot_id in anomaly_slots:
            self.anomaly_lock[slot_id] = self.lock_frames
        
        stable_anomaly = set()
        
        for slot_id in list(self.anomaly_lock.keys()):
            stable_anomaly.add(slot_id)
            self.anomaly_lock[slot_id] -= 1
            if self.anomaly_lock[slot_id] <= 0:
                del self.anomaly_lock[slot_id]

        return stable_anomaly
    
    # ==========================
    # DETECT VIOLATION (motor dalam slot)
    # ==========================
    # Mendeteksi pelanggaran dengan IoU threhsold untuk motor = 0.1

    def detect_violation(self, vehicles, iou_threshold=0.1):
        violation_slots = set()
        for v in vehicles:
            if v["class"] != "motor":
                continue

            for s in self.slots:
                iou = polygon_bbox_iou(s["polygon"], v["coords"], self.frame_shape)
                if iou >= iou_threshold:
                    violation_slots.add(s["id"])

        return violation_slots


    # ==========================
    # VISUALISASI SLOT DAN LABEL
    # ==========================
    def draw_slots(self, frame, occupied, anomaly_slots, violation_slots):
        for s in self.slots:
            slot_id = s["id"]
            poly = s["polygon"]

            if slot_id in anomaly_slots:
                color = COLOR_ANOMALY
            elif slot_id in violation_slots:
                color = COLOR_VIOLATION
            elif slot_id in occupied:
                color = COLOR_OCCUPIED
            else:
                color = COLOR_EMPTY

            cv2.polylines(frame, [poly], True, color, 2)

            cx, cy = polygon_centroid(poly)
            cv2.putText(
                frame,
                slot_id,
                (cx - 10, cy),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                color,
                2
            )

    #==================================
    # VISUALISASI KENDARAAN
    #==================================
    # Menampilkan bounding box kendaraan hasil deteksi YOLO pada frame video
    # Berupa Bounding box, label kelas dan nilai confidence

    def draw_vehicles(self, frame, vehicles):
        for v in vehicles:
            x1, y1, x2, y2 = map(int, v["coords"])
            cls = v["class"]
            conf = v["conf"]

            color=COLOR_CAR if cls=="mobil" else COLOR_MOTORCYCLE 

            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

            #label text
            label = f"{cls} {conf:.2f}"
            (tw,th),_ = cv2.getTextSize(
                label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
            )

            cv2.rectangle(
                frame,
                (x1,y1-th-6),
                (x1+tw+4,y1),
                color,
                -1
            )

            cv2.putText(
                frame,
                label,
                (x1 + 2, y1 - 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0,0,0),
                1,
                cv2.LINE_AA
            )
    #===============================
    # PIPELINE SISTEM
    #===============================
    # Menggabungkan seluruh proses deteksi dalam satu alur kerja

    def process_frame(self, frame):
        vehicles = self.detect(frame)
        occupied = self.check_occupied(vehicles, frame)
        anomaly_slots = self.detect_anomaly(vehicles)

        for slot_id in anomaly_slots:
            self.slot_status[slot_id] = "anomali"
        
        occupied.update(anomaly_slots)
        
        violation_slots = self.detect_violation(vehicles)
        self.draw_slots(frame, occupied, anomaly_slots, violation_slots)
        return (frame, vehicles, occupied, anomaly_slots, violation_slots, self.slot_status)

