from pathlib import Path
from collections import Counter
from PIL import Image

c = Counter()
for f in Path(".").rglob("*"):
    if "InaTRC" in str(f) and f.suffix.lower() in (".jpg", ".jpeg", ".png"):
        c[Image.open(f).size] += 1
for ukuran, n in c.most_common():
    print(ukuran, n)
print("total:", sum(c.values()))