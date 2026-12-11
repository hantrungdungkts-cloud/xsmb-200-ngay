import json

with open(r"D:\WORK\AI ANTIGRAVITY\04_TuDongHoa_MXH_HeThong\XSMB_200_Ngay_App\data\xsmb_200_ngay.json", encoding="utf-8") as f:
    records = json.load(f)  # newest -> oldest

chrono = list(reversed(records))  # oldest -> newest (0 .. 199)

def pascal_steps(db: str, g1: str):
    row = [int(c) for c in (db + g1)]
    steps = ["".join(map(str, row))]
    while len(row) > 2:
        row = [(row[i] + row[i + 1]) % 10 for i in range(len(row) - 1)]
        steps.append("".join(map(str, row)))
    return steps[-1], steps

# Backtest across 199 transitions
bt_hits = 0
st_hits = 0
de_hits = 0
cur_st_streak = 0
max_st_streak = 0
cur_miss_streak = 0
max_miss_streak = 0

recent_rows = []
for i in range(len(chrono) - 1):
    r_today = chrono[i]
    r_next = chrono[i + 1]
    db = r_today["prizes"]["ĐB"][0]
    g1 = r_today["prizes"]["G1"][0]
    ab, _ = pascal_steps(db, g1)
    ba = ab[::-1]

    next_set = {v[-2:] for vals in r_next["prizes"].values() for v in vals if len(v) >= 2}
    next_de = r_next["prizes"]["ĐB"][0][-2:]

    hit_bt = ab in next_set
    hit_st = (ab in next_set) or (ba in next_set)
    hit_de = ab == next_de

    if hit_bt:
        bt_hits += 1
    if hit_st:
        st_hits += 1
        cur_st_streak += 1
        max_st_streak = max(max_st_streak, cur_st_streak)
        cur_miss_streak = 0
    else:
        cur_st_streak = 0
        cur_miss_streak += 1
        max_miss_streak = max(max_miss_streak, cur_miss_streak)
    if hit_de:
        de_hits += 1

    if i >= len(chrono) - 11:
        recent_rows.append((r_today["ngay"], db, g1, ab, ba, r_next["ngay"], hit_bt, hit_st))

# Latest (10/12/2026 -> 11/12/2026)
latest = chrono[-1]
latest_ab, latest_steps = pascal_steps(latest["prizes"]["ĐB"][0], latest["prizes"]["G1"][0])

print(f"Cầu Pascal ngày {latest['ngay']} (ĐB {latest['prizes']['ĐB'][0]} + G1 {latest['prizes']['G1'][0]}) -> dự báo 11/12/2026: {latest_ab} (Song thủ: {latest_ab}-{latest_ab[::-1]})")
print("Các bước tam giác Pascal:")
for s in latest_steps:
    print(" ", s)

n = len(chrono) - 1
print(f"\nBacktest {n} ngày (25/05/2026 -> 10/12/2026):")
print(f"  Bạch thủ (AB): {bt_hits}/{n} = {bt_hits/n*100:.2f}% (ngẫu nhiên ~23.76%)")
print(f"  Song thủ (AB-BA): {st_hits}/{n} = {st_hits/n*100:.2f}% (ngẫu nhiên ~41.80%)")
print(f"  Về Đề (ĐB): {de_hits}/{n} = {de_hits/n*100:.2f}% (ngẫu nhiên ~1.00%)")
print(f"  Chuỗi ăn Song thủ dài nhất: {max_st_streak} ngày | Chuỗi gãy dài nhất: {max_miss_streak} ngày")

print("\n10 kỳ gần nhất:")
for r in recent_rows:
    status = "Ăn Bạch thủ" if r[6] else ("Ăn Lộn" if r[7] else "Gãy")
    print(f"  {r[0]} ({r[1]}+{r[2]}) -> {r[3]}-{r[4]} | KQ {r[5]}: {status}")
