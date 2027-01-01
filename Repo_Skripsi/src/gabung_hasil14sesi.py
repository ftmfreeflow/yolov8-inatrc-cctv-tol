import csv
import glob
import html
import json
import os
import sys
from datetime import datetime

# Menggabungkan semua sesi uji (hasil_klasifikasi_*.csv) menjadi satu ringkasan.
#
# Secara bawaan HANYA sesi yang kolom "Catatan Sesi"-nya memuat kata
# "penelitian skripsi" yang ikut dihitung. 
#
# Cara pakai (taruh file ini di folder yang sama dengan file CSV):
#   python gabung_hasil.py
#   python gabung_hasil.py "D:\folder\hasil"            -> folder lain
#   python gabung_hasil.py --semua                      -> ikutkan semua sesi
#   python gabung_hasil.py --dari 2026-11-09            -> hanya sesi mulai tanggal itu
# Opsi boleh digabung, misalnya: python gabung_hasil.py --dari 2026-11-09 "D:\folder\hasil"

args = sys.argv[1:]
SEMUA = "--semua" in args
DARI = None
if "--dari" in args:
    DARI = args[args.index("--dari") + 1]
sisa = [a for i, a in enumerate(args)
        if not a.startswith("--") and not (i > 0 and args[i - 1] == "--dari")]
FOLDER = sisa[0] if sisa else os.path.dirname(os.path.abspath(__file__))
KATA_KUNCI = "penelitian skripsi"
GOLONGAN = ["Golongan I", "Golongan II", "Golongan III", "Golongan IV", "Golongan V"]


def angka(teks):
    """'17.000' -> 17000 ; '12.5' -> 12.5 ; '-' -> None"""
    teks = str(teks).strip()
    if teks in ("", "-"):
        return None
    if teks.count(".") >= 1 and all(len(p) == 3 for p in teks.split(".")[1:]) and teks.split(".")[0].isdigit():
        teks = teks.replace(".", "")
    try:
        return float(teks)
    except ValueError:
        return None


def baca_sesi(path):
    info, rekap, detail = {}, {}, []
    bagian = "info"
    with open(path, encoding="utf-8-sig", newline="") as f:
        for baris in csv.reader(f):
            if not baris or not any(c.strip() for c in baris):
                if bagian == "info":
                    bagian = "tunggu"
                continue
            kunci = baris[0].strip()
            if kunci.startswith("REKAP PER GOLONGAN"):
                bagian = "rekap_kepala"
                continue
            if kunci.startswith("DETAIL PER KENDARAAN"):
                bagian = "detail_kepala"
                continue
            if bagian == "detail_kepala":
                bagian = "detail"
                continue
            if bagian == "detail":
                if kunci.isdigit():
                    detail.append([c.strip() for c in baris])
                continue
            if bagian == "info":
                if len(baris) > 1:
                    info[kunci] = baris[1].strip()
            elif bagian == "rekap_kepala":
                bagian = "rekap"
            elif bagian == "rekap":
                if kunci in GOLONGAN or kunci == "Total":
                    rekap[kunci] = (angka(baris[1]), angka(baris[2]))
    return info, rekap, detail


files = sorted(glob.glob(os.path.join(FOLDER, "hasil_klasifikasi_*.csv")))
if not files:
    print("Tidak ada file hasil_klasifikasi_*.csv di folder:", FOLDER)
    sys.exit()

