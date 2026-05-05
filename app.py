# =============================
# IMPORT & INISIALISASI FLASK
# =============================
# Mengimpor library dan membuat aplikasi Flask untuk sistem deteksi parkir

from flask import Flask, render_template, Response, request, jsonify
import cv2
import json
import os
import time
import threading
from collections import deque
from yolo_detector import YoloParkingDetector

app = Flask(__name__)

# ==========================
# KONFIGURASI SISTEM
# ==========================
# Menentukan folder, model, resolusi, dan parameter sistem

UPLOAD_FOLDER = "uploads"
MODEL_PATH = "models/best.pt"

JSON_WIDTH, JSON_HEIGHT = 1280, 720
DISPLAY_WIDTH, DISPLAY_HEIGHT = 1280, 720

YOLO_WIDTH, YOLO_HEIGHT = 640, 360
YOLO_INTERVAL = 0.15
MAX_FPS = None

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# =============================
# STATE GLOBAL SISTEM
# =============================
# Menyimpan frame, hasil deteksi, dan status sistem secara global

frame_buffer = deque(maxlen=3)
cap = None
detector = None
running = False

frame_lock = threading.Lock()
latest_frame = None
yolo_result_latest = None
last_yolo_time = 0

fps_history = deque(maxlen=10)

# ==========================
# DATA INFORMASI REAL-TIME
# ==========================
# Menyimpan informasi hasil deteksi untuk ditampilkan ke frontend

info_data = {
    "fps": 0,
    "total": 0,
    "occupied": 0,
    "empty": 0,
    "occupied_ids": [],
    "anomaly_slots": [],
    "violation_slots": [],
    "slot_status": {}
}

# FOLDER JSON SLOT
SLOT_FOLDER = os.path.join(app.static_folder, "slot_data")

# ==========================
# GET DAFTAR AREA PARKIR
# ==========================
# Mengambil daftar area parkir dari file JSON yang tersedia

@app.route("/get-areas")
def get_areas():
    areas = []
    try:
        for filename in os.listdir(SLOT_FOLDER):
            if filename.endswith(".json") and filename.startswith("area_parkir_"):
                areas.append(filename.replace(".json", ""))  # hapus .json
        areas.sort()  # optional, supaya urut
    except Exception as e:
        print("Error load areas:", e)
    return jsonify(areas)

# ================= ROUTES =================

# ==========================
# ROUTES HALAMAN WEB
# ==========================
# Menyediakan halaman utama dan halaman deteksi

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/deteksi-kendaraan")
def deteksi_kendaraan():
    return render_template("deteksi.html")

# ==========================
# START DETEKSI
# ==========================
# Menginisialisasi kamera, model YOLO, dan memulai thread deteksi

@app.route("/start-detect", methods=["POST"])
def start_detect():
    global cap, detector, running, last_yolo_time
    global frame_latest, latest_frame, yolo_result_latest

    running = False
    time.sleep(0.3)

    if cap:
        cap.release()
        cap = None

    area = request.form.get("area", "1")
    slot_file = os.path.join("static", "slot_data", f"area_parkir_{area}.json")
    if not os.path.exists(slot_file):
        return "Slot tidak ditemukan", 400

    with open(slot_file) as f:
        slots_data = json.load(f)

    slots_list = [{"label": k, "points": v} for k, v in slots_data.items()]

    video = request.files.get("video")
    if video and video.filename:
        path = os.path.join(UPLOAD_FOLDER, video.filename)
        video.save(path)
        cap = cv2.VideoCapture(path)
    else:
        cap = None
        for i in [1, 2, 3]:
            temp_cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
            if temp_cap.isOpened():
                cap = temp_cap
                print("Menggunakan kamera index:", i)
                break
            else:
                temp_cap.release()
        
        if cap is None:
            cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
            if cap.isOpened():
                print("Fallback ke kamera laptop (index 0)")
            else:
                return "Kamera tidak ditemukan", 500

    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    ret, frame = cap.read()
    if not ret:
        return "Gagal membaca kamera", 500
    
    global MAX_FPS

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps is None or fps <= 1:
        fps = 25 

    MAX_FPS = fps
    print("FPS video:", MAX_FPS)


    h, w = frame.shape[:2]

    detector = YoloParkingDetector(MODEL_PATH, slots_list, conf_threshold=0.6)
    detector.set_scale(w, h, JSON_WIDTH, JSON_HEIGHT)

    info_data.update({
        "fps": 0,
        "total": len(slots_list),
        "occupied": 0,
        "empty": len(slots_list),
        "occupied_ids": [],
        "anomaly_slots": [],
        "slot_status": {}
    })

    frame_latest = None
    latest_frame = None
    yolo_result_latest = None
    last_yolo_time = 0
    running = True

    threading.Thread(target=capture_loop, daemon=True).start()
    threading.Thread(target=yolo_loop, daemon=True).start()
    threading.Thread(target=video_loop, daemon=True).start()

    return "OK"

# ================= THREADS =================

# ==========================
# CAPTURE FRAME LOOP
# ==========================
# Mengambil frame dari kamera/video secara real-time

def capture_loop():
    global running, cap, MAX_FPS, frame_buffer

    if not MAX_FPS or MAX_FPS <= 0:
        MAX_FPS = 25

    frame_interval = 1.0 / MAX_FPS

    while running and cap and cap.isOpened():
        start_time = time.time()

        ret, frame = cap.read()
        if not ret or frame is None:
            time.sleep(0.01)
            continue

        with frame_lock:
            frame_buffer.append(frame.copy())

        elapsed = time.time() - start_time
        time.sleep(max(0, frame_interval - elapsed))

