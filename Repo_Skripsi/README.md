# Klasifikasi Jenis Kendaraan Jalan Tol dengan YOLOv8n (InaTRC) pada CCTV Ruas Tol Cakung

Kode program skripsi **"Implementasi Arsitektur YOLOv8 Menggunakan Dataset InaTRC untuk Klasifikasi Jenis Kendaraan pada Citra CCTV Jalan Tol"**
Fatma Aura Nisa (NIM 2311102441196), Program Studi Teknik Informatika, Universitas Muhammadiyah Kalimantan Timur, 2026.
Pembimbing: Abdul Rahim, S.Kom., M.Cs.

Model YOLOv8n dilatih (fine-tuning) dengan dataset InaTRC untuk lima golongan kendaraan tol, lalu program pengujian menghitung kendaraan pada tayangan CCTV Ruas Tol Cakung dan membandingkannya dengan hitungan manual.

> Program ini adalah **alat uji penelitian**, bukan sistem pengganti klasifikasi golongan di gerbang tol.

## Struktur folder

```
.
├── README.md
├── requirements.txt
├── .gitignore
├── LICENSE
├── src/
│   ├── golongan_kendaraan.py        # program pengujian: deteksi, pelacakan, penghitungan per golongan, FPS dan latensi
│   ├── evaluasi.py        # evaluasi model pada set uji InaTRC
│   ├── data.yaml          # konfigurasi dataset InaTRC untuk pelatihan dan evaluasi
│   ├── gabung_hasil14sesi.py    # menggabungkan CSV hasil banyak sesi (CSV, HTML, xlsx)
│   └── cek_resolusi.py    # sebaran resolusi citra dataset InaTRC
├── hasil sesi/                      # CSV 14 sesi pengujian (9 November sampai 19 Desember 2026)
└── hasil gabungan/
    ├── detail golongan kendaraan semua sesi.xlsx   # detail semua sesi dan ringkasannya
    └── laporan_semua_sesi.html                     # laporan HTML gabungan 14 sesi
```

## Lingkungan yang digunakan

- Intel Core i7-1165G7, RAM 8 GB, tanpa GPU diskret, Windows 11
- Python 3.12, Ultralytics 8.4.158, PyTorch 2.14.0, OpenCV

```
pip install -r requirements.txt
```

## Data dan bobot (tidak disertakan di repositori)

- **Dataset InaTRC**: unduh dari Mendeley Data, https://doi.org/10.17632/kddgphck3b.1 (lisensi CC BY 4.0, Chasanah dkk.). Mohon cantumkan atribusi bila dipakai.
- **Bobot model `best.pt`**: lihat bagian *Releases* pada repositori ini.
- **Tayangan CCTV** diproses langsung dan tidak direkam atau disimpan, sehingga tidak ada berkas video.

## Cara menjalankan

1. Pasang Python 3.12, lalu pasang pustaka:

   ```
   pip install -r requirements.txt
   ```

2. Unduh dataset InaTRC (tautan di atas) dan letakkan di folder `datasets/InaTRC/`. Sesuaikan jalur di `src/data.yaml`.

3. **Pelatihan** (tahap awal 30 epoch, lalu dilanjutkan 70 epoch dari bobot terakhir):

   ```
   yolo detect train model=yolov8n.pt data=src/data.yaml imgsz=640 batch=8 epochs=30 optimizer=AdamW device=cpu
   yolo detect train model=runs/detect/train/weights/last.pt data=src/data.yaml imgsz=640 batch=8 epochs=70 optimizer=AdamW device=cpu
   ```

4. **Evaluasi pada set uji InaTRC:**

   ```
   python src/evaluasi.py
   ```

5. **Pengujian pada tayangan CCTV.** Unduh `best.pt` dari *Releases* dan letakkan di folder utama, lalu:

   ```
   python src/golongan_kendaraan.py
   ```

   Program membuka tayangan CCTV, menghitung kendaraan per golongan di zona deteksi, dan menyimpan satu berkas `hasil_klasifikasi_*.csv` per sesi. Tayangan diproses langsung dan tidak direkam.

   **Catatan sesi:** pada awal setiap sesi program meminta isian "Catatan sesi". Untuk sesi pengujian skripsi, isi dengan **`penelitian skripsi`**. Sesi dengan catatan lain (misalnya uji pendahuluan) tetap tersimpan di CSV, tetapi tidak ikut dihitung saat langkah 6.

   Parameter (zona deteksi, ambang confidence per golongan, penyaring) ada di bagian awal berkas `golongan_kendaraan.py`. Setel `MODE_KALIBRASI = True` hanya untuk melihat koordinat piksel tanpa YOLO.

6. **Menggabungkan hasil banyak sesi** (hanya sesi yang kolom "Catatan Sesi"-nya memuat kata "penelitian skripsi"):

   ```
   python src/gabung_hasil14sesi.py "hasil sesi"
   ```

## Hasil ringkas

- Set uji InaTRC: mAP@0.5 0,799 dan mAP@0.5:0.95 0,602
- CCTV Ruas Tol Cakung, 14 sesi (17,24 jam): galat total 6,6% dari hitungan manual; kecepatan rata-rata 15,29 FPS pada CPU
- Golongan III sampai V tidak terhitung oleh program pada pengujian ini. Pembahasannya ada di Bab III skripsi.

## Lisensi

Kode ini memakai pustaka Ultralytics (AGPL-3.0), sehingga repositori ini dilisensikan **AGPL-3.0**. Dataset InaTRC memiliki lisensi sendiri (CC BY 4.0).