sesi, dikeluarkan = [], []
for p in files:
    info, rekap, detail = baca_sesi(p)
    catatan = info.get("Catatan Sesi", "-")
    tanggal = info.get("Tanggal Uji", "-")
    alasan = None
    if not SEMUA:
        if KATA_KUNCI not in catatan.lower():
            alasan = f"catatan sesi: \"{catatan}\" (bukan penelitian skripsi)"
    if DARI and tanggal != "-" and tanggal < DARI:
        alasan = f"tanggal {tanggal} sebelum {DARI}"
    if alasan:
        dikeluarkan.append((os.path.basename(p), alasan))
        continue
    P = int(rekap.get("Total", (0, 0))[0] or 0)
    M = int(rekap.get("Total", (0, 0))[1] or 0)
    sesi.append({
        "file": os.path.basename(p),
        "tanggal": tanggal,
        "mulai": info.get("Waktu Mulai", "-"),
        "durasi": angka(info.get("Durasi Uji (menit)")) or 0.0,
        "cuaca": info.get("Kondisi Cuaca", "-"),
        "catatan": catatan,
        "fps": angka(info.get("FPS Rata-rata")),
        "fps_min": angka(info.get("FPS Terendah")),
        "fps_max": angka(info.get("FPS Tertinggi")),
        "lat": angka(info.get("Latensi Ujung ke Ujung Rata-rata (ms)")),
        "macet": int(angka(info.get("Kejadian Aliran Macet (>1 detik)")) or 0),
        "rekap": rekap,
        "detail": detail,
        "info": info,
        "P": P,
        "M": M,
        "pendapatan": angka(info.get("Total Pendapatan (Rp)")) or 0,
    })

if dikeluarkan:
    print("\n===== DIKELUARKAN (tidak ikut dihitung) =====")
    for nama, alasan in dikeluarkan:
        print(f"  - {nama}: {alasan}")

if not sesi:
    print("\nTidak ada sesi yang memenuhi syarat. Pastikan kolom Catatan Sesi berisi "
          "'penelitian skripsi', atau jalankan dengan --semua.")
    sys.exit()

valid = [s for s in sesi if s["M"] > 0]
tanpa_manual = [s for s in sesi if s["M"] == 0]


def akurasi(P, M):
    return (1 - abs(P - M) / M) * 100 if M > 0 else None


def fmt(x, d=1):
    return f"{x:.{d}f}" if x is not None else "-"


# ---- Ringkasan per sesi
print(f"\nJumlah sesi: {len(sesi)} (dengan hitungan manual: {len(valid)})")
print("\n===== PER SESI =====")
print(f"{'No':<3} {'Tanggal':<11} {'Mulai':<9} {'Menit':>6} {'Cuaca':<12} {'FPS':>6} {'P':>4} {'M':>4} {'Akurasi%':>9} {'Macet':>6}")
for i, s in enumerate(sesi, 1):
    print(f"{i:<3} {s['tanggal']:<11} {s['mulai']:<9} {s['durasi']:>6.1f} {s['cuaca'][:12]:<12} "
          f"{fmt(s['fps'], 2):>6} {s['P']:>4} {s['M']:>4} {fmt(akurasi(s['P'], s['M'])):>9} {s['macet']:>6}")

# ---- Per sesi per golongan (P/M)
print("\n===== PER SESI PER GOLONGAN (Program/Manual) =====")
print(f"{'No':<3} {'Tanggal':<11} " + " ".join(f"{g.replace('Golongan ', 'Gol '):>9}" for g in GOLONGAN))
for i, s in enumerate(sesi, 1):
    sel = []
    for g in GOLONGAN:
        p, m = s["rekap"].get(g, (0, 0))
        sel.append(f"{int(p or 0)}/{int(m or 0)}".rjust(9))
    print(f"{i:<3} {s['tanggal']:<11} " + " ".join(sel))

# ---- Gabungan per golongan (hanya sesi yang punya hitungan manual)
gab = {g: [0, 0] for g in GOLONGAN}
for s in valid:
    for g in GOLONGAN:
        p, m = s["rekap"].get(g, (0, 0))
        gab[g][0] += int(p or 0)
        gab[g][1] += int(m or 0)

print("\n===== GABUNGAN SEMUA SESI (yang ada hitungan manual) =====")
print(f"{'Golongan':<14} {'P':>5} {'M':>5} {'Galat':>6} {'Galat%':>7} {'Akurasi%':>9}")
tP = tM = tE = 0
for g in GOLONGAN:
    P, M = gab[g]
    E = abs(P - M)
    tP, tM, tE = tP + P, tM + M, tE + E
    persen = E / M * 100 if M > 0 else None
    print(f"{g:<14} {P:>5} {M:>5} {E:>6} {fmt(persen):>7} {fmt(akurasi(P, M)):>9}")
