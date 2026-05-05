// ==========================
// INITIALISASI HALAMAN
// ==========================
// Menjalankan seluruh script setelah halaman selesai dimuat

document.addEventListener("DOMContentLoaded", () => {
    
    // INISIALISASI UI
    // Mengambil elemen DOM dan menyiapkan tampilan video stream

    const startBtn = document.getElementById("btnStart");
    const stopBtn = document.getElementById("btnStop");
    const videoInput = document.getElementById("videoInput");
    const areaSelect = document.getElementById("areaSelect");

    const videoPreview = document.getElementById("videoPreview");
    if (!videoPreview) return console.error("Elemen #videoPreview tidak ditemukan");

    // VIDEO PREVIEW SETUP
    // Menyiapkan elemen untuk menampilkan hasil streaming video
    let videoImg = document.getElementById("videoStream");
    let placeholder = document.getElementById("videoPlaceholder");

    if (!videoImg) {
        videoImg = document.createElement("img");
        videoImg.id = "videoStream";
        videoImg.style.width = "100%";
        videoImg.style.display = "none";
        videoPreview.appendChild(videoImg);
    }

    if (!placeholder) {
        placeholder = document.createElement("span");
        placeholder.id = "videoPlaceholder";
        placeholder.innerHTML = 'Tekan <b>Mulai Deteksi</b><br>Video akan tampil di sini';
        videoPreview.appendChild(placeholder);
    }

    // ================= STATE =================
    // Menyimpan interval polling data realtime dari backend
    let pollingInterval = null;

    // ================= UPDATE RINGKASAN SLOT =================
    // Mengupdate informasi jumlah total, kosong, dan terisi pada UI
    function updateSummary(total, empty, filled) {
        document.getElementById("totalSlot").textContent = total;
        document.getElementById("emptySlot").textContent = empty;
        document.getElementById("filledSlot").textContent = filled;
    }

    // ================= UPDATE ALERT ANOMALI =================
    // Menampilkan slot yang terdeteksi anomali
    function updateAnomalyAlert(anomalyIds) {
        const alertBox = document.getElementById("anomalyAlert");
        const listSpan = document.getElementById("anomalyList");

        if (!alertBox || !listSpan) return;

        if (anomalyIds.length > 0) {
            alertBox.style.display = "block";
            listSpan.textContent = anomalyIds.join(", ");
        } else {
            alertBox.style.display = "none";
            listSpan.textContent = "";
        }
    }

    // ================= UPDATE ALERT VIOLATION (PELANGGARAN)=================
    // Menampilkan slot yang terjadi pelanggaran (motor di slot)
    function updateViolationAlert(violationIds) {
        const alertBox = document.getElementById("violationAlert");
        const listSpan = document.getElementById("violationList");

        if (!alertBox || !listSpan) return;

        if (violationIds.length > 0) {
            alertBox.style.display = "block";
            listSpan.textContent = violationIds.join(", ");
        } else {
            alertBox.style.display = "none";
            listSpan.textContent = "";
        }
    }

    // ================= LOAD AREA PARKIR =================
    // Mengambil daftar area parkir dari backend dan mengisi dropdown pilihan area
    function loadAreas() {
        fetch("/get-areas")
            .then(res => res.json())
            .then(data => {
                areaSelect.innerHTML = "";
                data.forEach(area => {
                    const opt = document.createElement("option");
                    opt.value = area.replace("area_parkir_", "");
                    opt.textContent = area;
                    areaSelect.appendChild(opt);
                });
            })
            .catch(err => console.error("Gagal load area parkir:", err));
    }

    loadAreas();

    // ================= MULAI DETEKSI =================
    // Mengirim permintaan ke backend untuk memulai deteksi berdasarkan area dan mode yang dipilih

    startBtn.addEventListener("click", async () => {
        const formData = new FormData();
        const area = areaSelect.value;
        formData.append("area", area);

        const mode = document.querySelector('input[name="mode"]:checked')?.value || "video";

        if (mode === "video") {
            if (!videoInput.files.length) {
                alert("Pilih video terlebih dahulu");
                return;
            }
            formData.append("video", videoInput.files[0]);
        }

        try {
            const res = await fetch("/start-detect", {
                method: "POST",
                body: formData
            });

            if (!res.ok) throw new Error("Gagal memulai deteksi");

            videoImg.src = "/video-feed?t=" + Date.now();
            videoImg.style.display = "block";
            placeholder.style.display = "none";

            startPolling();
        } catch (err) {
            console.error(err);
            alert("Gagal memulai deteksi");
        }
    });

    // ================= STOP DETEKSI =================
    // Mengirim permintaan ke backend untuk menghentikan deteksi dan membersihkan tampilan

    stopBtn.addEventListener("click", async () => {
        await fetch("/stop-detect");
        stopPolling();

        videoImg.src = "";
        videoImg.style.display = "none";
        placeholder.style.display = "block";

        updateSummary(0, 0, 0);
        updateAnomalyAlert([]);
        updateViolationAlert([]);
        document.getElementById("fpsValue").textContent = "-";
    });

    // ================= REAL-TIME POLLING DATA =================
    // Mengambil data statistik dari backend secara berkala dan mengupdate UI

    function startPolling() {
        if (pollingInterval) return;

        pollingInterval = setInterval(async () => {
            try {
                const res = await fetch("/info");
                if (!res.ok) return;

                const data = await res.json();

                updateSummary(
                    data.total,
                    data.empty,
                    data.occupied
                );

                updateAnomalyAlert(data.anomaly_slots || []);
                updateViolationAlert(data.violation_slots || []);

                document.getElementById("fpsValue").textContent = data.fps ?? "-";
            } catch (err) {
                console.error("Polling error:", err);
            }
        }, 200);
    }

    function stopPolling() {
        if (pollingInterval) {
            clearInterval(pollingInterval);
            pollingInterval = null;
        }
    }

    // ================= SWITCH MODE DETEKSI =================
    // Mengatur mode input (video atau realtime kamera)

    document.getElementById("modeRealtime")?.addEventListener("change", e => {
        if (e.target.checked) {
            videoInput.parentElement.style.display = "none";
        }
    });

    document.getElementById("modeVideo")?.addEventListener("change", e => {
        if (e.target.checked) {
            videoInput.parentElement.style.display = "block";
        }
    });
});
