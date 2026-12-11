import json
import math
from collections import Counter, defaultdict

with open(r"D:\WORK\AI ANTIGRAVITY\04_TuDongHoa_MXH_HeThong\XSMB_200_Ngay_App\data\xsmb_200_ngay.json", encoding="utf-8") as f:
    records = json.load(f)  # newest -> oldest

# Reverse to chronological order (oldest -> newest)
chrono = list(reversed(records))
n_days = len(chrono)

all_2d_counts = Counter()
day_sets = []
de_list = []

for r in chrono:
    nums_2d = []
    for k, vals in r["prizes"].items():
        for v in vals:
            if len(v) >= 2:
                nums_2d.append(v[-2:])
    all_2d_counts.update(nums_2d)
    day_sets.append(set(nums_2d))
    db = r["prizes"]["ĐB"][0][-2:]
    de_list.append(db)

# 1. Chi-square test against uniform distribution (expected = total_draws / 100)
total_draws = sum(all_2d_counts.values())
expected = total_draws / 100.0
chi2 = sum((all_2d_counts.get(f"{i:02d}", 0) - expected) ** 2 / expected for i in range(100))

# 2. Repeat rate (lô rơi): fraction of yesterday's numbers appearing today, and yesterday's ĐB appearing in today's loto
repeat_hits = 0
repeat_total = 0
db_fall_hits = 0
for i in range(1, n_days):
    prev_set = day_sets[i - 1]
    curr_set = day_sets[i]
    repeat_hits += len(prev_set & curr_set)
    repeat_total += len(prev_set)
    if de_list[i - 1] in curr_set:
        db_fall_hits += 1

# 3. Current gan (days since last seen, as of newest date 10/12/2026) and max gan in 200 days
current_gan = {}
max_gan = {}
for num_i in range(100):
    s = f"{num_i:02d}"
    # current gan from newest (index 0 in records)
    cur = n_days
    for idx, r in enumerate(records):
        day_s = {v[-2:] for vals in r["prizes"].values() for v in vals if len(v) >= 2}
        if s in day_s:
            cur = idx
            break
    current_gan[s] = cur

    # max gap in chrono
    last_i = -1
    mg = 0
    for i, ds in enumerate(day_sets):
        if s in ds:
            mg = max(mg, i - last_i - 1)
            last_i = i
    mg = max(mg, n_days - 1 - last_i)
    max_gan[s] = mg

# 4. Top pairs appearing together on the same day
pair_counts = Counter()
for ds in day_sets:
    lst = sorted(ds)
    for i in range(len(lst)):
        for j in range(i + 1, len(lst)):
            pair_counts[(lst[i], lst[j])] += 1

# 5. Today's ĐB = 51 (10/12/2026). When ĐB ended in 51 previously, what appeared the next day?
after_51 = Counter()
n_51 = 0
for i in range(n_days - 1):
    if de_list[i] == "51":
        n_51 += 1
        after_51.update(day_sets[i + 1])

# 6. Top / Bottom frequency
sorted_freq = sorted([(f"{i:02d}", all_2d_counts.get(f"{i:02d}", 0)) for i in range(100)], key=lambda x: x[1], reverse=True)

print(f"Days: {n_days}, Total 2-digit slots: {total_draws}, Expected/number: {expected:.2f}")
print(f"Chi-square (df=99): {chi2:.2f} (mean=99, std~14.07 -> z={(chi2-99)/14.07:.2f})")
print(f"Lô rơi (số hôm trước về lại hôm sau): {repeat_hits}/{repeat_total} = {repeat_hits/repeat_total*100:.2f}% (lý thuyết ngẫu nhiên ~23.76%)")
print(f"Đề rơi lại lô hôm sau: {db_fall_hits}/{n_days-1} = {db_fall_hits/(n_days-1)*100:.2f}%")
print("Top 5 tần suất cao nhất:", sorted_freq[:5])
print("Top 5 tần suất thấp nhất:", sorted_freq[-5:])
print("Top 5 lô gan hiện tại (tính đến 10/12/2026):", sorted(current_gan.items(), key=lambda x: x[1], reverse=True)[:5])
print("Top 5 lô gan kỷ lục trong 200 ngày:", sorted(max_gan.items(), key=lambda x: x[1], reverse=True)[:5])
print("Top 5 cặp hay về cùng ngày:", pair_counts.most_common(5))
print(f"Số lần ĐB về 51 trước ngày 10/12/2026: {n_51}, hôm sau hay về:", after_51.most_common(8))