persen_t = tE / tM * 100 if tM > 0 else None
akur_t = 100 - persen_t if persen_t is not None else None
print(f"{'TOTAL':<14} {tP:>5} {tM:>5} {tE:>6} {fmt(persen_t):>7} {fmt(akur_t):>9}")
print("Catatan: baris TOTAL memakai galat total = jumlah galat per golongan (selisih antar golongan tidak saling menghapus).")
print(f"Akurasi menurut jumlah keseluruhan saja, |P-M|/M (Persamaan 12): {fmt(akurasi(tP, tM))}%")

# ---- Kecepatan gabungan
total_menit = sum(s["durasi"] for s in sesi)
fps_ada = [s for s in sesi if s["fps"] is not None and s["durasi"] > 0]
fps_gab = sum(s["fps"] * s["durasi"] for s in fps_ada) / sum(s["durasi"] for s in fps_ada) if fps_ada else None
lat_ada = [s for s in sesi if s["lat"] is not None and s["durasi"] > 0]
lat_gab = sum(s["lat"] * s["durasi"] for s in lat_ada) / sum(s["durasi"] for s in lat_ada) if lat_ada else None
fmin = min([s["fps_min"] for s in sesi if s["fps_min"] is not None], default=None)
fmax = max([s["fps_max"] for s in sesi if s["fps_max"] is not None], default=None)
macet_total = sum(s["macet"] for s in sesi)
print("\n===== KECEPATAN (semua sesi) =====")
print(f"Total durasi uji   : {total_menit:.1f} menit ({total_menit / 60:.2f} jam)")
print(f"FPS rata-rata      : {fmt(fps_gab, 2)} (dibobot durasi tiap sesi)")
print(f"FPS terendah       : {fmt(fmin, 2)}")
print(f"FPS tertinggi      : {fmt(fmax, 2)}")
print(f"Latensi rata-rata  : {fmt(lat_gab)} ms (dibobot durasi)")
print(f"Kejadian aliran macet (>1 detik): {macet_total}")
print(f"Total pendapatan (program): Rp {int(sum(s['pendapatan'] for s in sesi)):,}".replace(",", "."))

if tanpa_manual:
    print("\nPERHATIAN: sesi berikut tidak punya hitungan manual, tidak dihitung di galat gabungan:")
    for s in tanpa_manual:
        print("  -", s["file"])

# ---- Simpan ke CSV
keluar = os.path.join(FOLDER, "ringkasan_semua_sesi.csv")
with open(keluar, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["RINGKASAN SEMUA SESI PENELITIAN SKRIPSI" if not SEMUA else "RINGKASAN SEMUA SESI (TERMASUK UJI COBA)"])
    w.writerow(["Jumlah sesi", len(sesi)])
    w.writerow(["Total durasi (menit)", f"{total_menit:.1f}"])
    w.writerow(["FPS rata-rata (dibobot durasi)", fmt(fps_gab, 2)])
    w.writerow(["FPS terendah", fmt(fmin, 2)])
    w.writerow(["FPS tertinggi", fmt(fmax, 2)])
    w.writerow(["Latensi rata-rata (ms)", fmt(lat_gab)])
    w.writerow(["Kejadian aliran macet (>1 detik)", macet_total])
    w.writerow([])
    w.writerow(["PER SESI"])
    w.writerow(["No", "Tanggal", "Mulai", "Durasi (menit)", "Cuaca", "FPS rata-rata", "Program (P)", "Manual (M)",
                "Akurasi (%)", "Aliran macet", "Berkas"])
    for i, s in enumerate(sesi, 1):
        w.writerow([i, s["tanggal"], s["mulai"], f"{s['durasi']:.1f}", s["cuaca"], fmt(s["fps"], 2),
                    s["P"], s["M"], fmt(akurasi(s["P"], s["M"])), s["macet"], s["file"]])
    w.writerow([])
    w.writerow(["PER SESI PER GOLONGAN (Program / Manual)"])
    w.writerow(["No", "Tanggal"] + GOLONGAN)
    for i, s in enumerate(sesi, 1):
        w.writerow([i, s["tanggal"]] + [f"{int(s['rekap'].get(g, (0, 0))[0] or 0)}/{int(s['rekap'].get(g, (0, 0))[1] or 0)}"
                                        for g in GOLONGAN])
    w.writerow([])
    w.writerow(["GABUNGAN PER GOLONGAN (sesi dengan hitungan manual)"])
    w.writerow(["Golongan", "Program (P)", "Manual (M)", "Galat |P-M|", "Galat (%)", "Akurasi (%)"])
    for g in GOLONGAN:
        P, M = gab[g]
        w.writerow([g, P, M, abs(P - M), fmt(abs(P - M) / M * 100 if M > 0 else None), fmt(akurasi(P, M))])
    w.writerow(["Total (galat total = jumlah galat per golongan)", tP, tM, tE, fmt(persen_t), fmt(akur_t)])
    w.writerow(["Akurasi menurut jumlah keseluruhan saja (Persamaan 12)", "", "", "", "", fmt(akurasi(tP, tM))])
    if dikeluarkan:
        w.writerow([])
        w.writerow(["DIKELUARKAN (tidak dihitung)"])
        for nama, alasan in dikeluarkan:
            w.writerow([nama, alasan])

