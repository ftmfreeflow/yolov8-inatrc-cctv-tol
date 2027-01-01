from ultralytics import YOLO
import cv2
import time
import os
import csv
import html
from collections import Counter
from datetime import datetime

# ==========================================================
# PROGRAM PENGUJIAN KLASIFIKASI GOLONGAN KENDARAAN TOL (v8)
# Disesuaikan dengan isi proposal revisi (Bab II, 2.3.5 dan 2.3.6):
#  - tayangan diproses langsung, TIDAK direkam (tidak ada video/gambar disimpan)
#  - bila aliran terputus, program berhenti dan sesi diulang dari awal
#  - dicatat: resolusi & laju bingkai sumber, cuaca, waktu mulai/selesai
#  - dilaporkan: FPS rata-rata/terendah/tertinggi dan latensi ujung ke ujung
#  - hitungan manual lewat tombol 1-5, galat dan akurasi dihitung otomatis
# ==========================================================

# ==========================
# LAPORAN BERKALA
# ==========================
REPORT_INTERVAL_SECONDS = 30  # CSV, HTML, dan ringkasan terminal diperbarui tiap 30 detik
TAMPILKAN_TARIF = True        # tarif dan pendapatan ikut di laporan (False = disembunyikan)

# ==========================
# HITUNGAN MANUAL (pembanding, 2.3.6)
# ==========================
# Saat menonton tayangan, tekan tombol angka tiap ada kendaraan lewat:
#   1 = Golongan I, 2 = II, 3 = III, 4 = IV, 5 = V   |   u = batalkan tekanan terakhir
# Fokus layar harus pada jendela video agar tombol terbaca.
MANUAL_KEYS_AKTIF = True

# ==========================
# KONFIGURASI FFMPEG UNTUK HLS (.m3u8)
# ==========================
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = (
    "protocol_whitelist;file,http,https,tcp,tls,crypto,hls,applehttp|"
    "rtsp_transport;tcp"
)

# ==========================
# MODE KALIBRASI
# ==========================
# True  -> Buka video TANPA YOLO, klik di layar buat lihat koordinat piksel
#          (buat menentukan ROI_* dan GATE_LANES di bawah).
# False -> Mode normal, jalankan sistem deteksi & klasifikasi seperti biasa.
MODE_KALIBRASI = False

# ==========================
# MODE DEBUG
# ==========================
# True  -> Tampilkan SEMUA kotak deteksi di layar (ungu = di dalam ROI,
#          kuning = di luar ROI) lengkap dengan id, kelas, confidence,
#          dan jumlah frame.
# False -> Tampilan bersih. WAJIB False saat mengukur FPS.
MODE_DEBUG = False

# ==========================
# KONFIGURASI UMUM
# ==========================

# Model hasil training InaTRC: bobot terbaik (best.pt) dari pelatihan lanjutan 100 epoch
# (30 epoch pertama + 70 epoch lanjutan). Samakan dengan Kode 2.1 di proposal.
# Untuk memakai model 30 epoch pertama, ganti "train_inatrc_lanjut" menjadi "train_inatrc".
MODEL_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "runs", "detect", "runs_saya", "train_inatrc_lanjut", "weights", "best.pt"
)

VIDEO_URL = "https://camera.jtd.co.id/camera/share/tios/2/81/index.m3u8"

# Tracker. None = pakai tracker bawaan Ultralytics (sama seperti uji 7 dan 15 Oktober yang hasilnya wajar).
# "botsort.yaml" = paksa BoT-SORT (sesuai tulisan proposal). Uji 4 November memakai ini dan hitungannya
# berlebihan, jadi bandingkan keduanya lewat uji 1 menit (lihat penjelasan di chat).
TRACKER = None

CONFIDENCE = 0.25           # ambang confidence umum (Tabel 2.5)

MIN_FRAMES_TO_CONFIRM = 3   # minimal muncul 3 frame baru dianggap kendaraan asli (Tabel 2.5)
MIN_MOVE_RATIO = 0.005      # kendaraan harus bergeser minimal 0,5% lebar frame (~6 px pada 1280) sejak
                            # pertama terlihat; benda diam (plang, tiang, struktur gerbang) tidak dihitung
MAX_ASPECT_HW = 1.25        # kotak lebih TINGGI dari ini (tinggi/lebar) dianggap bukan kendaraan
                            # (kotak gabungan mobil + plang di uji 4 Nov: sekitar 1,38; mobil: sekitar 1)
DEDUP_SECONDS = 1.5         # ID baru yang muncul dekat ID lama yang barusan hilang = kendaraan yang sama
DEDUP_DIST_RATIO = 0.025    # "dekat" = jarak pusat kurang dari 2,5% lebar frame (~32 px pada 1280) DAN gate sama.
                            # (v4 memakai 77 px, terlalu jauh: dua mobil berbeda di gate bersebelahan ikut tergabung)