# ==========================
# YOLO DETECTION LOOP
# ==========================
# Melakukan inferensi YOLO secara terpisah dari proses video

def yolo_loop():
    global yolo_result_latest, last_yolo_time, running

    while running:
        now = time.time()
        if now - last_yolo_time < YOLO_INTERVAL:
            time.sleep(0.005)
            continue

        with frame_lock:
            frame = frame_buffer[-1].copy() if frame_buffer else None

        if frame is None:
            time.sleep(0.01)
            continue

        frame_yolo = cv2.resize(frame, (YOLO_WIDTH, YOLO_HEIGHT))
        sx = frame.shape[1] / YOLO_WIDTH
        sy = frame.shape[0] / YOLO_HEIGHT

        start_inf = time.time()
        try:
            vehicles = detector.detect(frame_yolo)
        except Exception as e:
            print("YOLO error:", e)
            vehicles = []

        end_inf = time.time()
        inf_time = (end_inf - start_inf) * 1000  # ms

        # SCALE BALIK KE FRAME ASLI
        for v in vehicles:
            v["coords"] = [
                v["coords"][0] * sx,
                v["coords"][1] * sy,
                v["coords"][2] * sx,
                v["coords"][3] * sy,
            ]

        occupied = detector.check_occupied(vehicles, frame)
        anomaly_slots = detector.detect_anomaly(vehicles)
        violation_slots = detector.detect_violation(vehicles)

        yolo_result_latest = (vehicles, occupied, anomaly_slots, violation_slots, detector.slot_status.copy())
        last_yolo_time = now

        print(f"[YOLO] Inference: {inf_time:.1f} ms | Objects: {len(vehicles)}")

        time.sleep(0.001)

# ==========================
# VIDEO RENDER LOOP
# ==========================
# Menggabungkan hasil deteksi dan menampilkan ke frame output

def video_loop():
    global latest_frame, running

    prev_time = time.time()

    while running:
        with frame_lock:
            if len(frame_buffer) == 0:
                frame = None
            else:
                frame = frame_buffer[-1].copy()

        if frame is None:
            time.sleep(0.005)
            continue

        if yolo_result_latest:
            vehicles, occupied, anomaly_slots, violation_slots, slot_status = yolo_result_latest

            detector.draw_slots(frame, occupied, anomaly_slots, violation_slots)
            detector.draw_vehicles(frame, vehicles)

            total = len(detector.slots)
            
            occupied_total = set(occupied)
            occupied_total.update(anomaly_slots)
            occupied_total.update(violation_slots)

            occ = len(occupied_total)
            info_data.update({
                "total": total,
                "occupied": occ,
                "empty": total - occ,
                "occupied_ids": list(occupied_total),
                "anomaly_slots":list(anomaly_slots),
                "violation_slots":list(violation_slots),
                "slot_status": slot_status
            })

        # FPS DISPLAY
        now = time.time()
        fps = 1 / max(now - prev_time, 1e-6)
        fps_history.append(fps)
        info_data["fps"] = round(sum(fps_history) / len(fps_history), 1)
        prev_time = now

        frame = cv2.resize(frame, (DISPLAY_WIDTH, DISPLAY_HEIGHT))

        with frame_lock:
            latest_frame = frame.copy()

        time.sleep(0.002)


# ================= STREAM =================

# ==========================
# VIDEO STREAMING
# ==========================
# Mengubah frame menjadi stream MJPEG untuk ditampilkan di browser

def generate_frames():
    global latest_frame

    while True:
        if not running:
            time.sleep(0.1)
            continue

        with frame_lock:
            frame = latest_frame.copy() if latest_frame is not None else None

        if frame is None:
            time.sleep(0.01)
            continue

        _, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" +
               buffer.tobytes() + b"\r\n")

@app.route("/video-feed")
def video_feed():
    return Response(generate_frames(),
                    mimetype="multipart/x-mixed-replace; boundary=frame")

# ==========================
# API INFO REAL-TIME
# ==========================
# Mengirim data statistik ke frontend (dashboard)

@app.route("/info")
def info():
    return jsonify(info_data)

# ==========================
# CONTROL SYSTEM
# ==========================
# Menghentikan proses deteksi

@app.route("/stop-detect")
def stop_detect():
    global running
    running = False
    return "Stopped"

@app.route("/init-slot")
def init_slot():
    return render_template("init_slot.html")


# ==========================
# SIMPAN SLOT PARKIR
# ==========================
# Menyimpan hasil labeling slot ke file JSON

@app.route("/save-slot", methods=["POST"])
def save_slot():
    data = request.get_json()
    filename = data.get("filename")
    slots = data.get("slots")

    if not filename or not slots:
        return jsonify({"error": "Filename atau slots tidak ditemukan"}), 400

    # folder simpan slot
    SLOT_FOLDER = os.path.join("static", "slot_data")
    os.makedirs(SLOT_FOLDER, exist_ok=True)

    filepath = os.path.join(SLOT_FOLDER, filename)
    with open(filepath, "w") as f:
        json.dump(slots, f, indent=4)

    return jsonify({"message": f"File {filename} berhasil disimpan"})

# ==========================
# RUN FLASK APP
# ==========================
# Menjalankan server Flask untuk sistem deteksi parkir

if __name__ == "__main__":
    app.run(debug=True, threaded=True)