print(f"\nRingkasan tersimpan di: {keluar}")


# =====================================================================
# LAPORAN HTML (visual, bisa diunduh)
# =====================================================================
WARNA_P, WARNA_M, WARNA_A = "#2563eb", "#f59e0b", "#16a34a"


def skala_bagus(maks):
    if maks <= 0:
        return 1
    import math
    p = 10 ** math.floor(math.log10(maks))
    for k in (1, 2, 2.5, 5, 10):
        if maks <= k * p:
            return k * p
    return 10 * p


def svg_batang(id_, judul, kategori, deret, sumbu_y="Jumlah kendaraan", maks=None):
    """Grafik batang berkelompok. deret = [(nama, [nilai...], warna), ...]"""
    W, H = 760, 340
    kiri, kanan, atas, bawah = 60, 20, 50, 70
    pw, ph = W - kiri - kanan, H - atas - bawah
    semua = [v for _, vals, _ in deret for v in vals if v is not None]
    top = maks or skala_bagus(max(semua) if semua else 1)
    out = [f'<svg id="{id_}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" '
           f'font-family="Arial, Helvetica, sans-serif">',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
           f'<text x="{W / 2}" y="24" text-anchor="middle" font-size="15" font-weight="bold" fill="#111">{html.escape(judul)}</text>']
    for i in range(6):
        v = top * i / 5
        y = atas + ph - ph * i / 5
        out.append(f'<line x1="{kiri}" x2="{W - kanan}" y1="{y:.1f}" y2="{y:.1f}" stroke="#e5e7eb"/>')
        out.append(f'<text x="{kiri - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="11" fill="#555">{v:g}</text>')
    out.append(f'<text x="14" y="{atas + ph / 2}" font-size="11" fill="#555" transform="rotate(-90 14 {atas + ph / 2})" text-anchor="middle">{html.escape(sumbu_y)}</text>')
    n = max(len(kategori), 1)
    lebar_grup = pw / n
    lebar_bar = min(34, lebar_grup * 0.8 / max(len(deret), 1))
    for gi, kat in enumerate(kategori):
        x0 = kiri + gi * lebar_grup + (lebar_grup - lebar_bar * len(deret)) / 2
        for si, (nama, vals, warna) in enumerate(deret):
            v = vals[gi]
            if v is None:
                continue
            h = ph * v / top if top else 0
            x = x0 + si * lebar_bar
            out.append(f'<rect x="{x:.1f}" y="{atas + ph - h:.1f}" width="{lebar_bar - 2:.1f}" height="{h:.1f}" fill="{warna}"/>')
            out.append(f'<text x="{x + (lebar_bar - 2) / 2:.1f}" y="{atas + ph - h - 4:.1f}" text-anchor="middle" font-size="10" fill="#111">{v:g}</text>')
        out.append(f'<text x="{kiri + gi * lebar_grup + lebar_grup / 2:.1f}" y="{atas + ph + 16}" text-anchor="middle" font-size="11" fill="#333">{html.escape(str(kat))}</text>')
    out.append(f'<line x1="{kiri}" x2="{W - kanan}" y1="{atas + ph}" y2="{atas + ph}" stroke="#888"/>')
    lx = kiri
    for nama, _, warna in deret:
        out.append(f'<rect x="{lx}" y="{H - 24}" width="12" height="12" fill="{warna}"/>')
        out.append(f'<text x="{lx + 18}" y="{H - 14}" font-size="12" fill="#333">{html.escape(nama)}</text>')
        lx += 30 + 7 * len(nama)
    out.append("</svg>")
    return "".join(out)