CONFIRM_Y_MIN = 250         # kendaraan baru boleh DIHITUNG bila titik tengahnya sudah di bawah garis y ini
                            # (bagian atas ROI, y 218-250, adalah area plang/struktur gerbang; semua mobil
                            #  yang terhitung di uji 4-6 November berada di y 289-306)
LOG_TAK_TERHITUNG = True    # catat kendaraan yang sempat terlacak tetapi tidak jadi dihitung (untuk diagnosis)

# ==========================
# FILTER FALSE POSITIVE
# ==========================
# Confidence minimal per kelas (Tabel 2.5).
MIN_CONF_PER_CLASS = {
    0: 0.30,
    1: 0.35,
    2: 0.50,
    3: 0.60,
    4: 0.60,
}

# Kotak yang luasnya lebih dari 6% luas frame dianggap bukan kendaraan (Tabel 2.5).
MAX_BOX_AREA_RATIO = 0.06

# Aliran terputus: berhenti bila gagal membaca bingkai berturut-turut sebanyak ini
# (dengan jeda 0,1 detik tiap percobaan, jadi 30 = sekitar 3 detik).
# Isi 1 kalau mau berhenti langsung pada kegagalan pertama.
GAGAL_BACA_MAKS = 30

# ==========================
# ZONA DETEKSI (area DEKAT gerbang tol)
# ==========================
ROI_X_MIN = 747
ROI_X_MAX = 1114
ROI_Y_MIN = 218
ROI_Y_MAX = 300

# ==========================
# PEMBAGIAN GATE/GARDU (berdasarkan posisi X, kiri ke kanan)
# ==========================
GATE_LANES = [
    ("Gate 1", 747, 819),
    ("Gate 2", 819, 889),
    ("Gate 3", 889, 940),
    ("Gate 4", 940, 992),
    ("Gate 5", 992, 1045),
    ("Gate 6", 1045, 1114),
]

CLASS_NAMES = {
    0: "Golongan I",
    1: "Golongan II",
    2: "Golongan III",
    3: "Golongan IV",
    4: "Golongan V"
}

# Tarif per golongan. Cek ulang ke pengelola tol (Golongan II dan III sama, pastikan benar).
TARIF_GOLONGAN = {
    "Golongan I": 17000,
    "Golongan II": 25500,
    "Golongan III": 25500,
    "Golongan IV": 33500,
    "Golongan V": 33500,
}


def get_gate(cx):
    for nama, xmin, xmax in GATE_LANES:
        if xmin <= cx < xmax:
            return nama
    return "Tidak diketahui"


def open_stream(url):
    return cv2.VideoCapture(url, cv2.CAP_FFMPEG)


