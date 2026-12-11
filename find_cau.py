import json

with open(r"D:\WORK\AI ANTIGRAVITY\04_TuDongHoa_MXH_HeThong\XSMB_200_Ngay_App\data\xsmb_200_ngay.json", encoding="utf-8") as f:
    records = json.load(f)  # newest -> oldest

chrono = list(reversed(records))  # oldest -> newest (0 .. 199)
n_days = len(chrono)

PRIZE_ORDER = ["ĐB", "G1", "G2", "G3", "G4", "G5", "G6", "G7"]

def extract_positions(rec):
    digits = []
    labels = []
    for p in PRIZE_ORDER:
        for idx, num in enumerate(rec["prizes"][p], 1):
            tag = p if len(rec["prizes"][p]) == 1 else f"{p}.{idx}"
            for d_idx, ch in enumerate(num, 1):
                digits.append(ch)
                labels.append(f"{tag}[{d_idx}]")
    return digits, labels

all_digits = []
all_sets = []
labels = None
for r in chrono:
    d, lbl = extract_positions(r)
    if labels is None:
        labels = lbl
    all_digits.append(d)
    all_sets.append({v[-2:] for vals in r["prizes"].values() for v in vals if len(v) >= 2})

M = len(labels)  # 107 positions

# Find longest currently active bridges (ending at day n_days-1, predicting day n_days = 11/12/2026)
# Both Bạch thủ (exact AB) and Song thủ (AB or BA)
active_bt = []
active_st = []

for i in range(M):
    for j in range(M):
        if i == j:
            continue
        # Bạch thủ streak ending at yesterday -> today (n_days-2 -> n_days-1)
        s_bt = 0
        t = n_days - 2
        while t >= 0:
            code = all_digits[t][i] + all_digits[t][j]
            if code in all_sets[t + 1]:
                s_bt += 1
                t -= 1
            else:
                break
        if s_bt >= 5:
            pred = all_digits[n_days - 1][i] + all_digits[n_days - 1][j]
            active_bt.append((s_bt, labels[i], labels[j], pred))

        # Song thủ (AB or BA) only for i < j to avoid duplicates
        if i < j:
            s_st = 0
            t = n_days - 2
            while t >= 0:
                c1 = all_digits[t][i] + all_digits[t][j]
                c2 = all_digits[t][j] + all_digits[t][i]
                if c1 in all_sets[t + 1] or c2 in all_sets[t + 1]:
                    s_st += 1
                    t -= 1
                else:
                    break
            if s_st >= 7:
                p1 = all_digits[n_days - 1][i] + all_digits[n_days - 1][j]
                p2 = all_digits[n_days - 1][j] + all_digits[n_days - 1][i]
                active_st.append((s_st, labels[i], labels[j], f"{p1}-{p2}"))

active_bt.sort(key=lambda x: x[0], reverse=True)
active_st.sort(key=lambda x: x[0], reverse=True)

# Backtest: across all 200 days, whenever a Bạch thủ bridge hits streak == 5, how often does it hit on day 6?
bt5_hits = 0
bt5_total = 0
for i in range(M):
    for j in range(M):
        if i == j:
            continue
        streak = 0
        for t in range(n_days - 2):
            code = all_digits[t][i] + all_digits[t][j]
            if code in all_sets[t + 1]:
                streak += 1
                if streak == 5 and t + 2 < n_days:
                    bt5_total += 1
                    next_code = all_digits[t + 1][i] + all_digits[t + 1][j]
                    if next_code in all_sets[t + 2]:
                        bt5_hits += 1
            else:
                streak = 0

print(f"Total digit positions: {M}")
print("Top Bạch thủ cầu đang chạy dài nhất (tính đến 10/12/2026):")
for item in active_bt[:8]:
    print(f"  Thông {item[0]} ngày: {item[1]} + {item[2]} -> dự báo 11/12: {item[3]}")

print("\nTop Song thủ cầu (AB-BA) đang chạy dài nhất (tính đến 10/12/2026):")
for item in active_st[:8]:
    print(f"  Thông {item[0]} ngày: {item[1]} + {item[2]} -> dự báo 11/12: {item[3]}")

print(f"\nBacktest 200 ngày: Khi cầu Bạch thủ thông 5 ngày, tỷ lệ ăn ngày thứ 6 = {bt5_hits}/{bt5_total} ({bt5_hits/bt5_total*100:.2f}%)")