def svg_garis(id_, judul, kategori, nilai, sumbu_y, warna=WARNA_A, maks=None, satuan=""):
    W, H = 760, 320
    kiri, kanan, atas, bawah = 60, 24, 50, 54
    pw, ph = W - kiri - kanan, H - atas - bawah
    ada = [v for v in nilai if v is not None]
    top = maks or skala_bagus(max(ada) if ada else 1)
    out = [f'<svg id="{id_}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" '
           f'font-family="Arial, Helvetica, sans-serif">',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
           f'<text x="{W / 2}" y="24" text-anchor="middle" font-size="15" font-weight="bold" fill="#111">{html.escape(judul)}</text>']
    for i in range(6):
        v = top * i / 5
        y = atas + ph - ph * i / 5
        out.append(f'<line x1="{kiri}" x2="{W - kanan}" y1="{y:.1f}" y2="{y:.1f}" stroke="#e5e7eb"/>')
        out.append(f'<text x="{kiri - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="11" fill="#555">{v:g}</text>')
    out.append(f'<text x="14" y="{atas + ph / 2}" font-size="11" fill="#555" transform="rotate(-90 14 {atas + ph / 2})" text-anchor="middle">{html.escape(sumbu_y)}</text>')
    n = len(kategori)
    langkah = pw / max(n - 1, 1) if n > 1 else 0
    titik = []
    for i, (kat, v) in enumerate(zip(kategori, nilai)):
        x = kiri + (i * langkah if n > 1 else pw / 2)
        out.append(f'<text x="{x:.1f}" y="{atas + ph + 16}" text-anchor="middle" font-size="11" fill="#333">{html.escape(str(kat))}</text>')
        if v is not None:
            y = atas + ph - ph * v / top
            titik.append((x, y, v))
    if len(titik) > 1:
        out.append('<polyline fill="none" stroke="%s" stroke-width="2.5" points="%s"/>' % (warna, " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in titik)))
    for x, y, v in titik:
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{warna}"/>')
        out.append(f'<text x="{x:.1f}" y="{y - 9:.1f}" text-anchor="middle" font-size="10" fill="#111">{v:g}{satuan}</text>')
    out.append(f'<line x1="{kiri}" x2="{W - kanan}" y1="{atas + ph}" y2="{atas + ph}" stroke="#888"/>')
    out.append("</svg>")
    return "".join(out)


def tabel_html(kepala, baris, kelas=""):
    t = f'<table class="{kelas}"><thead><tr>' + "".join(f"<th>{html.escape(str(k))}</th>" for k in kepala) + "</tr></thead><tbody>"
    for b in baris:
        t += "<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in b) + "</tr>"
    return t + "</tbody></table>"


def buat_html():
    labels = [f"Sesi {i}" for i in range(1, len(sesi) + 1)]
    akur_sesi = [round(akurasi(s["P"], s["M"]), 1) if s["M"] > 0 else None for s in sesi]
    fps_sesi = [round(s["fps"], 2) if s["fps"] is not None else None for s in sesi]
    g_pendek = [g.replace("Golongan ", "Gol ") for g in GOLONGAN]
    ch1 = svg_batang("g1", "Jumlah kendaraan per sesi: program vs manual", labels,
                     [("Program (P)", [s["P"] for s in sesi], WARNA_P), ("Manual (M)", [s["M"] for s in sesi], WARNA_M)])
    ch2 = svg_batang("g2", "Jumlah kendaraan per golongan (semua sesi): program vs manual", g_pendek,
                     [("Program (P)", [gab[g][0] for g in GOLONGAN], WARNA_P), ("Manual (M)", [gab[g][1] for g in GOLONGAN], WARNA_M)])
    ch3 = svg_batang("g3", "Galat absolut |P-M| per golongan (semua sesi)", g_pendek,
                     [("Galat |P-M|", [abs(gab[g][0] - gab[g][1]) for g in GOLONGAN], "#dc2626")], sumbu_y="Galat (kendaraan)")
    ch4 = svg_garis("g4", "Akurasi penghitungan per sesi (%)", labels, akur_sesi, "Akurasi (%)", WARNA_A, maks=100, satuan="%")
    ch5 = svg_garis("g5", "FPS rata-rata per sesi", labels, fps_sesi, "FPS", WARNA_P)
    ch6 = svg_batang("g6", "Kejadian aliran macet (>1 detik) per sesi", labels,
                     [("Kejadian macet", [s["macet"] for s in sesi], "#7c3aed")], sumbu_y="Kejadian")

    tab_sesi = tabel_html(
        ["No", "Tanggal", "Mulai", "Durasi (menit)", "Cuaca", "Catatan", "FPS rata-rata", "Program (P)", "Manual (M)", "Akurasi (%)", "Macet"],
        [[i, s["tanggal"], s["mulai"], f"{s['durasi']:.1f}", s["cuaca"], s["catatan"], fmt(s["fps"], 2), s["P"], s["M"],
          fmt(akurasi(s["P"], s["M"])), s["macet"]] for i, s in enumerate(sesi, 1)])
    tab_sg = tabel_html(
        ["No", "Tanggal"] + GOLONGAN,
        [[i, s["tanggal"]] + [f"{int(s['rekap'].get(g, (0, 0))[0] or 0)} / {int(s['rekap'].get(g, (0, 0))[1] or 0)}" for g in GOLONGAN]
         for i, s in enumerate(sesi, 1)])
    baris_gab = []
    for g in GOLONGAN:
        P, M = gab[g]
        baris_gab.append([g, P, M, abs(P - M), fmt(abs(P - M) / M * 100 if M > 0 else None), fmt(akurasi(P, M))])
    baris_gab.append(["Total (galat total = jumlah galat per golongan)", tP, tM, tE, fmt(persen_t), fmt(akur_t)])
    tab_gab = tabel_html(["Golongan", "Program (P)", "Manual (M)", "Galat |P-M|", "Galat (%)", "Akurasi (%)"], baris_gab)

    detail_html = ""
    detail_csv = [["Sesi", "Tanggal", "No", "ID", "Golongan", "Gate", "Waktu Terdeteksi", "Tarif (Rp)"]]
    for i, s in enumerate(sesi, 1):
        info_rows = [[k, v] for k, v in s["info"].items()]
        for d in s["detail"]:
            detail_csv.append([i, s["tanggal"]] + d + [""] * (6 - len(d)))
        detail_html += (f'<details><summary>Sesi {i} ({html.escape(s["tanggal"])}, {html.escape(s["mulai"])}) - '
                        f'{s["P"]} kendaraan program, {s["M"]} manual</summary>'
                        f'<h4>Informasi sesi</h4>{tabel_html(["Keterangan", "Nilai"], info_rows)}'
                        f'<h4>Detail per kendaraan ({len(s["detail"])} baris)</h4>'
                        f'{tabel_html(["No", "ID", "Golongan", "Gate", "Waktu Terdeteksi", "Tarif (Rp)"], [d + [""] * (6 - len(d)) for d in s["detail"]])}'
                        f'</details>')
    if dikeluarkan:
        dik = tabel_html(["Berkas", "Alasan"], [[n, a] for n, a in dikeluarkan])
    else:
        dik = "<p>Tidak ada sesi yang dikeluarkan.</p>"

    def kotak(label, nilai):
        return f'<div class="kotak"><div class="label">{html.escape(label)}</div><div class="nilai">{html.escape(str(nilai))}</div></div>'
    kartu = "".join([
        kotak("Jumlah sesi", len(sesi)), kotak("Total durasi (jam)", f"{total_menit / 60:.2f}"),
        kotak("Kendaraan (program)", tP), kotak("Kendaraan (manual)", tM),
        kotak("Galat total", tE), kotak("Galat total (%)", fmt(persen_t)),
        kotak("Akurasi (dari galat total)", fmt(akur_t) + "%" if akur_t is not None else "-"),
        kotak("FPS rata-rata", fmt(fps_gab, 2)), kotak("FPS terendah / tertinggi", f"{fmt(fmin, 2)} / {fmt(fmax, 2)}"),
        kotak("Latensi rata-rata (ms)", fmt(lat_gab)), kotak("Kejadian aliran macet", macet_total),
    ])
    csv_ringkas = open(keluar, encoding="utf-8-sig").read()
    csv_detail = "\n".join(",".join('"' + str(c).replace('"', '""') + '"' for c in r) for r in detail_csv)

    def kartu_grafik(svg, id_, nama):
        return (f'<div class="grafik">{svg}<div class="aksi"><button onclick="unduhPNG(\'{id_}\',\'{nama}\')">Unduh PNG</button>'
                f'<button onclick="unduhSVG(\'{id_}\',\'{nama}\')">Unduh SVG</button></div></div>')

    judul = "Laporan Hasil Penelitian Skripsi" if not SEMUA else "Laporan Hasil Semua Sesi (termasuk uji coba)"
    halaman = """<!DOCTYPE html>
<html lang="id"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>__JUDUL__</title>
<style>
 body{font-family:Arial,Helvetica,sans-serif;margin:0;color:#1a1a1a;background:#f3f4f6}
 .wrap{max-width:1100px;margin:0 auto;padding:24px}
 h1{font-size:22px;margin:0 0 4px} h2{font-size:17px;margin:34px 0 10px;border-bottom:2px solid #2563eb;padding-bottom:4px} h4{margin:14px 0 6px}
 .sub{color:#555;font-size:13px}
 .kartu{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0}
 .kotak{background:#fff;border:1px solid #ddd;border-radius:8px;padding:10px 16px;min-width:150px}
 .kotak .label{font-size:12px;color:#666}.kotak .nilai{font-size:20px;font-weight:bold}
 table{border-collapse:collapse;width:100%;background:#fff;margin-bottom:14px}
 th,td{border:1px solid #ddd;padding:6px 9px;font-size:13px;text-align:left}
 th{background:#2563eb;color:#fff} tr:nth-child(even){background:#f0f4ff}
 .tabelbungkus{overflow-x:auto}
 .grafik{background:#fff;border:1px solid #ddd;border-radius:8px;padding:10px;margin-bottom:16px}
 .aksi{display:flex;gap:8px;justify-content:flex-end}
 button{background:#2563eb;color:#fff;border:0;border-radius:6px;padding:7px 12px;font-size:13px;cursor:pointer}
 button.abu{background:#4b5563}
 .bar-aksi{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}
 details{background:#fff;border:1px solid #ddd;border-radius:8px;padding:8px 12px;margin-bottom:8px}
 summary{cursor:pointer;font-weight:bold}
 .catatan{background:#fff;border-left:4px solid #f59e0b;padding:10px 14px;font-size:13px}
 @media print{body{background:#fff}.bar-aksi,.aksi{display:none}details{display:block}details>*{display:block}.grafik{break-inside:avoid}}
</style></head><body><div class="wrap">
<h1>__JUDUL__</h1>
<div class="sub">Penghitungan kendaraan CCTV Ruas Tol Cakung dengan YOLOv8n | dibuat __WAKTU__ | folder: __FOLDER__</div>
<div class="bar-aksi">
 <button onclick="unduhTeks(CSV_RINGKAS,'ringkasan_semua_sesi.csv')">Unduh ringkasan (CSV)</button>
 <button onclick="unduhTeks(CSV_DETAIL,'detail_kendaraan_semua_sesi.csv')">Unduh detail semua kendaraan (CSV)</button>
 <button class="abu" onclick="window.print()">Cetak / simpan sebagai PDF</button>
</div>
<div class="kartu">__KARTU__</div>

<h2>1. Ringkasan per sesi</h2><div class="tabelbungkus">__TAB_SESI__</div>
<h2>2. Program / Manual per golongan di setiap sesi</h2><div class="tabelbungkus">__TAB_SG__</div>
<h2>3. Gabungan semua sesi per golongan</h2><div class="tabelbungkus">__TAB_GAB__</div>
<div class="catatan">Galat total adalah jumlah galat per golongan, sehingga selisih antar golongan tidak saling menghapus.
Akurasi menurut jumlah keseluruhan saja (Persamaan 12) adalah __AKUR_NET__%. Golongan dengan M = 0 tidak punya galat persen (tanda "-").
Sesi tanpa hitungan manual tidak ikut galat gabungan.</div>

<h2>4. Grafik</h2>
__G1____G2____G3____G4____G5____G6__

<h2>5. Detail setiap sesi</h2>__DETAIL__
<h2>6. Sesi yang dikeluarkan</h2>__DIK__
</div>
<script>
const CSV_RINGKAS=__CSVR__;
const CSV_DETAIL=__CSVD__;
function unduh(blob,nama){const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=nama;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),1000);}
function unduhTeks(t,nama){unduh(new Blob(['\ufeff'+t],{type:'text/csv;charset=utf-8'}),nama);}
function unduhSVG(id,nama){const s=new XMLSerializer().serializeToString(document.getElementById(id));unduh(new Blob([s],{type:'image/svg+xml'}),nama+'.svg');}
function unduhPNG(id,nama){const svg=document.getElementById(id);const s=new XMLSerializer().serializeToString(svg);const vb=svg.viewBox.baseVal;const img=new Image();
 img.onload=function(){const c=document.createElement('canvas');c.width=vb.width*2;c.height=vb.height*2;const x=c.getContext('2d');x.fillStyle='#fff';x.fillRect(0,0,c.width,c.height);x.drawImage(img,0,0,c.width,c.height);c.toBlob(function(b){unduh(b,nama+'.png')});};
 img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(s);}
</script></body></html>"""
    rep = {
        "__JUDUL__": judul, "__WAKTU__": datetime.now().strftime("%d-%m-%Y %H:%M"), "__FOLDER__": html.escape(FOLDER),
        "__KARTU__": kartu, "__TAB_SESI__": tab_sesi, "__TAB_SG__": tab_sg, "__TAB_GAB__": tab_gab,
        "__AKUR_NET__": fmt(akurasi(tP, tM)),
        "__G1__": kartu_grafik(ch1, "g1", "grafik_per_sesi"), "__G2__": kartu_grafik(ch2, "g2", "grafik_per_golongan"),
        "__G3__": kartu_grafik(ch3, "g3", "grafik_galat_golongan"), "__G4__": kartu_grafik(ch4, "g4", "grafik_akurasi_sesi"),
        "__G5__": kartu_grafik(ch5, "g5", "grafik_fps_sesi"), "__G6__": kartu_grafik(ch6, "g6", "grafik_macet_sesi"),
        "__DETAIL__": detail_html, "__DIK__": dik,
        "__CSVR__": json.dumps(csv_ringkas), "__CSVD__": json.dumps(csv_detail.replace("\\n", "\n")),
    }
    for k, v in rep.items():
        halaman = halaman.replace(k, v)
    return halaman


keluar_html = os.path.join(FOLDER, "laporan_semua_sesi.html")
with open(keluar_html, "w", encoding="utf-8") as f:
    f.write(buat_html())
print(f"Laporan HTML tersimpan di: {keluar_html}")
print("Buka file HTML itu di browser. Tombol di bagian atas dan di bawah tiap grafik dipakai untuk mengunduh CSV, PNG, SVG, atau PDF.")