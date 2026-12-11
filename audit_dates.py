import datetime
import json

with open(r"D:\WORK\AI ANTIGRAVITY\04_TuDongHoa_MXH_HeThong\XSMB_200_Ngay_App\data\xsmb_200_ngay.json", encoding="utf-8") as f:
    records = json.load(f)  # newest -> oldest

print(f"Tổng số kỳ: {len(records)}")
print(f"Kỳ mới nhất: {records[0]['ngay']} ({records[0]['thu']})")
print(f"Kỳ cũ nhất: {records[-1]['ngay']} ({records[-1]['thu']})")

# 1. Check continuous calendar dates and exact weekdays
WEEKDAYS_VN = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]
EXPECTED_LEN = {"ĐB": (1, 5), "G1": (1, 5), "G2": (2, 5), "G3": (6, 5), "G4": (4, 4), "G5": (6, 4), "G6": (3, 3), "G7": (4, 2)}

date_gaps = []
weekday_mismatches = []
prize_errors = []

dates_parsed = [datetime.datetime.strptime(r["ngay"], "%d/%m/%Y").date() for r in records]
for idx, r in enumerate(records):
    d = dates_parsed[idx]
    if idx > 0:
        diff = (dates_parsed[idx - 1] - d).days
        if diff != 1:
            date_gaps.append((records[idx - 1]["ngay"], r["ngay"], diff))
    exp_thu = WEEKDAYS_VN[d.weekday()]
    if r["thu"].lower() != exp_thu.lower():
        weekday_mismatches.append((r["ngay"], r["thu"], exp_thu))

    for p, (cnt, dlen) in EXPECTED_LEN.items():
        vals = r["prizes"].get(p, [])
        if len(vals) != cnt or any(len(v) != dlen or not v.isdigit() for v in vals):
            prize_errors.append((r["ngay"], p, vals))

print(f"Khoảng trống ngày (diff != 1): {len(date_gaps)} -> {date_gaps}")
print(f"Sai Thứ trong tuần: {len(weekday_mismatches)} -> {weekday_mismatches}")
print(f"Lỗi số lượng/độ dài giải: {len(prize_errors)} -> {prize_errors[:5]}")

# 2. Verify G5.6 (ngoài: 1-4) and ĐB[5]+G5.1[1] on last 5 days manually
print("\nKiểm tra tay 5 ngày gần nhất (06/12 -> 10/12):")
for idx in range(5):
    r = records[idx]
    g5_6 = r["prizes"]["G5"][5]
    db5 = r["prizes"]["ĐB"][0][4]
    g5_1_1 = r["prizes"]["G5"][0][0]
    all_2d = [v[-2:] for vals in r["prizes"].values() for v in vals]
    print(f"  {r['ngay']} ({r['thu']}): ĐB={r['prizes']['ĐB'][0]} | G5.1={r['prizes']['G5'][0]} | G5.6={g5_6} | (G5.6 ngoài={g5_6[0]}{g5_6[3]}/{g5_6[3]}{g5_6[0]}, ĐB5+G511={db5}{g5_1_1})")
