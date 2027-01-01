from ultralytics import YOLO

m = YOLO(r"runs\detect\runs_saya\train_inatrc\weights\best.pt")
r = m.val(data="data.yaml", split="test")

print("\n=== RATA-RATA ===")
print(f"Precision   : {r.box.mp:.3f}")
print(f"Recall      : {r.box.mr:.3f}")
print(f"mAP@0.5     : {r.box.map50:.3f}")
print(f"mAP@0.5:0.95: {r.box.map:.3f}")

print("\n=== PER GOLONGAN ===")
for i, c in enumerate(r.box.ap_class_index):
    print(f"{m.names[c]}: P={r.box.p[i]:.3f}  R={r.box.r[i]:.3f}  mAP50={r.box.ap50[i]:.3f}")