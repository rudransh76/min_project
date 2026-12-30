import csv
from collections import Counter

rows = list(csv.DictReader(open("slots.csv", encoding="utf-8")))

print("Slots per class:")
for c, n in sorted(Counter(r["class"] for r in rows).items()):
    print(" ", c, n)

print("\nAll teacher names (look for near-duplicates):")
for n in sorted(set(r["teacher_name"] for r in rows)):
    print(" ", n)

print("\nRows with empty teacher_name:",
      sum(1 for r in rows if not r["teacher_name"].strip()))