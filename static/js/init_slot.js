// ==========================
// SETUP CANVAS & VARIABEL
// ==========================
// Menyiapkan canvas untuk menggambar area slot parkir dan variabel dasar sistem

let canvas = document.getElementById("canvas");
let ctx = canvas.getContext("2d");

let img = new Image();
let points = [];
let slots = {};
let slotCount = 1;
let isDrawing = false;


//==========================
// STATE EDITING SLOT
// ==========================
// Menyimpan status interaksi user seperti drag, edit titik, dan hover

let dragStart = null;
let dragPoint = null;
let dragSlotId = null;
let dragPointIndex = null;
let hoverSlotId = null;

let mouseMoved = false;
let isDragging = false;

let dragWholeSlot = false;
let dragOffset = { x: 0, y: 0 };

const SNAP_RADIUS = 10;
const POINT_RADIUS = 3;

// ==========================
// UPLOAD GAMBAR / VIDEO
// ==========================
// Menampilkan file yang diupload ke canvas sebagai background untuk labeling slot

document.getElementById("fileUpload").addEventListener("change", function (e) {
    const file = e.target.files[0];
    if (!file) return;

    // Reset slots dulu
    points = [];
    slots = {};
    slotCount = 1;
    isDrawing = false;
    hoverSlotId = null;

    if (file.type.startsWith("image/")) {
        const reader = new FileReader();
        reader.onload = function (event) {
            img.onload = function () {
                canvas.width = img.width;
                canvas.height = img.height;
                redraw();
            };
            img.src = event.target.result;
        };
        reader.readAsDataURL(file);

} else if (file.type.startsWith("video/")) {
    const video = document.createElement("video");
    video.src = URL.createObjectURL(file);
    video.muted = true; 
    video.play(); // pastikan video mulai load

    video.addEventListener("loadeddata", () => {
        // beri delay 50-100ms supaya frame pertama siap
        setTimeout(() => {
            canvas.width = video.videoWidth;
            canvas.height = video.videoHeight;

            ctx.drawImage(video, 0, 0, video.videoWidth, video.videoHeight);

            // simpan frame ke img
            img.src = canvas.toDataURL("image/png");
            redraw();
            video.pause();
        }, 50);
    });
} else {
        alert("File bukan gambar atau video!");
    }
});

// =========================
// IMPORT KOORDINAT SLOT
// =========================
// Mengambil data slot dari file JSON untuk diedit kembali di canvas

document.getElementById("importSlots").addEventListener("change", function(e){
    const file = e.target.files[0];
    if (!file) return;

    if (!img.src) {
        alert("Upload gambar/video dulu sebelum import koordinat!");
        return;
    }

    const reader = new FileReader();
    reader.onload = function(event){
        try {
            const data = JSON.parse(event.target.result);

            slots = {}; // reset
            slotCount = 1;

            for (let key in data) {  
                let slotPoints = data[key].map(p => [p.x, p.y]);

                // Hapus titik terakhir jika sama dengan titik pertama
                if (slotPoints.length > 1) {
                    let first = slotPoints[0];
                    let last = slotPoints[slotPoints.length - 1];
                    if (first[0] === last[0] && first[1] === last[1]) {
                        slotPoints.pop();
                    }
                }

                slots[key] = slotPoints;
                slotCount++;
            }

            redraw();
            updateBox();
            alert("Koordinat berhasil diimport!");
        } catch(err) {
            alert("File koordinat tidak valid!");
            console.error(err);
        }
    };
    reader.readAsText(file);
});



// =========================
// CANVAS EVENTS
// =========================

// EVENT MOUSE DOWN (DRAW / EDIT)
// Menentukan aksi user: menggambar slot, edit titik, atau drag slot

canvas.addEventListener("mousedown", function (e) {
    if (!img.src) return;

    let { x, y } = getMousePos(e);
    dragStart = { x, y };
    mouseMoved = false;

    let found = findNearbyPoint(x, y);

    //MODE EDIT TITIK
    if (found) {
        dragPoint = found.point;
        dragSlotId = found.slotId;
        dragPointIndex = found.index;
        hoverSlotId = found.slotId;
        isDragging = true;
        canvas.style.cursor = "grabbing";
        return;
    }

    //DRAG SLOT UTUH
    for (let slotId in slots) {
        if (isPointInPolygon(x, y, slots[slotId])) {
            dragWholeSlot = true;
            dragSlotId = slotId;
            dragOffset.x = x;
            dragOffset.y = y;
            canvas.style.cursor = "grabbing";
            return;
        }
    }

    //MODE DRAW BARU
    if (!isDrawing) {
        points = [];
        isDrawing = true;
    }

    points.push([x, y]);
    redraw();

    if (points.length === 4) {
        slots["slot_" + slotCount] = points.map(p => [...p]);
        slotCount++;
        points = [];
        isDrawing = false;
        redraw();
        updateBox();
    }
});

    
// EVENT MOUSE MOVE (DRAG UPDATE / HOVER)
// Mengupdate posisi titik atau slot saat user melakukan drag