# ==========================================================
# MODE KALIBRASI: klik di video, lihat koordinat di terminal
# ==========================================================
if MODE_KALIBRASI:

    JUMLAH_LAJUR = 6  # ganti sesuai jumlah lajur/gardu yang kelihatan di CCTV kamu

    INSTRUKSI = [
        "Klik titik KIRI-ATAS zona deteksi (dekat gerbang)",
        "Klik titik KANAN-BAWAH zona deteksi (dekat gerbang)",
    ]
    for i in range(JUMLAH_LAJUR + 1):
        INSTRUKSI.append(f"Klik garis pembatas lajur ke-{i+1} (dari kiri ke kanan)")

    hasil_klik = []

    def on_click(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and len(hasil_klik) < len(INSTRUKSI):
            hasil_klik.append((x, y))
            idx = len(hasil_klik) - 1
            print(f"[{idx+1}/{len(INSTRUKSI)}] \"{INSTRUKSI[idx]}\" -> x={x}, y={y}")

    cap = open_stream(VIDEO_URL)
    if not cap.isOpened():
        print("Gagal membuka CCTV untuk kalibrasi.")
        exit()

    success, frame = cap.read()
    if not success:
        print("Gagal membaca frame pertama.")
        exit()

    h, w = frame.shape[:2]
    print(f"Ukuran frame ASLI (dipakai kode): lebar={w}, tinggi={h}")
    print(f"Laju bingkai sumber menurut properti stream: {cap.get(cv2.CAP_PROP_FPS)}\n")
    print("ikuti instruksi di layar video, klik SATU PER SATU sesuai urutan.")
    print("(ESC kapan saja untuk berhenti & lihat ringkasan)\n")

    win = "KALIBRASI - ikuti instruksi di layar"
    cv2.namedWindow(win)
    cv2.setMouseCallback(win, on_click)

    while True:
        success, frame = cap.read()
        if not success:
            continue

        if len(hasil_klik) < len(INSTRUKSI):
            pesan = f"[{len(hasil_klik)+1}/{len(INSTRUKSI)}] {INSTRUKSI[len(hasil_klik)]}"
            warna = (0, 0, 255)
        else:
            pesan = "SELESAI! Tekan ESC untuk lihat ringkasan."
            warna = (0, 200, 0)

        cv2.rectangle(frame, (0, 0), (w, 40), (0, 0, 0), -1)
        cv2.putText(frame, pesan, (10, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.65, warna, 2)

        for i, (x, y) in enumerate(hasil_klik, start=1):
            cv2.circle(frame, (x, y), 5, (0, 0, 255), -1)
            cv2.putText(frame, str(i), (x + 8, y - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)

        cv2.imshow(win, frame)

        if cv2.waitKey(1) == 27:
            break

    cap.release()
    cv2.destroyAllWindows()

    print("\n===== RINGKASAN (sesuai urutan instruksi) =====")
    for i, (x, y) in enumerate(hasil_klik):
        label = INSTRUKSI[i] if i < len(INSTRUKSI) else "?"
        print(f"{label} -> x={x}, y={y}")

    print("\nKirim HASIL/screenshot ringkasan di atas, biar ROI_* dan GATE_LANES diisikan.")

    exit()


# ==========================================================
# MODE NORMAL: sistem deteksi & klasifikasi
# ==========================================================

# ==========================
# CATATAN SESI (dicatat di awal setiap sesi, sesuai proposal)
# ==========================
try:
    CUACA = input("Kondisi cuaca saat uji (misal: cerah / berawan / gerimis): ").strip() or "tidak dicatat"
    CATATAN = input("Catatan sesi (opsional, Enter untuk lewati): ").strip()
except EOFError:
    CUACA, CATATAN = "tidak dicatat", ""

# ==========================
# LOAD MODEL
# ==========================

model = YOLO(MODEL_PATH)

# Satu nama sesi dipakai terus agar file CSV/HTML yang sama diperbarui.
# Program TIDAK menyimpan video maupun gambar dari tayangan.
OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))
SESSION_TS = datetime.now().strftime("%Y%m%d_%H%M%S")
CSV_PATH = os.path.join(OUTPUT_DIR, f"hasil_klasifikasi_{SESSION_TS}.csv")
HTML_PATH = os.path.join(OUTPUT_DIR, f"hasil_klasifikasi_{SESSION_TS}.html")
last_report_time = time.time()
WAKTU_MULAI_DT = datetime.now()

# ==========================
# COUNTER & DATA HASIL
# ==========================

vehicle_count = {nama: 0 for nama in CLASS_NAMES.values()}
manual_count = {nama: 0 for nama in CLASS_NAMES.values()}
manual_log = []       # urutan tekanan tombol, untuk fitur batalkan (u)

track_data = {}
vehicle_records = []  # id, golongan, gate, waktu, tarif

# Info sumber tayangan (diisi dari bingkai pertama / properti stream)
sumber_resolusi = "belum terbaca"
sumber_fps = "belum terbaca"


def rp(n):
    return f"{n:,}".replace(",", ".")


# ==========================
# PENGUKURAN FPS DAN LATENSI
# ==========================
JEDA_MACET_DETIK = 1.0  # selisih antar-frame lebih dari ini dianggap aliran macet, bukan kecepatan model
macet_n = 0             # jumlah kejadian macet (dilaporkan, tidak masuk hitungan FPS)
WARMUP_FRAMES = 10      # frame awal dibuang (model masih "pemanasan")
frame_counter = 0       # jumlah frame yang sudah diproses
fps_n = 0               # jumlah frame yang dihitung untuk FPS
fps_sum_dt = 0.0        # total waktu (detik) dari frame yang dihitung
fps_min = None
fps_max = None
lat_n = 0               # jumlah frame yang dihitung untuk latensi
lat_sum_ms = 0.0        # total latensi ujung ke ujung (milidetik)
waktu_mulai = time.time()


def fps_rata_rata():
    """FPS rata-rata = jumlah frame / total waktu (bukan rata-rata angka per frame)."""
    return fps_n / fps_sum_dt if fps_sum_dt > 0 else 0.0


def latensi_rata_rata():
    """Latensi ujung ke ujung rata-rata (ms): dari bingkai dibaca sampai hasil tampil."""
    return lat_sum_ms / lat_n if lat_n > 0 else 0.0


def teks_fps(x):
    return f"{x:.2f}" if x is not None else "-"


def hitung_galat():
    """Galat penghitungan: program (P) dibanding manual (M), sesuai rumus 2.3.6."""
    baris = []
    for nama in CLASS_NAMES.values():
        p = vehicle_count[nama]
        m = manual_count[nama]
        e = abs(p - m)
        persen = (e / m * 100) if m > 0 else None
        akurasi = (1 - e / m) * 100 if m > 0 else None
        baris.append({"golongan": nama, "P": p, "M": m, "E": e, "persen": persen, "akurasi": akurasi})
    P = sum(r["P"] for r in baris)
    M = sum(r["M"] for r in baris)
    E_total = sum(r["E"] for r in baris)                       # persamaan (11)
    E_persen = (abs(P - M) / M * 100) if M > 0 else None       # persamaan (12)
    akurasi_total = (1 - abs(P - M) / M) * 100 if M > 0 else None
    return baris, {"P": P, "M": M, "E_total": E_total, "E_persen": E_persen, "akurasi": akurasi_total}


def teks_persen(x):
    return f"{x:.1f}" if x is not None else "-"


def info_sesi():
    """Pasangan (label, nilai) yang dicatat di CSV dan HTML."""
    sekarang = datetime.now()
    return [
        ("Tanggal Uji", WAKTU_MULAI_DT.strftime("%Y-%m-%d")),
        ("Waktu Mulai", WAKTU_MULAI_DT.strftime("%H:%M:%S")),
        ("Waktu Pembaruan Terakhir", sekarang.strftime("%H:%M:%S")),
        ("Durasi Uji (menit)", f"{(time.time() - waktu_mulai) / 60:.1f}"),
        ("Kondisi Cuaca", CUACA),
        ("Catatan Sesi", CATATAN if CATATAN else "-"),
        ("Resolusi Sumber (piksel)", sumber_resolusi),
        ("Laju Bingkai Sumber (properti stream)", sumber_fps),
        ("Model", os.path.relpath(MODEL_PATH, OUTPUT_DIR)),
        ("Tracker", TRACKER if TRACKER else "bawaan Ultralytics"),
        ("FPS Rata-rata", teks_fps(fps_rata_rata() if fps_n > 0 else None)),
        ("FPS Terendah", teks_fps(fps_min)),
        ("FPS Tertinggi", teks_fps(fps_max)),
        ("Latensi Ujung ke Ujung Rata-rata (ms)", f"{latensi_rata_rata():.1f}" if lat_n > 0 else "-"),
        ("Kejadian Aliran Macet (>1 detik)", macet_n),
        ("Total Kendaraan (program)", len(vehicle_records)),
    ]


def simpan_hasil_csv():
    """Simpan hasil ke CSV, satu folder dengan script ini."""
    KOLOM = 8

    def tulis(writer, *cells):
        writer.writerow(list(cells) + [""] * (KOLOM - len(cells)))

    filename = CSV_PATH
    galat_baris, galat_total = hitung_galat()

    with open(filename, mode="w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)

        tulis(writer, "LAPORAN HASIL KLASIFIKASI KENDARAAN TOL")
        for label, nilai in info_sesi():
            tulis(writer, label, nilai)
        if TAMPILKAN_TARIF:
            tulis(writer, "Total Pendapatan (Rp)", rp(sum(r["tarif"] for r in vehicle_records)))
        tulis(writer)

        tulis(writer, "REKAP PER GOLONGAN: PROGRAM DIBANDINGKAN HITUNGAN MANUAL")
        kepala = ["Golongan", "Program (P)", "Manual (M)", "Galat |P-M|", "Galat (%)", "Akurasi (%)"]
        if TAMPILKAN_TARIF:
            kepala += ["Tarif (Rp)", "Subtotal program (Rp)"]
        tulis(writer, *kepala)
        for r in galat_baris:
            baris = [r["golongan"], r["P"], r["M"], r["E"],
                     teks_persen(r["persen"]), teks_persen(r["akurasi"])]
            if TAMPILKAN_TARIF:
                tarif = TARIF_GOLONGAN.get(r["golongan"], 0)
                baris += [rp(tarif), rp(r["P"] * tarif)]
            tulis(writer, *baris)
        baris = ["Total", galat_total["P"], galat_total["M"], galat_total["E_total"],
                 teks_persen(galat_total["E_persen"]), teks_persen(galat_total["akurasi"])]
        if TAMPILKAN_TARIF:
            baris += ["", rp(sum(rr["tarif"] for rr in vehicle_records))]
        tulis(writer, *baris)
        tulis(writer, "Catatan: Galat total = jumlah galat per golongan; Galat (%) total = |P-M|/M x 100% pada jumlah keseluruhan.")
        tulis(writer)

        tulis(writer, "DETAIL PER KENDARAAN")
        if TAMPILKAN_TARIF:
            tulis(writer, "No", "ID", "Golongan", "Gate", "Waktu Terdeteksi", "Tarif (Rp)")
        else:
            tulis(writer, "No", "ID", "Golongan", "Gate", "Waktu Terdeteksi")
        for i, r in enumerate(vehicle_records, start=1):
            if TAMPILKAN_TARIF:
                tulis(writer, i, r["id"], r["golongan"], r["gate"], r["waktu"], rp(r["tarif"]))
            else:
                tulis(writer, i, r["id"], r["golongan"], r["gate"], r["waktu"])

    print(f"\nHasil CSV tersimpan di: {filename}")
    return filename


def simpan_hasil_html():
    """Simpan hasil ke HTML dengan tabel rapi, satu folder dengan script ini."""
    filename = HTML_PATH
    galat_baris, galat_total = hitung_galat()

    info_rows = ""
    for label, nilai in info_sesi():
        info_rows += f"<tr><td>{html.escape(str(label))}</td><td>{html.escape(str(nilai))}</td></tr>\n"

    kolom_rekap_tarif = "<th>Tarif (Rp)</th><th>Subtotal program (Rp)</th>" if TAMPILKAN_TARIF else ""
    rekap_rows = ""
    for r in galat_baris:
        sel = ""
        if TAMPILKAN_TARIF:
            tarif = TARIF_GOLONGAN.get(r["golongan"], 0)
            sel = f"<td>Rp {rp(tarif)}</td><td>Rp {rp(r['P'] * tarif)}</td>"
        rekap_rows += (
            f"<tr><td>{html.escape(r['golongan'])}</td><td>{r['P']}</td><td>{r['M']}</td>"
            f"<td>{r['E']}</td><td>{teks_persen(r['persen'])}</td><td>{teks_persen(r['akurasi'])}</td>{sel}</tr>\n"
        )
    sel_total = (f"<th></th><th>Rp {rp(sum(rr['tarif'] for rr in vehicle_records))}</th>"
                 if TAMPILKAN_TARIF else "")
    rekap_rows += (
        f"<tr><th>Total</th><th>{galat_total['P']}</th><th>{galat_total['M']}</th>"
        f"<th>{galat_total['E_total']}</th><th>{teks_persen(galat_total['E_persen'])}</th>"
        f"<th>{teks_persen(galat_total['akurasi'])}</th>{sel_total}</tr>\n"
    )

    kolom_tarif = "<th>Tarif (Rp)</th>" if TAMPILKAN_TARIF else ""
    detail_rows = ""
    for i, r in enumerate(vehicle_records, start=1):
        sel_tarif = f"<td>Rp {rp(r['tarif'])}</td>" if TAMPILKAN_TARIF else ""
        detail_rows += (
            f"<tr><td>{i}</td><td>{r['id']}</td><td>{html.escape(r['golongan'])}</td>"
            f"<td>{html.escape(r['gate'])}</td><td>{html.escape(r['waktu'])}</td>{sel_tarif}</tr>\n"
        )

    page = f"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="UTF-8">
<title>Hasil Klasifikasi Kendaraan Tol</title>
<style>
  body {{ font-family: Arial, Helvetica, sans-serif; margin: 30px; color: #1a1a1a; background: #f5f5f5; }}
  h1 {{ font-size: 20px; margin-bottom: 4px; }}
  .ringkasan {{ display: flex; gap: 16px; margin: 16px 0 24px; flex-wrap: wrap; }}
  .kotak {{ background: #ffffff; border: 1px solid #ddd; border-radius: 8px; padding: 12px 18px; min-width: 160px; }}
  .kotak .label {{ font-size: 12px; color: #777; }}
  .kotak .nilai {{ font-size: 20px; font-weight: bold; }}
  table {{ border-collapse: collapse; width: 100%; background: #fff; margin-bottom: 30px; }}
  th, td {{ border: 1px solid #ddd; padding: 8px 10px; font-size: 13px; text-align: left; }}
  th {{ background: #2563eb; color: white; }}
  tr:nth-child(even) {{ background: #f0f4ff; }}
  h2 {{ font-size: 16px; margin-top: 30px; }}
</style>
</head>
<body>
  <h1>Laporan Hasil Klasifikasi Kendaraan Tol</h1>

  <div class="ringkasan">
    <div class="kotak"><div class="label">Total Kendaraan (program)</div><div class="nilai">{len(vehicle_records)}</div></div>
    <div class="kotak"><div class="label">FPS Rata-rata</div><div class="nilai">{teks_fps(fps_rata_rata() if fps_n > 0 else None)}</div></div>
    <div class="kotak"><div class="label">Latensi Rata-rata (ms)</div><div class="nilai">{f"{latensi_rata_rata():.1f}" if lat_n > 0 else "-"}</div></div>
    <div class="kotak"><div class="label">Durasi Uji (menit)</div><div class="nilai">{(time.time() - waktu_mulai) / 60:.1f}</div></div>
  </div>

  <h2>Informasi Sesi</h2>
  <table>
    <tr><th>Keterangan</th><th>Nilai</th></tr>
    {info_rows}
  </table>

  <h2>Rekap per Golongan: Program vs Manual</h2>
  <table>
    <tr><th>Golongan</th><th>Program (P)</th><th>Manual (M)</th><th>Galat |P-M|</th><th>Galat (%)</th><th>Akurasi (%)</th>{kolom_rekap_tarif}</tr>
    {rekap_rows}
  </table>

  <h2>Detail per Kendaraan</h2>
  <table>
    <tr><th>No</th><th>ID</th><th>Golongan</th><th>Gate</th><th>Waktu Terdeteksi</th>{kolom_tarif}</tr>
    {detail_rows}
  </table>
</body>
</html>
"""

    with open(filename, "w", encoding="utf-8") as f:
        f.write(page)

    print(f"Hasil HTML tersimpan di: {filename}")
    return filename


def cetak_ringkasan_berkala():
    """Tampilkan kondisi hitungan saat ini di terminal."""
    print("\n===== PEMBARUAN HASIL REAL-TIME =====")
    for nama in CLASS_NAMES.values():
        print(f"{nama}: program {vehicle_count[nama]} | manual {manual_count[nama]}")
    print(f"Total kendaraan terhitung (program): {len(vehicle_records)}")
    if TAMPILKAN_TARIF:
        print(f"Estimasi pendapatan: Rp {rp(sum(r['tarif'] for r in vehicle_records))}")
    print(f"FPS rata-rata pemrosesan: {fps_rata_rata():.2f}")
    if lat_n > 0:
        print(f"Latensi ujung ke ujung rata-rata: {latensi_rata_rata():.1f} ms")
    print(f"Durasi sesi: {(time.time() - waktu_mulai) / 60:.1f} menit")


cap = open_stream(VIDEO_URL)

if not cap.isOpened():
    print("Gagal membuka CCTV. Cek: URL benar? Koneksi internet stabil?")
    print("Coba tes dulu URL-nya pakai VLC atau: ffprobe <url>")
    exit()

# Laju bingkai sumber dari properti stream (pada HLS sering tidak terbaca / tidak akurat).
try:
    _fps_prop = cap.get(cv2.CAP_PROP_FPS)
    if _fps_prop and 0 < _fps_prop <= 120:
        sumber_fps = f"{_fps_prop:.2f}"
    else:
        sumber_fps = "tidak terbaca (cek dengan ffprobe)"
except Exception:
    pass

prev_time = time.time()
gagal_berturut = 0

try:
    while True:

        success, frame = cap.read()

        if not success:
            gagal_berturut += 1
            if gagal_berturut >= GAGAL_BACA_MAKS:
                print("Aliran CCTV terputus. Program dihentikan; ulangi sesi pengujian dari awal.")
                break
            time.sleep(0.1)
            continue

        gagal_berturut = 0
        t_baca = time.time()   # titik awal latensi ujung ke ujung

        if sumber_resolusi == "belum terbaca":
            sumber_resolusi = f"{frame.shape[1]} x {frame.shape[0]}"
            print(f"Resolusi sumber: {sumber_resolusi} | Laju bingkai sumber: {sumber_fps}")

        # ======================
        # DETEKSI + TRACKING
        # ======================

        kwargs_track = dict(persist=True, conf=CONFIDENCE, verbose=False)
        if TRACKER:
            kwargs_track["tracker"] = TRACKER
        results = model.track(frame, **kwargs_track)

        current_time = time.time()
        fps = 1 / (current_time - prev_time) if current_time != prev_time else 0.0
        dt = current_time - prev_time
        prev_time = current_time

        frame_counter += 1
        if frame_counter > WARMUP_FRAMES and dt > JEDA_MACET_DETIK:
            macet_n += 1
            print(f"[MACET] jeda {dt:.1f} detik antar-frame (aliran tersendat); tidak dihitung ke FPS")
        elif frame_counter > WARMUP_FRAMES and dt > 0:
            fps_n += 1
            fps_sum_dt += dt
            fps_min = fps if fps_min is None else min(fps_min, fps)
            fps_max = fps if fps_max is None else max(fps_max, fps)

        h, w = frame.shape[:2]
        min_move_px = w * MIN_MOVE_RATIO

        id_aktif = set()
        if results[0].boxes is not None and results[0].boxes.id is not None:
            id_aktif = {int(i) for i in results[0].boxes.id}

        if results[0].boxes is not None:

            for box in results[0].boxes:

                cls = int(box.cls[0])
                conf = float(box.conf[0])
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                cx, cy = (x1 + x2) / 2, (y1 + y2) / 2

                in_roi = (ROI_X_MIN <= cx <= ROI_X_MAX) and (ROI_Y_MIN <= cy <= ROI_Y_MAX)

                # ----------------------
                # FILTER FALSE POSITIVE
                # ----------------------
                alasan_tolak = None
                if conf < MIN_CONF_PER_CLASS.get(cls, CONFIDENCE):
                    alasan_tolak = "conf rendah"
                elif ((x2 - x1) * (y2 - y1)) > (w * h * MAX_BOX_AREA_RATIO):
                    alasan_tolak = "terlalu besar"
                elif (y2 - y1) > MAX_ASPECT_HW * (x2 - x1):
                    alasan_tolak = "terlalu tinggi"

                if alasan_tolak is not None:
                    if MODE_DEBUG:
                        cv2.rectangle(frame, (x1, y1), (x2, y2), (150, 150, 150), 1)
                        cv2.putText(
                            frame, f"X c{cls} {conf:.2f} {alasan_tolak}", (x1, y2 + 14),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (150, 150, 150), 1
                        )
                    continue

                if MODE_DEBUG:
                    tid_txt = "-" if box.id is None else str(int(box.id[0]))
                    f_cnt = 0
                    if box.id is not None:
                        info = track_data.get(int(box.id[0]))
                        f_cnt = info["frames"] if info else 0
                    warna_dbg = (255, 0, 255) if in_roi else (0, 255, 255)
                    cv2.rectangle(frame, (x1, y1), (x2, y2), warna_dbg, 1)
                    cv2.putText(
                        frame, f"id{tid_txt} c{cls} {conf:.2f} f{f_cnt}", (x1, y2 + 14),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, warna_dbg, 1
                    )

                # Tracker belum kasih ID -> belum bisa dilacak
                if box.id is None:
                    continue

                track_id = int(box.id[0])

                # Belum pernah dilacak & belum masuk zona dekat gerbang -> abaikan dulu
                if track_id not in track_data:
                    if not in_roi:
                        continue
                    track_data[track_id] = {
                        "start": (cx, cy),
                        "max_move": 0.0,
                        "last": (cx, cy),
                        "last_t": time.time(),
                        "frames": 0,
                        "votes": Counter(),
                        "label": None,
                        "gate": None,
                    }

                data = track_data[track_id]
                data["frames"] += 1
                data["votes"][cls] += conf      # suara dibobot confidence (bukan sekadar jumlah)
                data["last"] = (cx, cy)
                data["last_t"] = time.time()
                moved = ((cx - data["start"][0]) ** 2 + (cy - data["start"][1]) ** 2) ** 0.5
                data["max_move"] = max(data["max_move"], moved)
                data["wh"] = (x2 - x1, y2 - y1)
                data["conf"] = conf

                if data["label"] is None:
                    if (data["frames"] >= MIN_FRAMES_TO_CONFIRM and data["max_move"] >= min_move_px and cy >= CONFIRM_Y_MIN):
                        best_cls = data["votes"].most_common(1)[0][0]
                        if best_cls in CLASS_NAMES:
                            label = CLASS_NAMES[best_cls]
                            gate = get_gate(cx)
                            # Cek: apakah ini kendaraan lama yang ID-nya berganti?
                            sekarang_t = time.time()
                            duplikat = None
                            for oid, od in track_data.items():
                                if oid == track_id or od["label"] is None:
                                    continue
                                if oid in id_aktif:
                                    continue          # ID lama masih terlihat -> memang kendaraan lain
                                if sekarang_t - od["last_t"] > DEDUP_SECONDS:
                                    continue
                                jarak = ((cx - od["last"][0]) ** 2 + (cy - od["last"][1]) ** 2) ** 0.5
                                if jarak <= w * DEDUP_DIST_RATIO and od["gate"] == gate:
                                    duplikat = oid
                                    break
                            if duplikat is not None:
                                data["label"] = track_data[duplikat]["label"]
                                data["gate"] = track_data[duplikat]["gate"]
                                print(f"[GABUNG] id{track_id} dianggap sama dengan id{duplikat} (tidak dihitung ulang)")
                                continue
                            print(f"[HITUNG] id{track_id} {label} conf={conf:.2f} kotak={x2-x1}x{y2-y1} "
                                  f"pusat=({int(cx)},{int(cy)}) geser={data['max_move']:.0f}px frame={data['frames']} {gate} "
                                  f"suara={ {CLASS_NAMES[k][-3:].strip(): round(v,1) for k, v in data['votes'].items()} }")
                            data["label"] = label
                            data["gate"] = gate
                            vehicle_count[label] += 1
                            vehicle_records.append({
                                "id": track_id,
                                "golongan": label,
                                "gate": gate,
                                "waktu": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                "tarif": TARIF_GOLONGAN.get(label, 0),
                            })

                if data["label"] is not None:
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                    cv2.putText(
                        frame, f"{data['label']} | {data['gate']}", (x1, y1 - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2
                    )

        # ======================
        # DIAGNOSIS: lacak yang hilang tanpa pernah dihitung
        # ======================
        if LOG_TAK_TERHITUNG:
            t_now = time.time()
            for oid, od in track_data.items():
                if od["label"] is None and not od.get("dilaporkan") and oid not in id_aktif \
                        and t_now - od["last_t"] > 1.0:
                    od["dilaporkan"] = True
                    if od["frames"] >= 2:
                        print(f"[TAK-TERHITUNG] id{oid} frame={od['frames']} geser={od['max_move']:.0f}px "
                              f"kotak={od['wh'][0]}x{od['wh'][1]} mulai=({int(od['start'][0])},{int(od['start'][1])}) akhir=({int(od['last'][0])},{int(od['last'][1])}) "
                              f"suara={ {CLASS_NAMES[k][-3:].strip(): round(v,1) for k, v in od['votes'].items()} }")

        # ======================
        # GAMBAR ZONA DETEKSI (referensi visual)
        # ======================

        cv2.rectangle(frame, (ROI_X_MIN, ROI_Y_MIN), (ROI_X_MAX, ROI_Y_MAX), (0, 165, 255), 2)
        cv2.putText(
            frame, "ZONA DETEKSI (dekat gerbang)", (ROI_X_MIN + 5, ROI_Y_MIN - 8),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 165, 255), 2
        )

        # ======================
        # PANEL COUNTER
        # ======================

        y = 75   # di bawah banner waktu CCTV

        cv2.putText(
            frame, f"FPS : {fps:.2f}  (rata-rata {fps_rata_rata():.2f})", (10, y),
            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2
        )

        y += 35

        for key_, value in vehicle_count.items():
            if MANUAL_KEYS_AKTIF:
                teks = f"{key_}: {value}  (manual {manual_count[key_]})"
            else:
                teks = f"{key_}: {value}"
            cv2.putText(
                frame, teks, (10, y),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2
            )
            y += 35

        # ======================
        # LAPORAN BERKALA (tanpa menyimpan video/gambar)
        # ======================
        now = time.time()
        if (now - last_report_time) >= REPORT_INTERVAL_SECONDS:
            cetak_ringkasan_berkala()
            simpan_hasil_csv()
            simpan_hasil_html()
            last_report_time = now

        cv2.imshow("Sistem Klasifikasi Golongan Kendaraan Tol", frame)

        key = cv2.waitKey(1) & 0xFF

        # Latensi ujung ke ujung: dari bingkai dibaca sampai hasil tampil di layar
        if frame_counter > WARMUP_FRAMES:
            lat_n += 1
            lat_sum_ms += (time.time() - t_baca) * 1000

        if key == 27:
            print("Stop ditekan (ESC). Menghentikan uji...")
            break

        if MANUAL_KEYS_AKTIF:
            if ord("1") <= key <= ord("5"):
                nama = CLASS_NAMES[key - ord("1")]
                manual_count[nama] += 1
                manual_log.append(nama)
            elif key == ord("u") and manual_log:
                nama = manual_log.pop()
                manual_count[nama] -= 1

finally:
    cap.release()
    cv2.destroyAllWindows()

    print("\n===== HASIL (program vs manual) =====")
    galat_baris, galat_total = hitung_galat()
    for r in galat_baris:
        print(f"{r['golongan']}: program {r['P']} | manual {r['M']} | galat {r['E']} | akurasi {teks_persen(r['akurasi'])}%")
    print(f"TOTAL: program {galat_total['P']} | manual {galat_total['M']} | "
          f"galat total {galat_total['E_total']} | galat {teks_persen(galat_total['E_persen'])}% | "
          f"akurasi {teks_persen(galat_total['akurasi'])}%")

    if TAMPILKAN_TARIF:
        print(f"Estimasi pendapatan (program): Rp {rp(sum(r['tarif'] for r in vehicle_records))}")

    print("\n===== KECEPATAN =====")
    if fps_n > 0:
        print(f"FPS rata-rata : {fps_rata_rata():.2f}")
        print(f"FPS terendah  : {fps_min:.2f}")
        print(f"FPS tertinggi : {fps_max:.2f}")
        print(f"Latensi ujung ke ujung rata-rata: {latensi_rata_rata():.1f} ms")
        print(f"Frame dihitung: {fps_n} ({WARMUP_FRAMES} frame awal dibuang)")
        print(f"Kejadian aliran macet (>1 detik, tidak dihitung ke FPS): {macet_n}")
        print(f"Durasi uji    : {(time.time() - waktu_mulai) / 60:.1f} menit")
    else:
        print("Belum cukup frame untuk menghitung FPS.")

    print(f"Cuaca: {CUACA} | Resolusi sumber: {sumber_resolusi} | Laju bingkai sumber: {sumber_fps}")

    simpan_hasil_csv()
    simpan_hasil_html()