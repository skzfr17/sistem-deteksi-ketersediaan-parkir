# Sistem Deteksi Ketersediaan Parkir Menggunakan Citra Video Berbasis CNN pada YOLO11  

## Menggunakan pendekatan Region of Interest (ROI) dan perhitungan Intersection over Union (IoU)

---

### Fitur Utama
- Deteksi kendaraan otomatis  
- Monitoring slot parkir secara real-time  
- Deteksi anomali parkir  
- Deteksi pelanggaran parkir  
- Input video file maupun kamera live  
- Dashboard visual status slot parkir  
- Informasi jumlah slot parkir tersedia  

---

**Konfigurasi kamera**:<br>
Resolusi    : 720p
Frame rate  : 30 fps

---

#### Installasi
**Install depedensi**
```bash
pip install -r requirements.txt 

```
**Menjalankan sistem**
```bash
python app.py
```
---

Video testing: https://drive.google.com/drive/folders/1Ie417h5WBX0n_-fuVs0QtG1LRkVQOljJ?usp=sharing  

#### Keterangan Penggunaan Nama File Video:
*Pada setiap nama file video terdapat kode **co(n)** di bagian akhir nama file*.  
*Kode **co** menunjukkan **koordinat ROI** yang digunakan, yaitu area parkir yang telah didefinisikan pada sistem sebagai **area_parkir**.*

##### Contoh Nama File: Parkir 1_Pagi(3)_co(8)
*Penjelasan:*
- **Parkir 1** = Lokasi parkir
- **Pagi(3)** = Sesi atau urutan pengambilan video
- **co(8)** = Menggunakan koordinat `area_parkir_8`  

##### Cara Penggunaan
*Saat menjalankan video tersebut pada sistem, pengguna harus memilih `area_parkir_8` agar proses deteksi berjalan sesuai konfigurasi ROI.*