canvas.addEventListener("mousemove", function (e) {
    if (!img.src) return;

    let { x, y } = getMousePos(e);

    if (dragStart) {
        let dist = Math.hypot(x - dragStart.x, y - dragStart.y);
        if (dist > 3) mouseMoved = true;
    }

    //DRAG TITIK
    if (isDragging && dragPoint) {
        dragPoint[0] = x;
        dragPoint[1] = y;
        slots[dragSlotId][dragPointIndex] = [x, y];
        redraw();
        updateBox();
        return;
    }

    //DRAG SLOT UTUH
    if (dragWholeSlot && dragSlotId) {
        let dx = x - dragOffset.x;
        let dy = y - dragOffset.y;

        slots[dragSlotId] = slots[dragSlotId].map(p => [p[0] + dx, p[1] + dy]);

        dragOffset.x = x;
        dragOffset.y = y;

        redraw();
        updateBox();
        return;
    } 

    //HOVER TITIK
    let found = findNearbyPoint(x, y);
    if (found){
        hoverSlotId = found.slotId;
        canvas.style.cursor = "grab";
    } else {
        hoverSlotId = null;

        for (let slotId in slots) {
            if (isPointInPolygon(x, y, slots[slotId])) {
                hoverSlotId = slotId;
                break;
            }
        }

        hoverSlotId = hoverSlot;
        canvas.style.cursor = hoverSlot ? "move" : "default";
    }
    redraw();
});

// EVENT MOUSE UP (END DRAG)
// Mengakhiri proses drag atau edit slot

canvas.addEventListener("mouseup", function () {
    dragWholeSlot = false;
    dragPoint = null;
    dragSlotId = null;
    dragPointIndex = null;
    isDragging = false;
    dragStart = null;
    canvas.style.cursor = "default";
});


// =========================
// HELPER FUNCTIONS
// =========================
// Fungsi bantu untuk koordinat, deteksi titik, dan pengecekan polygon

function getMousePos(e) {
    let rect = canvas.getBoundingClientRect();
    let scaleX = canvas.width / rect.width;
    let scaleY = canvas.height / rect.height;
    return {
        x: Math.round((e.clientX - rect.left) * scaleX),
        y: Math.round((e.clientY - rect.top) * scaleY)
    };
}

function findNearbyPoint(x, y) {
    for (let slotId in slots) {
        let slot = slots[slotId];
        for (let i = 0; i < slot.length; i++) {
            let p = slot[i];
            if (Math.hypot(p[0] - x, p[1] - y) <= SNAP_RADIUS) {
                return { point: p, slotId, index: i };
            }
        }
    }
    return null;
}

function isPointInPolygon(x, y, polygon) {
    let inside = false;
    for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
        let xi = polygon[i][0], yi = polygon[i][1];
        let xj = polygon[j][0], yj = polygon[j][1];

        let intersect = ((yi > y) != (yj > y)) &&
                        (x < (xj - xi) * (y - yi) / (yj - yi + 1e-6) + xi);
        if (intersect) inside = !inside;
    }
    return inside;
}


// =========================
// DRAW FUNCTIONS
// =========================
// Menggambar slot, titik, dan label pada canvas

function drawPoint(x, y, active = false) {
    ctx.fillStyle = active ? "orange" : "red";
    ctx.beginPath();
    ctx.arc(x, y, POINT_RADIUS, 0, Math.PI * 2);
    ctx.fill();
}

function drawLines(pts, highlight = false) {
    if (pts.length < 2) return;
    ctx.strokeStyle = highlight ? "yellow" : "red";
    ctx.lineWidth = highlight ? 3 : 2;
    ctx.beginPath();
    ctx.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
    ctx.closePath();
    ctx.stroke();
}

function redraw() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (img.src) ctx.drawImage(img, 0, 0);

    // SLOT TERSIMPAN
    Object.keys(slots).forEach(slotId => {
        let slot = slots[slotId];
        let highlight = slotId === hoverSlotId || slotId === dragSlotId;
        drawLines(slot, highlight);
        slot.forEach(p => drawPoint(p[0], p[1], dragPoint === p));

        // Label slot
        let c = slot[0];
        ctx.fillStyle = highlight ? "yellow" : "white";
        ctx.font = "14px Arial";
        ctx.fillText(slotId, c[0] + 5, c[1] - 5);
    });

    // SLOT BARU
    if (isDrawing && points.length > 0) {
        drawLines(points, true);
        points.forEach(p => drawPoint(p[0], p[1]));
    }
}

// =========================
// CONTROL BUTTONS
// =========================
// Menghapus titik terakhir atau menghapus semua slot

function undoPoint() {
    if (points.length > 0) {
        points.pop();
        redraw();
    }
}

function clearAll() {
    points = [];
    slots = {};
    slotCount = 1;
    isDrawing = false;
    hoverSlotId = null;
    redraw();
    updateBox();
}

// =========================
// SAVE & UPDATE DATA SLOT
// =========================
//  Menyimpan koordinat slot ke JSON dan menampilkan data real-time

function updateBox() {
    let formatted = {};
    Object.keys(slots).forEach(key => {
        formatted[key] = slots[key].map(p => ({ x: p[0], y: p[1] }));
    });
    document.getElementById("coordBox").textContent =
        JSON.stringify(formatted, null, 2);
}

function saveSlots() {
    let areaNum = prompt("Masukkan nomor area parkir (misal 1,2,3):");
    if (!areaNum) return alert("Area parkir tidak boleh kosong!");

    let formatted = {};
    Object.keys(slots).forEach(key => {
        formatted[key] = slots[key].map(p => ({ x: p[0], y: p[1] }));
    });

    fetch("/save-slot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            filename: `area_parkir_${areaNum}.json`,
            slots: formatted
        })
    }).then(() =>
        alert(`Koordinat area parkir ${areaNum} berhasil disimpan`)
    );
}
