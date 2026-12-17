import csv
import datetime
import json
import os
import re
import ssl
import threading
import time
import urllib.request
from collections import Counter
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from bs4 import BeautifulSoup

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
STATIC_DIR = os.path.join(BASE_DIR, "static")
JSON_PATH = os.path.join(DATA_DIR, "xsmb_200_ngay.json")
JSON_600_PATH = os.path.join(DATA_DIR, "xsmb_600_ngay.json")
JSON_10Y_PATH = os.path.join(DATA_DIR, "xsmb_de_20nam.json")
CSV_PATH = os.path.join(DATA_DIR, "xsmb_200_ngay.csv")
META_PATH = os.path.join(DATA_DIR, "meta.json")

SOURCE_URL = "https://ketqua.vn/so-ket-qua-200-ngay"
EXPECTED_COUNTS = {"ĐB": 1, "G1": 1, "G2": 2, "G3": 6, "G4": 4, "G5": 6, "G6": 3, "G7": 4}
PRIZE_ORDER = ["ĐB", "G1", "G2", "G3", "G4", "G5", "G6", "G7"]

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)

DATA_LOCK = threading.Lock()


def parse_date_key(date_str: str):
    try:
        return datetime.datetime.strptime(date_str, "%d/%m/%Y")
    except Exception:
        return datetime.datetime.min


def fetch_and_update_200_days():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    req = urllib.request.Request(SOURCE_URL, headers=headers)
    with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
        html = resp.read().decode("utf-8", errors="ignore")

    soup = BeautifulSoup(html, "html.parser")
    books = soup.select(".result-book")
    records = []

    for idx, book in enumerate(books):
        table = book.select_one("table")
        if not table:
            continue
        header_text = table.get_text(" ", strip=True)
        m_date = re.search(r"XSMB\s+(Thứ\s+\d+|Chủ\s+Nhật),\s*(\d{2}/\d{2}/\d{4})", header_text, re.I)
        if m_date:
            weekday = m_date.group(1).strip()
            date_str = m_date.group(2).strip()
        else:
            m_fb = re.search(r"(\d{2}/\d{2}/\d{4})", header_text)
            if not m_fb:
                continue
            date_str = m_fb.group(1)
            weekday = ""

        prizes = {k: [] for k in EXPECTED_COUNTS}
        ma_db = ""
        current_prize = None

        for tr in table.select("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.select("th, td")]
            if not cells:
                continue
            first = cells[0]
            if first in EXPECTED_COUNTS:
                current_prize = first
                nums = [x for x in cells[1:] if re.fullmatch(r"\d+", x)]
                prizes[current_prize].extend(nums)
            elif current_prize is not None and all(re.fullmatch(r"\d+", c) for c in cells):
                prizes[current_prize].extend(cells)
            elif len(cells) == 1 and ("ML" in first or "-" in first) and "XSMB" not in first:
                ma_db = first

        records.append({
            "stt": idx + 1,
            "ngay": date_str,
            "thu": weekday,
            "ma_db": ma_db,
            "DB": " ".join(prizes["ĐB"]),
            "G1": " ".join(prizes["G1"]),
            "G2": " - ".join(prizes["G2"]),
            "G3": " - ".join(prizes["G3"]),
            "G4": " - ".join(prizes["G4"]),
            "G5": " - ".join(prizes["G5"]),
            "G6": " - ".join(prizes["G6"]),
            "G7": " - ".join(prizes["G7"]),
            "prizes": prizes,
        })

    if not records:
        raise RuntimeError("Không tìm thấy dữ liệu kết quả từ nguồn ketqua.vn")

    by_date = {r["ngay"]: r for r in records}
    sorted_records = sorted(by_date.values(), key=lambda x: parse_date_key(x["ngay"]), reverse=True)[:200]
    for i, r in enumerate(sorted_records, 1):
        r["stt"] = i

    now_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    meta = {
        "last_updated": now_str,
        "count": len(sorted_records),
        "newest_date": sorted_records[0]["ngay"],
        "oldest_date": sorted_records[-1]["ngay"],
        "source": SOURCE_URL,
    }

    with DATA_LOCK:
        with open(JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(sorted_records, f, ensure_ascii=False, indent=2)
        # Also keep xsmb_600_ngay.json updated with newest draws
        existing_600 = []
        if os.path.exists(JSON_600_PATH):
            try:
                with open(JSON_600_PATH, "r", encoding="utf-8") as f:
                    existing_600 = json.load(f)
            except Exception:
                existing_600 = []
        merged_600_map = {r["ngay"]: {"ngay": r["ngay"], "thu": r["thu"], "prizes": r["prizes"]} for r in existing_600}
        for r in sorted_records:
            merged_600_map[r["ngay"]] = {"ngay": r["ngay"], "thu": r["thu"], "prizes": r["prizes"]}
        merged_600 = sorted(merged_600_map.values(), key=lambda x: parse_date_key(x["ngay"]), reverse=True)[:600]
        with open(JSON_600_PATH, "w", encoding="utf-8") as f:
            json.dump(merged_600, f, ensure_ascii=False)
        # Also keep xsmb_de_10nam.json updated with newest ĐB draws
        if os.path.exists(JSON_10Y_PATH):
            try:
                with open(JSON_10Y_PATH, "r", encoding="utf-8") as f:
                    existing_10y = json.load(f)
                m10 = {r["ngay"]: r for r in existing_10y}
                for r in sorted_records:
                    m10[r["ngay"]] = {"ngay": r["ngay"], "thu": r["thu"], "db": r["prizes"]["ĐB"][0]}
                merged_10y = sorted(m10.values(), key=lambda x: parse_date_key(x["ngay"]), reverse=True)
                with open(JSON_10Y_PATH, "w", encoding="utf-8") as f:
                    json.dump(merged_10y, f, ensure_ascii=False)
            except Exception:
                pass
        with open(META_PATH, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        fieldnames = ["stt", "ngay", "thu", "ma_db", "DB", "G1", "G2", "G3", "G4", "G5", "G6", "G7"]
        with open(CSV_PATH, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in sorted_records:
                writer.writerow({k: r[k] for k in fieldnames})

    return meta


def extract_positions(rec):
    digits = []
    labels = []
    for p in PRIZE_ORDER:
        vals = rec.get("prizes", {}).get(p, [])
        for idx, num in enumerate(vals, 1):
            tag = p if len(vals) == 1 else f"{p}.{idx}"
            for d_idx, ch in enumerate(num, 1):
                digits.append(ch)
                labels.append(f"{tag}[{d_idx}]")
    return digits, labels


def pascal_steps(db: str, g1: str):
    row = [int(c) for c in (db + g1)]
    steps = ["".join(map(str, row))]
    while len(row) > 2:
        row = [(row[i] + row[i + 1]) % 10 for i in range(len(row) - 1)]
        steps.append("".join(map(str, row)))
    return steps[-1], steps


def extract_symmetric_groups(rec):
    """Trích xuất các nhóm cầu đối xứng theo đúng quy luật cho từng giải."""
    groups = []
    prizes = rec.get("prizes", {})

    # 1. Giải 5 số (abcde -> ae,ea và bd,db) & Giải 4 số (abcd -> ad,da và bc,cb) & Giải 3 số (abc -> ac,ca)
    for p in ["ĐB", "G1", "G2", "G3", "G4", "G5", "G6"]:
        vals = prizes.get(p, [])
        for idx, num in enumerate(vals, 1):
            tag = p if len(vals) == 1 else f"{p}.{idx}"
            if len(num) == 5:
                a, b, _, d, e = num[0], num[1], num[2], num[3], num[4]
                groups.append((f"{tag} (ngoài: 1-5)", [a + e, e + a], num))
                groups.append((f"{tag} (trong: 2-4)", [b + d, d + b], num))
            elif len(num) == 4:
                a, b, c, d = num[0], num[1], num[2], num[3]
                groups.append((f"{tag} (ngoài: 1-4)", [a + d, d + a], num))
                groups.append((f"{tag} (trong: 2-3)", [b + c, c + b], num))
            elif len(num) == 3:
                a, _, c = num[0], num[1], num[2]
                groups.append((f"{tag} (1-3)", [a + c, c + a], num))

    # 2. Giải 7 (4 giải ab-cd-ef-gh -> ad,da, bc,cb, cf,fc, de,ed, eh,he, fg,gf)
    g7 = prizes.get("G7", [])
    if len(g7) == 4 and all(len(x) == 2 for x in g7):
        pairs = [
            ("G7.1-G7.2 (1-4)", g7[0][0] + g7[1][1], g7[1][1] + g7[0][0], f"{g7[0]}-{g7[1]}"),
            ("G7.1-G7.2 (2-3)", g7[0][1] + g7[1][0], g7[1][0] + g7[0][1], f"{g7[0]}-{g7[1]}"),
            ("G7.2-G7.3 (1-4)", g7[1][0] + g7[2][1], g7[2][1] + g7[1][0], f"{g7[1]}-{g7[2]}"),
            ("G7.2-G7.3 (2-3)", g7[1][1] + g7[2][0], g7[2][0] + g7[1][1], f"{g7[1]}-{g7[2]}"),
            ("G7.3-G7.4 (1-4)", g7[2][0] + g7[3][1], g7[3][1] + g7[2][0], f"{g7[2]}-{g7[3]}"),
            ("G7.3-G7.4 (2-3)", g7[2][1] + g7[3][0], g7[3][0] + g7[2][1], f"{g7[2]}-{g7[3]}"),
        ]
        for name, c1, c2, raw in pairs:
            groups.append((name, [c1, c2], raw))

    return groups


def compute_de_10nam(fallback_records):
    """Phân tích bản Đề 10 năm theo Bảng Tuần, Bảng Tháng, Bảng Năm và tính tỉ lệ về Đề."""
    rows = []
    if os.path.exists(JSON_10Y_PATH):
        try:
            with open(JSON_10Y_PATH, "r", encoding="utf-8") as f:
                rows = json.load(f)
        except Exception:
            rows = []
    if not rows:
        rows = [{"ngay": r["ngay"], "thu": r["thu"], "db": r["prizes"]["ĐB"][0]} for r in fallback_records]

    chrono = list(reversed(rows))
    n = len(chrono)
    if n == 0:
        return {}

    def get_bo(s2):
        a0 = min(int(s2[0]), (int(s2[0]) + 5) % 10)
        b0 = min(int(s2[1]), (int(s2[1]) + 5) % 10)
        return f"{min(a0, b0)}{max(a0, b0)}"

    WEEKDAYS_VN = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]
    parsed = []
    by_date_map = {}
    for r in chrono:
        d_obj = datetime.datetime.strptime(r["ngay"], "%d/%m/%Y").date()
        de2 = r["db"][-2:]
        item = {
            "date": d_obj,
            "ngay": r["ngay"],
            "thu": WEEKDAYS_VN[d_obj.weekday()],
            "wd": d_obj.weekday(),
            "day": d_obj.day,
            "month": d_obj.month,
            "year": d_obj.year,
            "db": r["db"],
            "de2": de2,
            "bo": get_bo(de2),
            "tong": str((int(de2[0]) + int(de2[1])) % 10),
        }
        parsed.append(item)
        by_date_map[d_obj] = item

    latest_item = parsed[-1]
    target_date = latest_item["date"] + datetime.timedelta(days=1)
    target_wd = target_date.weekday()
    target_thu = WEEKDAYS_VN[target_wd]
    target_day = target_date.day
    target_month = target_date.month

    # 1. BẢNG TUẦN (theo Thứ của ngày mai)
    week_rows = [x for x in parsed if x["wd"] == target_wd]
    wn = len(week_rows)
    w_cham = Counter()
    w_bo = Counter()
    w_tong = Counter()
    w_cham_repeat = 0
    w_bo_repeat = 0
    w_repeat_total = 0
    for x in week_rows:
        for ch in set(x["de2"]):
            w_cham[ch] += 1
        w_bo[x["bo"]] += 1
        w_tong[x["tong"]] += 1
        prev_w = by_date_map.get(x["date"] - datetime.timedelta(days=7))
        if prev_w:
            w_repeat_total += 1
            if set(x["de2"]) & set(prev_w["de2"]):
                w_cham_repeat += 1
            if x["bo"] == prev_w["bo"]:
                w_bo_repeat += 1

    prev_week_item = by_date_map.get(target_date - datetime.timedelta(days=7))

    # 2. BẢNG THÁNG (theo Ngày trong tháng của ngày mai)
    month_rows = [x for x in parsed if x["day"] == target_day]
    mn = len(month_rows)
    m_cham = Counter()
    m_bo = Counter()
    m_de = Counter()
    m_cham_repeat = 0
    m_bo_repeat = 0
    m_repeat_total = 0
    for x in month_rows:
        for ch in set(x["de2"]):
            m_cham[ch] += 1
        m_bo[x["bo"]] += 1
        m_de[x["de2"]] += 1
        # Previous month same day
        pm = x["month"] - 1 if x["month"] > 1 else 12
        py = x["year"] if x["month"] > 1 else x["year"] - 1
        try:
            prev_m = by_date_map.get(datetime.date(py, pm, x["day"]))
        except ValueError:
            prev_m = None
        if prev_m:
            m_repeat_total += 1
            if set(x["de2"]) & set(prev_m["de2"]):
                m_cham_repeat += 1
            if x["bo"] == prev_m["bo"]:
                m_bo_repeat += 1

    pm_target = target_month - 1 if target_month > 1 else 12
    py_target = target_date.year if target_month > 1 else target_date.year - 1
    try:
        prev_month_item = by_date_map.get(datetime.date(py_target, pm_target, target_day))
    except ValueError:
        prev_month_item = None

    # 3. BẢNG NĂM (cùng ngày/tháng qua các năm + tổng hợp từng năm 2016..2026)
    year_rows = [x for x in parsed if x["day"] == target_day and x["month"] == target_month]
    yn = len(year_rows)
    y_cham = Counter()
    y_bo = Counter()
    for x in year_rows:
        for ch in set(x["de2"]):
            y_cham[ch] += 1
        y_bo[x["bo"]] += 1

    yearly_summary = []
    years_present = sorted({x["year"] for x in parsed}, reverse=True)
    for yr in years_present:
        y_list = [x for x in parsed if x["year"] == yr]
        yc = Counter(ch for x in y_list for ch in set(x["de2"]))
        yb = Counter(x["bo"] for x in y_list)
        yd = Counter(x["de2"] for x in y_list)
        top_c = yc.most_common(1)[0] if yc else ("-", 0)
        top_b = yb.most_common(1)[0] if yb else ("-", 0)
        top_d = yd.most_common(1)[0] if yd else ("-", 0)
        yearly_summary.append({
            "nam": yr,
            "so_ky": len(y_list),
            "top_cham": f"Chạm {top_c[0]} ({top_c[1]}n)",
            "top_bo": f"Bộ {top_b[0]} ({top_b[1]}n)",
            "top_de": f"{top_d[0]} ({top_d[1]} lần)",
        })

    # 4. TỔNG HỢP TỈ LỆ % VỀ ĐỀ (Tuần 45% + Tháng 35% + Năm 20%)
    cham_combined = []
    for d in range(10):
        ch = str(d)
        pw = round(w_cham.get(ch, 0) / max(1, wn) * 100, 1)
        pm = round(m_cham.get(ch, 0) / max(1, mn) * 100, 1)
        py = round(y_cham.get(ch, 0) / max(1, yn) * 100, 1) if yn > 0 else pw
        comb = round(0.45 * pw + 0.35 * pm + 0.20 * py, 1)
        cham_combined.append({
            "cham": ch,
            "pct_tuan": pw,
            "pct_thang": pm,
            "pct_nam": py,
            "pct_tong_hop": comb,
        })
    cham_combined.sort(key=lambda x: x["pct_tong_hop"], reverse=True)

    all_15_bo = sorted({get_bo(f"{i:02d}") for i in range(100)})
    bo_combined = []
    for bo in all_15_bo:
        pw = round(w_bo.get(bo, 0) / max(1, wn) * 100, 2)
        pm = round(m_bo.get(bo, 0) / max(1, mn) * 100, 2)
        py = round(y_bo.get(bo, 0) / max(1, yn) * 100, 2) if yn > 0 else pw
        comb = round(0.45 * pw + 0.35 * pm + 0.20 * py, 2)
        bo_combined.append({
            "bo": bo,
            "pct_tuan": pw,
            "pct_thang": pm,
            "pct_nam": py,
            "pct_tong_hop": comb,
        })
    bo_combined.sort(key=lambda x: x["pct_tong_hop"], reverse=True)

    # 10-year Bạc nhớ Đề (theo ĐB chính xác & theo Bộ ĐB) + Walk-forward Backtest 200 kỳ
    latest_de2_10y = latest_item["de2"]
    latest_bo_10y = latest_item["bo"]
    bn10_de_n = 0
    bn10_de_next = Counter()
    bn10_cham_next = Counter()
    bn10_tong_next = Counter()
    bn10_bo_next = Counter()

    bo10_n = 0
    bo10_cham_next = Counter()
    bo10_tong_next = Counter()
    bo10_bo_next = Counter()

    for idx_p in range(n - 1):
        cur_p = parsed[idx_p]
        nxt_p = parsed[idx_p + 1]
        if cur_p["de2"] == latest_de2_10y:
            bn10_de_n += 1
            bn10_de_next[nxt_p["de2"]] += 1
            for ch in set(nxt_p["de2"]):
                bn10_cham_next[ch] += 1
            bn10_tong_next[nxt_p["tong"]] += 1
            bn10_bo_next[nxt_p["bo"]] += 1
        if cur_p["bo"] == latest_bo_10y:
            bo10_n += 1
            for ch in set(nxt_p["de2"]):
                bo10_cham_next[ch] += 1
            bo10_tong_next[nxt_p["tong"]] += 1
            bo10_bo_next[nxt_p["bo"]] += 1

    bac_nho_10y = {
        "total_10y": n,
        "latest_de": latest_de2_10y,
        "latest_bo": latest_bo_10y,
        "n_de": bn10_de_n,
        "de_top": [{"so": k, "so_lan": v, "ty_le": round(v / max(1, bn10_de_n) * 100, 1)} for k, v in bn10_de_next.most_common(8)],
        "cham_top": [{"cham": k, "so_lan": v, "ty_le": round(v / max(1, bn10_de_n) * 100, 1)} for k, v in bn10_cham_next.most_common(10)],
        "tong_top": [{"tong": k, "so_lan": v, "ty_le": round(v / max(1, bn10_de_n) * 100, 1)} for k, v in bn10_tong_next.most_common(10)],
        "bo_top": [{"bo": k, "so_lan": v, "ty_le": round(v / max(1, bn10_de_n) * 100, 1)} for k, v in bn10_bo_next.most_common(8)],
        "n_bo": bo10_n,
        "bo_cham_top": [{"cham": k, "so_lan": v, "ty_le": round(v / max(1, bo10_n) * 100, 1)} for k, v in bo10_cham_next.most_common(10)],
        "bo_tong_top": [{"tong": k, "so_lan": v, "ty_le": round(v / max(1, bo10_n) * 100, 1)} for k, v in bo10_tong_next.most_common(10)],
        "bo_bo_top": [{"bo": k, "so_lan": v, "ty_le": round(v / max(1, bo10_n) * 100, 1)} for k, v in bo10_bo_next.most_common(8)],
    }

    # Walk-forward backtest trên 200 kỳ gần nhất (chỉ dùng dữ liệu quá khứ trước mỗi kỳ)
    bt_start = max(100, n - 201)
    bt_total = 0
    bt_cham3_hits = 0
    bt_dan20_hits = 0
    bt_dan40_hits = 0
    if n > bt_start + 1:
        bo_cham_trans = {b: Counter() for b in {x["bo"] for x in parsed}}
        bo_tong_trans = {b: Counter() for b in {x["bo"] for x in parsed}}
        bo_bo_trans = {b: Counter() for b in {x["bo"] for x in parsed}}
        bo_cnt_hist = Counter()
        wd_cham_hist = {w: Counter() for w in range(7)}
        wd_cnt_hist = Counter()
        for k_i in range(bt_start):
            if k_i > 0:
                pb = parsed[k_i - 1]["bo"]
                bo_cnt_hist[pb] += 1
                for ch in set(parsed[k_i]["de2"]):
                    bo_cham_trans[pb][ch] += 1
                bo_tong_trans[pb][parsed[k_i]["tong"]] += 1
                bo_bo_trans[pb][parsed[k_i]["bo"]] += 1
            wd_cnt_hist[parsed[k_i]["wd"]] += 1
            for ch in set(parsed[k_i]["de2"]):
                wd_cham_hist[parsed[k_i]["wd"]][ch] += 1

        for k_i in range(bt_start, n - 1):
            cur_p = parsed[k_i]
            nxt_p = parsed[k_i + 1]
            pb = cur_p["bo"]
            nw = nxt_p["wd"]
            # Score cham & numbers using strictly past data
            ch_sc_bt = {}
            bc_tot = max(1, bo_cnt_hist[pb])
            wc_tot = max(1, wd_cnt_hist[nw])
            for d in range(10):
                ds = str(d)
                ch_sc_bt[ds] = (bo_cham_trans[pb][ds] / bc_tot) * 60.0 + (wd_cham_hist[nw][ds] / wc_tot) * 40.0
            top3_ch = {k for k, _ in sorted(ch_sc_bt.items(), key=lambda x: x[1], reverse=True)[:3]}
            num_sc_bt = []
            for num_i in range(100):
                s2 = f"{num_i:02d}"
                t_s = str((num_i // 10 + num_i % 10) % 10)
                b_s = get_bo(s2)
                sc_n = ch_sc_bt[s2[0]] + ch_sc_bt[s2[1]]
                sc_n += (bo_tong_trans[pb][t_s] / bc_tot) * 35.0
                sc_n += (bo_bo_trans[pb][b_s] / bc_tot) * 45.0
                num_sc_bt.append((s2, sc_n))
            num_sc_bt.sort(key=lambda x: x[1], reverse=True)
            dan20_set = {x[0] for x in num_sc_bt[:20]}
            dan40_set = {x[0] for x in num_sc_bt[:40]}
            bt_total += 1
            if nxt_p["de2"][0] in top3_ch or nxt_p["de2"][1] in top3_ch:
                bt_cham3_hits += 1
            if nxt_p["de2"] in dan20_set:
                bt_dan20_hits += 1
            if nxt_p["de2"] in dan40_set:
                bt_dan40_hits += 1
            # Update online history with nxt_p
            bo_cnt_hist[pb] += 1
            for ch in set(nxt_p["de2"]):
                bo_cham_trans[pb][ch] += 1
            bo_tong_trans[pb][nxt_p["tong"]] += 1
            bo_bo_trans[pb][nxt_p["bo"]] += 1
            wd_cnt_hist[nw] += 1
            for ch in set(nxt_p["de2"]):
                wd_cham_hist[nw][ch] += 1

    backtest_200 = {
        "total": bt_total,
        "cham3_hits": bt_cham3_hits,
        "cham3_rate": round(bt_cham3_hits / max(1, bt_total) * 100, 1),
        "dan20_hits": bt_dan20_hits,
        "dan20_rate": round(bt_dan20_hits / max(1, bt_total) * 100, 1),
        "dan40_hits": bt_dan40_hits,
        "dan40_rate": round(bt_dan40_hits / max(1, bt_total) * 100, 1),
    }

    return {
        "total_draws": n,
        "oldest_date": chrono[0]["ngay"],
        "newest_date": chrono[-1]["ngay"],
        "target_label": f"{target_thu}, {target_date.strftime('%d/%m/%Y')}",
        "bang_tuan": {
            "thu": target_thu,
            "n": wn,
            "prev_week_db": prev_week_item["db"] if prev_week_item else "--",
            "prev_week_date": prev_week_item["ngay"][:5] if prev_week_item else "--",
            "cham_roi_rate": round(w_cham_repeat / max(1, w_repeat_total) * 100, 1),
            "bo_roi_rate": round(w_bo_repeat / max(1, w_repeat_total) * 100, 1),
            "cham_top": [{"cham": k, "so_lan": v, "ty_le": round(v / max(1, wn) * 100, 1)} for k, v in w_cham.most_common(10)],
            "bo_top": [{"bo": k, "so_lan": v, "ty_le": round(v / max(1, wn) * 100, 2)} for k, v in w_bo.most_common(8)],
            "tong_top": [{"tong": k, "so_lan": v, "ty_le": round(v / max(1, wn) * 100, 1)} for k, v in w_tong.most_common(5)],
            "recent": [{"ngay": x["ngay"], "db": x["db"], "bo": x["bo"]} for x in reversed(week_rows[-8:])],
        },
        "bang_thang": {
            "day": target_day,
            "n": mn,
            "prev_month_db": prev_month_item["db"] if prev_month_item else "--",
            "prev_month_date": prev_month_item["ngay"][:5] if prev_month_item else "--",
            "cham_roi_rate": round(m_cham_repeat / max(1, m_repeat_total) * 100, 1),
            "bo_roi_rate": round(m_bo_repeat / max(1, m_repeat_total) * 100, 1),
            "cham_top": [{"cham": k, "so_lan": v, "ty_le": round(v / max(1, mn) * 100, 1)} for k, v in m_cham.most_common(10)],
            "bo_top": [{"bo": k, "so_lan": v, "ty_le": round(v / max(1, mn) * 100, 2)} for k, v in m_bo.most_common(8)],
            "de_top": [{"so": k, "so_lan": v} for k, v in m_de.most_common(6)],
            "recent": [{"ngay": x["ngay"], "db": x["db"], "bo": x["bo"]} for x in reversed(month_rows[-10:])],
        },
        "bang_nam": {
            "mmdd": target_date.strftime("%d/%m"),
            "n": yn,
            "same_date_history": [
                {"nam": x["year"], "ngay": x["ngay"], "thu": x["thu"], "db": x["db"], "bo": x["bo"]}
                for x in reversed(year_rows)
            ],
            "yearly_summary": yearly_summary,
        },
        "cham_combined": cham_combined,
        "bo_combined": bo_combined[:10],
        "bac_nho_10y": bac_nho_10y,
        "backtest_200": backtest_200,
    }


def compute_soi_cau_de(fallback_records):
    """Phân tích Soi Cầu Đề trên dữ liệu 600 ngày."""
    recs = fallback_records
    if os.path.exists(JSON_600_PATH):
        try:
            with open(JSON_600_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if loaded:
                recs = loaded
        except Exception:
            pass

    chrono = list(reversed(recs))
    n = len(chrono)
    if n < 2:
        return {}

    de_list = [r["prizes"]["ĐB"][0][-2:] for r in chrono]
    de_counter = Counter(de_list)
    cham_counter = Counter()
    tong_counter = Counter()
    for d in de_list:
        for ch in set(d):
            cham_counter[ch] += 1
        tong_counter[str((int(d[0]) + int(d[1])) % 10)] += 1

    # Gan Đề (00-99) trên 600 ngày
    de_gan = []
    for i in range(100):
        s = f"{i:02d}"
        cur = n
        for idx in range(n):
            if de_list[n - 1 - idx] == s:
                cur = idx
                break
        last_i = -1
        mg = 0
        for idx, val in enumerate(de_list):
            if val == s:
                mg = max(mg, idx - last_i - 1)
                last_i = idx
        mg = max(mg, n - 1 - last_i)
        de_gan.append({"so": s, "gan": cur, "max_gan": mg, "so_lan": de_counter.get(s, 0)})

    top_de_freq = [
        {"so": k, "so_lan": v, "ty_le": round(v / n * 100, 2)}
        for k, v in de_counter.most_common(12)
    ]
    top_de_gan = sorted(de_gan, key=lambda x: x["gan"], reverse=True)[:12]

    # Bạc nhớ Đề trên 600 ngày (sau khi ĐB == latest_de)
    latest_de = de_list[-1]
    bn_de_next = Counter()
    bn_cham_next = Counter()
    bn_tong_next = Counter()
    bn_n = 0
    for k in range(n - 1):
        if de_list[k] == latest_de:
            bn_n += 1
            nxt = de_list[k + 1]
            bn_de_next[nxt] += 1
            for ch in set(nxt):
                bn_cham_next[ch] += 1
            bn_tong_next[str((int(nxt[0]) + int(nxt[1])) % 10)] += 1

    # Quét Cầu Đề 2 số (Song thủ Đề & Bạch thủ Đề) + Cầu Chạm Đề trên 600 ngày
    all_digits = []
    labels = None
    for r in chrono:
        d, lbl = extract_positions(r)
        if labels is None:
            labels = lbl
        all_digits.append(d)

    M = len(labels) if labels else 0
    bridges_de = []
    bridges_cham = []

    def short_d(s):
        return s[:5] if len(s) >= 5 else s

    if M > 0:
        # 1. Cầu Chạm Đề (107 vị trí)
        for i in range(M):
            if len(all_digits[-1]) <= i:
                continue
            cur_c = 0
            hits_c = 0
            days_c = 0
            for k in range(n - 1):
                if len(all_digits[k]) <= i:
                    cur_c = 0
                    continue
                days_c += 1
                ch = all_digits[k][i]
                h = ch in de_list[k + 1]
                if h:
                    hits_c += 1
                cur_c = cur_c + 1 if h else 0
            if cur_c >= 1:
                trace_start = max(0, min(n - 1 - cur_c, n - 21))
                trace = []
                for k in range(n - 2, trace_start - 1, -1):
                    ch = all_digits[k][i]
                    nxt = de_list[k + 1]
                    trace.append({
                        "ngay_soi": short_d(chrono[k]["ngay"]),
                        "cham": ch,
                        "ngay_ve": short_d(chrono[k + 1]["ngay"]),
                        "de_ve": nxt,
                        "trung": ch in nxt,
                    })
                bridges_cham.append({
                    "vi_tri": labels[i],
                    "thong": cur_c,
                    "du_bao": all_digits[-1][i],
                    "ty_le": round(hits_c / max(1, days_c) * 100, 1),
                    "trace": trace,
                })
        bridges_cham.sort(key=lambda x: (x["thong"], x["ty_le"]), reverse=True)

        # 2. Cầu Đề theo Bộ (15 Bộ Đề chuẩn bóng dương 0-5, 1-6, 2-7, 3-8, 4-9)
        def get_bo_de(s2):
            a0 = min(int(s2[0]), (int(s2[0]) + 5) % 10)
            b0 = min(int(s2[1]), (int(s2[1]) + 5) % 10)
            return f"{min(a0, b0)}{max(a0, b0)}"

        def get_bo_nums(bo_code):
            x, y = int(bo_code[0]), int(bo_code[1])
            xs = {x, (x + 5) % 10}
            ys = {y, (y + 5) % 10}
            nums = set()
            for a in xs:
                for b in ys:
                    nums.add(f"{a}{b}")
                    nums.add(f"{b}{a}")
            return sorted(nums)

        de_bo_list = [get_bo_de(d) for d in de_list]
        bo_counter = Counter(de_bo_list)
        all_15_bo = sorted({get_bo_de(f"{i:02d}") for i in range(100)})
        bo_stats = []
        for bo in all_15_bo:
            cur_g = n
            for idx in range(n):
                if de_bo_list[n - 1 - idx] == bo:
                    cur_g = idx
                    break
            bo_stats.append({
                "bo": bo,
                "so_lan": bo_counter.get(bo, 0),
                "gan": cur_g,
                "dan_so": ", ".join(get_bo_nums(bo)),
            })
        bo_stats.sort(key=lambda x: x["so_lan"], reverse=True)

        bridges_bo = []
        for i in range(M):
            for j in range(i + 1, M):
                if len(all_digits[-1]) <= max(i, j):
                    continue
                cur_bo = 0
                hits_bo = 0
                days_p = 0
                for k in range(n - 1):
                    if len(all_digits[k]) <= max(i, j):
                        cur_bo = 0
                        continue
                    days_p += 1
                    bo_k = get_bo_de(all_digits[k][i] + all_digits[k][j])
                    h = (de_bo_list[k + 1] == bo_k)
                    if h:
                        hits_bo += 1
                    cur_bo = cur_bo + 1 if h else 0
                if cur_bo >= 2:
                    bo_pred = get_bo_de(all_digits[-1][i] + all_digits[-1][j])
                    trace_start = max(0, min(n - 1 - cur_bo, n - 21))
                    trace = []
                    for k in range(n - 2, trace_start - 1, -1):
                        bo_k = get_bo_de(all_digits[k][i] + all_digits[k][j])
                        nxt = de_list[k + 1]
                        trace.append({
                            "ngay_soi": short_d(chrono[k]["ngay"]),
                            "bo_soi": f"Bộ {bo_k}",
                            "ngay_ve": short_d(chrono[k + 1]["ngay"]),
                            "de_ve": nxt,
                            "trung": de_bo_list[k + 1] == bo_k,
                        })
                    bridges_bo.append({
                        "vi_tri_1": labels[i],
                        "vi_tri_2": labels[j],
                        "thong": cur_bo,
                        "du_bao": f"Bộ {bo_pred}",
                        "dan_so": ", ".join(get_bo_nums(bo_pred)),
                        "ty_le": round(hits_bo / max(1, days_p) * 100, 1),
                        "trace": trace,
                    })
        bridges_bo.sort(key=lambda x: (x["thong"], x["ty_le"]), reverse=True)

    return {
        "count": n,
        "oldest_date": chrono[0]["ngay"],
        "newest_date": chrono[-1]["ngay"],
        "latest_de": latest_de,
        "latest_bo": get_bo_de(latest_de),
        "top_de_freq": top_de_freq,
        "top_de_gan": top_de_gan,
        "bo_stats": bo_stats,
        "cham_freq": [{"cham": str(d), "so_lan": cham_counter.get(str(d), 0)} for d in range(10)],
        "tong_freq": [{"tong": str(d), "so_lan": tong_counter.get(str(d), 0)} for d in range(10)],
        "bac_nho_de": {
            "n": bn_n,
            "de_top": [{"so": k, "so_lan": v, "ty_le": round(v / max(1, bn_n) * 100, 1)} for k, v in bn_de_next.most_common(10)],
            "cham_top": [{"cham": k, "so_lan": v, "ty_le": round(v / max(1, bn_n) * 100, 1)} for k, v in bn_cham_next.most_common(5)],
            "tong_top": [{"tong": k, "so_lan": v, "ty_le": round(v / max(1, bn_n) * 100, 1)} for k, v in bn_tong_next.most_common(5)],
        },
        "bridges_cham": bridges_cham[:20],
        "bridges_bo": bridges_bo[:25],
    }


def compute_stats_and_bridges(records):
    # records is newest -> oldest
    chrono = list(reversed(records))
    n_days = len(chrono)

    db_2_counter = Counter()
    loto_counter = Counter()
    dau_counter = Counter()
    duoi_counter = Counter()
    day_sets = []
    day_counters = []

    for r in chrono:
        db_list = r.get("prizes", {}).get("ĐB", [])
        if db_list and len(db_list[0]) >= 2:
            de2 = db_list[0][-2:]
            db_2_counter[de2] += 1
            dau_counter[de2[0]] += 1
            duoi_counter[de2[1]] += 1
        s = set()
        dc = Counter()
        for nums in r.get("prizes", {}).values():
            for n in nums:
                if len(n) >= 2:
                    two = n[-2:]
                    loto_counter[two] += 1
                    s.add(two)
                    dc[two] += 1
        day_sets.append(s)
        day_counters.append(dc)

    def short_date(d_str):
        return d_str[:5] if len(d_str) >= 5 else d_str

    def format_hits(pair, dc):
        parts = []
        for x in dict.fromkeys(pair):
            cnt = dc.get(x, 0)
            if cnt > 0:
                parts.append(f"{x} ({cnt} nháy)")
        return ", ".join(parts) if parts else "Gãy"

    # Full 00-99 table
    number_table = []
    for i in range(100):
        s = f"{i:02d}"
        # current gan (from newest)
        cur_gan = n_days
        for idx in range(n_days):
            if s in day_sets[n_days - 1 - idx]:
                cur_gan = idx
                break
        # max gan in chrono
        last_i = -1
        mg = 0
        for idx, ds in enumerate(day_sets):
            if s in ds:
                mg = max(mg, idx - last_i - 1)
                last_i = idx
        mg = max(mg, n_days - 1 - last_i)
        number_table.append({
            "so": s,
            "loto_lan": loto_counter.get(s, 0),
            "de_lan": db_2_counter.get(s, 0),
            "gan_hien_tai": cur_gan,
            "gan_cuc_dai": mg,
        })

    top_gan = sorted(number_table, key=lambda x: x["gan_hien_tai"], reverse=True)[:10]

    # Switch bridge formulas, continuation rates, Pascal & Bac nho to 600 draws
    recs_600 = list(records)
    if os.path.exists(JSON_600_PATH):
        try:
            with open(JSON_600_PATH, "r", encoding="utf-8") as f:
                loaded_600 = json.load(f)
            if loaded_600:
                existing_dates = {r["ngay"] for r in loaded_600}
                extra_new = [r for r in records if r["ngay"] not in existing_dates]
                recs_600 = (extra_new + loaded_600)[:600]
        except Exception:
            pass
    chrono = list(reversed(recs_600))
    n_days = len(chrono)
    day_sets = []
    day_counters = []
    for r in chrono:
        s = set()
        dc = Counter()
        for nums in r.get("prizes", {}).values():
            for num in nums:
                if len(num) >= 2:
                    two = num[-2:]
                    s.add(two)
                    dc[two] += 1
        day_sets.append(s)
        day_counters.append(dc)

    # Pascal analysis
    bt_hits = 0
    st_hits = 0
    pascal_recent = []
    for i in range(n_days - 1):
        r0 = chrono[i]
        r1 = chrono[i + 1]
        db0 = r0["prizes"]["ĐB"][0]
        g10 = r0["prizes"]["G1"][0]
        ab, _ = pascal_steps(db0, g10)
        ba = ab[::-1]
        h_bt = ab in day_sets[i + 1]
        h_st = h_bt or (ba in day_sets[i + 1])
        if h_bt:
            bt_hits += 1
        if h_st:
            st_hits += 1
        if i >= n_days - 16:
            hits_txt = format_hits([ab, ba], day_counters[i + 1])
            pascal_recent.append({
                "ngay_tinh": short_date(r0["ngay"]),
                "db_g1": f"{db0} + {g10}",
                "cap": f"{ab} - {ba}",
                "ngay_kq": short_date(r1["ngay"]),
                "ket_qua": f"Ăn Bạch thủ ({hits_txt})" if h_bt else (f"Ăn Lộn ({hits_txt})" if h_st else "Gãy"),
            })
    pascal_recent.reverse()

    # Pascal 3-day frame (Khung 3 ngày) analysis
    k3n_total = max(0, n_days - 3)
    k3n_st_n1 = k3n_st_n2 = k3n_st_n3 = k3n_st_miss = 0
    k3n_bt_hits = 0
    k3n_recent = []

    for i in range(n_days - 1):
        r0 = chrono[i]
        db0 = r0["prizes"]["ĐB"][0]
        g10 = r0["prizes"]["G1"][0]
        ab, _ = pascal_steps(db0, g10)
        ba = ab[::-1]
        pair = [ab, ba]

        # Check days 1, 2, 3
        d_hits = []
        d_bt = []
        for offset in (1, 2, 3):
            if i + offset < n_days:
                d_hits.append(format_hits(pair, day_counters[i + offset]))
                d_bt.append(ab in day_sets[i + offset])
            else:
                d_hits.append("Chờ")
                d_bt.append(False)

        # Complete frame stats (only when all 3 days exist)
        if i + 3 < n_days:
            if d_hits[0] != "Gãy":
                k3n_st_n1 += 1
            elif d_hits[1] != "Gãy":
                k3n_st_n2 += 1
            elif d_hits[2] != "Gãy":
                k3n_st_n3 += 1
            else:
                k3n_st_miss += 1
            if any(d_bt):
                k3n_bt_hits += 1

        if i >= n_days - 21:
            if d_hits[0] != "Gãy" and d_hits[0] != "Chờ":
                status = f"Ăn Ngày 1 ({short_date(chrono[i+1]['ngay'])}: {d_hits[0]})"
            elif d_hits[1] != "Gãy" and d_hits[1] != "Chờ":
                status = f"Ăn Ngày 2 ({short_date(chrono[i+2]['ngay'])}: {d_hits[1]})"
            elif d_hits[2] != "Gãy" and d_hits[2] != "Chờ":
                status = f"Ăn Ngày 3 ({short_date(chrono[i+3]['ngay'])}: {d_hits[2]})"
            elif "Chờ" in d_hits:
                waiting_day = d_hits.index("Chờ") + 1
                status = f"Đang nuôi (chờ N{waiting_day})"
            else:
                status = "Gãy khung"

            k3n_recent.append({
                "ngay_tinh": short_date(r0["ngay"]),
                "db_g1": f"{db0}+{g10}",
                "cap": f"{ab}-{ba}",
                "ket_qua": status,
            })
    k3n_recent.reverse()

    k3n_st_hits = k3n_st_n1 + k3n_st_n2 + k3n_st_n3

    latest_db = chrono[-1]["prizes"]["ĐB"][0]
    latest_g1 = chrono[-1]["prizes"]["G1"][0]
    latest_ab, latest_steps = pascal_steps(latest_db, latest_g1)
    pascal_data = {
        "ngay": chrono[-1]["ngay"],
        "db": latest_db,
        "g1": latest_g1,
        "bach_thu": latest_ab,
        "song_thu": f"{latest_ab} - {latest_ab[::-1]}",
        "steps": latest_steps,
        "bt_rate": round(bt_hits / max(1, n_days - 1) * 100, 2),
        "st_rate": round(st_hits / max(1, n_days - 1) * 100, 2),
        "bt_hits": bt_hits,
        "st_hits": st_hits,
        "total_tests": max(0, n_days - 1),
        "recent": pascal_recent,
        "k3n": {
            "total": k3n_total,
            "st_hits": k3n_st_hits,
            "st_rate": round(k3n_st_hits / max(1, k3n_total) * 100, 2),
            "n1": k3n_st_n1,
            "n2": k3n_st_n2,
            "n3": k3n_st_n3,
            "miss": k3n_st_miss,
            "bt_hits": k3n_bt_hits,
            "bt_rate": round(k3n_bt_hits / max(1, k3n_total) * 100, 2),
            "recent": k3n_recent,
        },
    }

    # Position bridges (107 positions)
    all_digits = []
    labels = None
    for r in chrono:
        d, lbl = extract_positions(r)
        if labels is None:
            labels = lbl
        all_digits.append(d)

    M = len(labels) if labels else 0
    active_st = []
    st_streak_hits = Counter()
    st_streak_total = Counter()
    bt_streak_hits = Counter()
    bt_streak_total = Counter()

    if M > 0 and n_days >= 2:
        for i in range(M):
            for j in range(i + 1, M):
                if len(all_digits[n_days - 1]) <= max(i, j):
                    continue
                # Track empirical continuation rates across all 200 days for this pair
                cur_s = 0
                cur_b1 = 0
                cur_b2 = 0
                pair_st_hits = 0
                pair_b1_hits = 0
                pair_b2_hits = 0
                pair_days = 0
                for k in range(n_days - 1):
                    if len(all_digits[k]) <= max(i, j):
                        cur_s = cur_b1 = cur_b2 = 0
                        continue
                    pair_days += 1
                    c1 = all_digits[k][i] + all_digits[k][j]
                    c2 = all_digits[k][j] + all_digits[k][i]
                    h_b1 = c1 in day_sets[k + 1]
                    h_b2 = c2 in day_sets[k + 1]
                    h_st = h_b1 or h_b2
                    if h_st:
                        pair_st_hits += 1
                    if h_b1:
                        pair_b1_hits += 1
                    if h_b2:
                        pair_b2_hits += 1
                    if cur_s >= 5:
                        st_streak_total[cur_s] += 1
                        if h_st:
                            st_streak_hits[cur_s] += 1
                    if cur_b1 >= 4:
                        bt_streak_total[cur_b1] += 1
                        if h_b1:
                            bt_streak_hits[cur_b1] += 1
                    if cur_b2 >= 4:
                        bt_streak_total[cur_b2] += 1
                        if h_b2:
                            bt_streak_hits[cur_b2] += 1
                    cur_s = cur_s + 1 if h_st else 0
                    cur_b1 = cur_b1 + 1 if h_b1 else 0
                    cur_b2 = cur_b2 + 1 if h_b2 else 0

                s_st = cur_s
                bt_1 = cur_b1
                bt_2 = cur_b2
                bt_max = max(bt_1, bt_2)
                if s_st >= 6 or bt_max >= 5:
                    p1 = all_digits[n_days - 1][i] + all_digits[n_days - 1][j]
                    p2 = all_digits[n_days - 1][j] + all_digits[n_days - 1][i]
                    bt_dir = 1 if bt_1 >= bt_2 else 2
                    bt_pred = p1 if bt_dir == 1 else p2
                    bt_199_hits = pair_b1_hits if bt_dir == 1 else pair_b2_hits
                    trace_start = max(0, min(n_days - 1 - max(s_st, bt_max), n_days - 31))
                    trace = []
                    for k in range(n_days - 2, trace_start - 1, -1):
                        if len(all_digits[k]) <= max(i, j):
                            continue
                        c1 = all_digits[k][i] + all_digits[k][j]
                        c2 = all_digits[k][j] + all_digits[k][i]
                        bt_num = c1 if bt_dir == 1 else c2
                        trace.append({
                            "ngay_soi": short_date(chrono[k]["ngay"]),
                            "so_ghep": f"{c1}-{c2}",
                            "bach_thu": bt_num,
                            "ngay_ve": short_date(chrono[k + 1]["ngay"]),
                            "ve_so": format_hits([c1, c2], day_counters[k + 1]),
                            "ve_bt": format_hits([bt_num], day_counters[k + 1]),
                        })
                    active_st.append({
                        "thong": s_st,
                        "bt_max": bt_max,
                        "bt_pred": bt_pred,
                        "vi_tri_1": labels[i],
                        "vi_tri_2": labels[j],
                        "du_bao": f"{p1} - {p2}",
                        "bt_1": bt_1,
                        "bt_2": bt_2,
                        "bt_info": f"{p1}: {bt_1}n | {p2}: {bt_2}n",
                        "st_199_hits": pair_st_hits,
                        "st_199_total": pair_days,
                        "st_199_rate": round(pair_st_hits / max(1, pair_days) * 100, 1),
                        "bt_199_hits": bt_199_hits,
                        "bt_199_rate": round(bt_199_hits / max(1, pair_days) * 100, 1),
                        "trace": trace,
                    })

    top_by_st = sorted(active_st, key=lambda x: (x["thong"], x["bt_max"]), reverse=True)[:25]
    top_by_bt = sorted(active_st, key=lambda x: (x["bt_max"], x["thong"]), reverse=True)[:25]
    seen_keys = set()
    merged_st = []
    for item in top_by_st + top_by_bt:
        key = (item["vi_tri_1"], item["vi_tri_2"])
        if key not in seen_keys:
            seen_keys.add(key)
            s = item["thong"]
            b = item["bt_max"]
            st_t = st_streak_total.get(s, 0)
            st_h = st_streak_hits.get(s, 0)
            item["next_st_pct"] = round(st_h / st_t * 100, 1) if st_t >= 5 else item["st_199_rate"]
            item["next_st_detail"] = (
                f"{st_h}/{st_t} lần thông {s}n chạy tiếp ngày {s+1} (600n)"
                if st_t >= 5
                else f"Cặp này ăn {item['st_199_hits']}/{item['st_199_total']} ngày ({item['st_199_total']}n)"
            )
            bt_t = bt_streak_total.get(b, 0)
            bt_h = bt_streak_hits.get(b, 0)
            item["next_bt_pct"] = round(bt_h / bt_t * 100, 1) if bt_t >= 5 else item["bt_199_rate"]
            item["next_bt_detail"] = (
                f"{bt_h}/{bt_t} lần thông {b}n chạy tiếp ngày {b+1} (600n)"
                if bt_t >= 5
                else f"Chiều {item['bt_pred']} ăn {item['bt_199_hits']}/{item['st_199_total']} ngày ({item['st_199_total']}n)"
            )
            merged_st.append(item)
    merged_st.sort(key=lambda x: (x["thong"], x["bt_max"]), reverse=True)

    # Cầu đối xứng (49 cầu theo quy luật 1 giải & giải 7)
    sym_by_day = [extract_symmetric_groups(r) for r in chrono]
    bridges_sym = []
    if n_days >= 2 and sym_by_day[-1]:
        sym_maps = [{name: (pair, raw) for name, pair, raw in day_list} for day_list in sym_by_day]
        sym_streak_hits = Counter()
        sym_streak_total = Counter()
        for name, _, _ in sym_by_day[-1]:
            cur_s = 0
            for k in range(n_days - 1):
                if name in sym_maps[k]:
                    pair, _ = sym_maps[k][name]
                    h = pair[0] in day_sets[k + 1] or pair[1] in day_sets[k + 1]
                    sym_streak_total[cur_s] += 1
                    if h:
                        sym_streak_hits[cur_s] += 1
                    cur_s = cur_s + 1 if h else 0
                else:
                    cur_s = 0

        for name, latest_pair, latest_raw in sym_by_day[-1]:
            # Current Song Thủ streak
            s_sym = 0
            t = n_days - 2
            while t >= 0 and name in sym_maps[t]:
                pair, _ = sym_maps[t][name]
                if pair[0] in day_sets[t + 1] or pair[1] in day_sets[t + 1]:
                    s_sym += 1
                    t -= 1
                else:
                    break
            # Current Bạch Thủ streaks (thuận pair[0] & đảo pair[1])
            bt_1 = 0
            t1 = n_days - 2
            while t1 >= 0 and name in sym_maps[t1]:
                pair, _ = sym_maps[t1][name]
                if pair[0] in day_sets[t1 + 1]:
                    bt_1 += 1
                    t1 -= 1
                else:
                    break
            bt_2 = 0
            t2 = n_days - 2
            while t2 >= 0 and name in sym_maps[t2]:
                pair, _ = sym_maps[t2][name]
                if pair[1] in day_sets[t2 + 1]:
                    bt_2 += 1
                    t2 -= 1
                else:
                    break
            # Overall hit rate across 199 days
            hits = 0
            total = 0
            for k in range(n_days - 1):
                if name in sym_maps[k]:
                    total += 1
                    pair, _ = sym_maps[k][name]
                    if pair[0] in day_sets[k + 1] or pair[1] in day_sets[k + 1]:
                        hits += 1
            ty_le = round(hits / max(1, total) * 100, 1)
            st_t = sym_streak_total.get(s_sym, 0)
            st_h = sym_streak_hits.get(s_sym, 0)
            next_st_pct = round(st_h / st_t * 100, 1) if st_t >= 10 else ty_le
            next_st_detail = (
                f"{st_h}/{st_t} lần cầu ĐX ở mốc {s_sym}n chạy tiếp ngày {s_sym+1} (600n)"
                if st_t >= 10
                else f"Cầu này ăn {hits}/{total} ngày ({total}n)"
            )
            # Trace full recent 30 days (newest -> oldest)
            bt_dir = 0 if bt_1 >= bt_2 else 1
            trace_start = max(0, min(n_days - 1 - max(s_sym, bt_1, bt_2), n_days - 31))
            trace = []
            for k in range(n_days - 2, trace_start - 1, -1):
                if name in sym_maps[k]:
                    pair, raw = sym_maps[k][name]
                    bt_num = pair[bt_dir]
                    trace.append({
                        "ngay_soi": short_date(chrono[k]["ngay"]),
                        "tu_so": raw,
                        "so_ghep": f"{pair[0]}-{pair[1]}",
                        "bach_thu": bt_num,
                        "ngay_ve": short_date(chrono[k + 1]["ngay"]),
                        "ve_so": format_hits(pair, day_counters[k + 1]),
                        "ve_bt": format_hits([bt_num], day_counters[k + 1]),
                    })
            bridges_sym.append({
                "ten_cau": name,
                "thong": s_sym,
                "tu_so": latest_raw,
                "du_bao": f"{latest_pair[0]} - {latest_pair[1]}",
                "bt_1": bt_1,
                "bt_2": bt_2,
                "bt_info": f"{latest_pair[0]}: {bt_1}n | {latest_pair[1]}: {bt_2}n",
                "hits": hits,
                "total": total,
                "ty_le": ty_le,
                "next_st_pct": next_st_pct,
                "next_st_detail": next_st_detail,
                "trace": trace,
            })
        bridges_sym.sort(key=lambda x: (x["thong"], x["ty_le"]), reverse=True)

    # Insights & % Prediction Engine (combines bridges + statistics)
    num_scores = {f"{i:02d}": 0.0 for i in range(100)}
    num_reasons = {f"{i:02d}": [] for i in range(100)}
    stat_map = {x["so"]: x for x in number_table}

    # 1. Symmetric bridges
    for b in bridges_sym:
        p1, p2 = [x.strip() for x in b["du_bao"].split("-")]
        if b["thong"] >= 1:
            pts = 6.0 * b["thong"] + max(0.0, (b["ty_le"] - 40.0) * 0.4)
            num_scores[p1] += pts
            num_scores[p2] += pts
            num_reasons[p1].append(f"ĐX {b['ten_cau']} (ST {b['thong']}n)")
            if p2 != p1:
                num_reasons[p2].append(f"ĐX {b['ten_cau']} (ST {b['thong']}n)")
        if b["bt_1"] >= 2:
            num_scores[p1] += 5.0 * b["bt_1"]
            num_reasons[p1].append(f"BT ĐX {b['ten_cau']} ({b['bt_1']}n)")
        if b["bt_2"] >= 2:
            num_scores[p2] += 5.0 * b["bt_2"]
            num_reasons[p2].append(f"BT ĐX {b['ten_cau']} ({b['bt_2']}n)")

    # 2. Position Song Thủ & Bạch Thủ bridges
    for b in merged_st:
        p1, p2 = [x.strip() for x in b["du_bao"].split("-")]
        if b["thong"] >= 6:
            pts = 2.5 * b["thong"]
            num_scores[p1] += pts
            num_scores[p2] += pts
            lbl = f"Cầu {b['vi_tri_1']}+{b['vi_tri_2']} (ST {b['thong']}n)"
            num_reasons[p1].append(lbl)
            if p2 != p1:
                num_reasons[p2].append(lbl)
        if b["bt_1"] >= 5:
            num_scores[p1] += 4.0 * b["bt_1"]
            num_reasons[p1].append(f"BT {b['vi_tri_1']}+{b['vi_tri_2']} ({b['bt_1']}n)")
        if b["bt_2"] >= 5:
            num_scores[p2] += 4.0 * b["bt_2"]
            num_reasons[p2].append(f"BT {b['vi_tri_2']}+{b['vi_tri_1']} ({b['bt_2']}n)")

    # 3. Pascal bridge
    p_bt = latest_ab
    p_rev = latest_ab[::-1]
    num_scores[p_bt] += 12.0
    num_reasons[p_bt].append(f"Pascal BT ({pascal_data['k3n']['st_rate']}% K3N)")
    if p_rev != p_bt:
        num_scores[p_rev] += 8.0
        num_reasons[p_rev].append(f"Pascal lộn ({pascal_data['k3n']['st_rate']}% K3N)")

    # 4. Statistical signals: frequency, gan, Đề rơi, bạc nhớ
    latest_de2 = latest_db[-2:]
    latest_g1_2 = latest_g1[-2:]
    de_fall_hits = sum(
        1 for i in range(n_days - 1)
        if chrono[i]["prizes"]["ĐB"][0][-2:] in day_sets[i + 1]
    )
    de_fall_rate = round(de_fall_hits / max(1, n_days - 1) * 100, 1)

    num_scores[latest_de2] += 8.0
    num_reasons[latest_de2].append(f"Đề rơi lại lô ({de_fall_rate}%)")
    num_scores[latest_g1_2] += 5.0
    num_reasons[latest_g1_2].append("G1 rơi lại lô")

    bac_nho_counter = Counter()
    bac_nho_n = 0
    for i in range(n_days - 1):
        if chrono[i]["prizes"]["ĐB"][0][-2:] == latest_de2:
            bac_nho_n += 1
            bac_nho_counter.update(day_sets[i + 1])
    bac_nho_top = [
        {"so": k, "so_lan": v, "ty_le": round(v / max(1, bac_nho_n) * 100, 1)}
        for k, v in bac_nho_counter.most_common(6)
    ]
    for item in bac_nho_top[:5]:
        s = item["so"]
        num_scores[s] += 6.0
        num_reasons[s].append(f"Bạc nhớ ĐB {latest_de2} ({item['so_lan']}/{bac_nho_n} lần)")

    for s, st_info in stat_map.items():
        if st_info["loto_lan"] >= 64:
            num_scores[s] += 7.0
            num_reasons[s].append(f"Tần suất cao ({st_info['loto_lan']} lần)")
        if 10 <= st_info["gan_hien_tai"] <= 18:
            num_scores[s] += 5.0
            num_reasons[s].append(f"Gan {st_info['gan_hien_tai']}n (max {st_info['gan_cuc_dai']}n)")

    # 5. Tham khảo Internet (Ketqua16, Rồng Bạch Kim, Soicauxsmb.me)
    try:
        tk_data = fetch_tham_khao_online(force=False) or {}
    except Exception:
        tk_data = {}
    for item in (tk_data.get("ketqua16", {}).get("bach_thu") or [])[:8]:
        for num in re.findall(r"\b\d{2}\b", item.get("cap", "")):
            if num in num_scores:
                num_scores[num] += 5.0 + min(4.0, item.get("so_lan", 1) * 0.8)
                num_reasons[num].append(f"KQ16 BT ({item.get('so_lan', 1)} lần)")
    for item in (tk_data.get("ketqua16", {}).get("song_thu") or [])[:6]:
        for num in re.findall(r"\b\d{2}\b", item.get("cap", "")):
            if num in num_scores:
                num_scores[num] += 4.0
                num_reasons[num].append("KQ16 ST")
    for item in (tk_data.get("rongbachkim") or [])[:12]:
        pts_rbk = 7.0 if item.get("loai") == "2 Nháy" else 5.0
        for num in re.findall(r"\b\d{2}\b", item.get("cap", "")):
            if num in num_scores:
                num_scores[num] += pts_rbk
                num_reasons[num].append(f"RBK {item.get('loai')} ({item.get('ngay', 0)}n)")
    for ct in (tk_data.get("soicauxsmb_cao_thu") or [])[:6]:
        for num in re.findall(r"\b\d{2}\b", ct.get("btl", "")):
            if num in num_scores:
                num_scores[num] += 6.0
                num_reasons[num].append(f"Cao thủ {ct.get('ten')} BTL")
        for num in re.findall(r"\b\d{2}\b", ct.get("stl", "")):
            if num in num_scores:
                num_scores[num] += 3.5
                num_reasons[num].append(f"Cao thủ {ct.get('ten')} STL")

    max_raw_score = max(num_scores.values()) if num_scores else 1.0
    if max_raw_score <= 0:
        max_raw_score = 1.0

    # Bạc nhớ chi tiết cho từng số 00-99 (tính trước để gắn % bạc nhớ vào Nhận định)
    latest_lotos_set = day_sets[-1] if day_sets else set()
    loto_follow_list = []
    global_loto_rules = []
    all_loto_lookup = {}
    best_bn_for_num = {}
    for idx_x in range(100):
        x = f"{idx_x:02d}"
        x_days = 0
        y_counter = Counter()
        for i in range(n_days - 1):
            if x in day_sets[i]:
                x_days += 1
                y_counter.update(day_sets[i + 1])
        if x_days > 0:
            top5 = [
                {"so": y, "so_lan": cnt, "tong": x_days, "ty_le": round(cnt / x_days * 100, 1)}
                for y, cnt in y_counter.most_common(5)
            ]
            all_loto_lookup[x] = top5
            if x_days >= max(25, n_days // 8):
                for item in top5[:3]:
                    rule = {
                        "tu_lo": x,
                        "keo_theo": item["so"],
                        "so_lan": item["so_lan"],
                        "tong_lan": x_days,
                        "ty_le": item["ty_le"],
                        "kich_hoat": x in latest_lotos_set,
                    }
                    global_loto_rules.append(rule)
                    if x in latest_lotos_set:
                        loto_follow_list.append(rule)
                        y_target = item["so"]
                        if y_target not in best_bn_for_num or item["ty_le"] > best_bn_for_num[y_target]["ty_le"]:
                            best_bn_for_num[y_target] = {
                                "ty_le": item["ty_le"],
                                "text": f"Lô {x}→{y_target}: {item['ty_le']}%",
                            }

    for item in bac_nho_top:
        s = item["so"]
        if s not in best_bn_for_num or item["ty_le"] > best_bn_for_num[s]["ty_le"]:
            best_bn_for_num[s] = {
                "ty_le": item["ty_le"],
                "text": f"ĐB {latest_de2}→{s}: {item['ty_le']}%",
            }

    top_bt_picks = []
    for s, sc in sorted(num_scores.items(), key=lambda x: (x[1], stat_map[x[0]]["loto_lan"]), reverse=True)[:10]:
        conf_pct = round(min(94.0, 52.0 + (sc / max_raw_score) * 40.0), 1)
        st_info = stat_map[s]
        bn_entry = best_bn_for_num.get(s)
        top_bt_picks.append({
            "so": s,
            "ti_le_hoi_tu": conf_pct,
            "ti_le_bac_nho": bn_entry["ty_le"] if bn_entry else round(st_info["loto_lan"] / max(1, n_days) * 100, 1),
            "bac_nho_chi_tiet": bn_entry["text"] if bn_entry else f"Tần suất {st_info['loto_lan']}/{n_days}n",
            "diem": round(sc, 1),
            "tan_suat": st_info["loto_lan"],
            "gan": st_info["gan_hien_tai"],
            "ly_do": " • ".join(dict.fromkeys(num_reasons[s])) or "Thống kê ổn định",
        })

    # Top 10 Song Thủ pairs (AB - BA)
    pair_scores = []
    seen_pairs = set()
    for i in range(100):
        a = f"{i:02d}"
        b = a[::-1]
        if a == b:
            continue
        key = tuple(sorted((a, b)))
        if key in seen_pairs:
            continue
        seen_pairs.add(key)
        comb = num_scores[a] + num_scores[b]
        reasons = list(dict.fromkeys(num_reasons[a] + num_reasons[b]))[:4]
        pair_scores.append((key, comb, reasons))

    pair_scores.sort(key=lambda x: x[1], reverse=True)
    max_pair_sc = pair_scores[0][1] if pair_scores and pair_scores[0][1] > 0 else 1.0
    top_st_picks = []
    for (a, b), sc, reasons in pair_scores[:10]:
        conf_pct = round(min(95.0, 58.0 + (sc / max_pair_sc) * 35.0), 1)
        bn_a = best_bn_for_num.get(a, {}).get("ty_le", 0.0)
        bn_b = best_bn_for_num.get(b, {}).get("ty_le", 0.0)
        bn_best = max(bn_a, bn_b)
        bn_txt = best_bn_for_num[a]["text"] if bn_a >= bn_b and a in best_bn_for_num else (
            best_bn_for_num[b]["text"] if b in best_bn_for_num else "Theo tần suất cặp"
        )
        top_st_picks.append({
            "cap": f"{a} - {b}",
            "ti_le_hoi_tu": conf_pct,
            "ti_le_bac_nho": bn_best if bn_best > 0 else round((stat_map[a]["loto_lan"] + stat_map[b]["loto_lan"]) / max(1, n_days * 2) * 100, 1),
            "bac_nho_chi_tiet": bn_txt,
            "ly_do": " • ".join(reasons) or "Cân bằng tần suất",
        })

    insights_data = {
        "ky_moi_nhat": chrono[-1]["ngay"],
        "de_moi_nhat": latest_de2,
        "de_roi_rate": de_fall_rate,
        "bac_nho_n": bac_nho_n,
        "bac_nho_top": bac_nho_top,
        "top_bt": top_bt_picks,
        "top_st": top_st_picks,
        "top_sym_active": [b for b in bridges_sym if b["thong"] >= 2][:4],
    }

    # Bạc nhớ chi tiết (3 mục: Theo Đề, Lô rơi Song thủ theo Đề, Lô tô đi theo Lô tô)
    dau_de_counter = Counter()
    dau_de_n = 0
    duoi_de_counter = Counter()
    duoi_de_n = 0
    for i in range(n_days - 1):
        d2 = chrono[i]["prizes"]["ĐB"][0][-2:]
        if d2[0] == latest_de2[0]:
            dau_de_n += 1
            dau_de_counter.update(day_sets[i + 1])
        if d2[1] == latest_de2[1]:
            duoi_de_n += 1
            duoi_de_counter.update(day_sets[i + 1])

    # 2. Lô rơi Song thủ theo Đề (AB - BA)
    de_roi_st_hits = 0
    de_roi_recent = []
    for i in range(n_days - 1):
        d2 = chrono[i]["prizes"]["ĐB"][0][-2:]
        d2_rev = d2[::-1]
        h_st = (d2 in day_sets[i + 1]) or (d2_rev in day_sets[i + 1])
        if h_st:
            de_roi_st_hits += 1
        if i >= n_days - 16:
            hits_txt = format_hits([d2, d2_rev], day_counters[i + 1])
            de_roi_recent.append({
                "ngay_soi": short_date(chrono[i]["ngay"]),
                "cap": f"{d2} - {d2_rev}",
                "ngay_kq": short_date(chrono[i + 1]["ngay"]),
                "ket_qua": hits_txt,
            })
    de_roi_recent.reverse()

    # Top Song thủ pairs after ĐB == latest_de2
    st_after_de = []
    seen_st_de = set()
    for i in range(100):
        a = f"{i:02d}"
        b = a[::-1]
        key = tuple(sorted((a, b)))
        if key in seen_st_de:
            continue
        seen_st_de.add(key)
        cnt = 0
        for idx_d in range(n_days - 1):
            if chrono[idx_d]["prizes"]["ĐB"][0][-2:] == latest_de2:
                if a in day_sets[idx_d + 1] or b in day_sets[idx_d + 1]:
                    cnt += 1
        if cnt > 0:
            st_after_de.append({
                "cap": f"{key[0]} - {key[1]}",
                "so_lan": cnt,
                "ty_le": round(cnt / max(1, bac_nho_n) * 100, 1),
            })
    st_after_de.sort(key=lambda x: (x["so_lan"], x["ty_le"]), reverse=True)

    # 3. Bạc nhớ Lô tô đi theo Lô tô (đã tính ở trên, sắp xếp lại)
    loto_follow_list.sort(key=lambda r: (r["ty_le"], r["so_lan"]), reverse=True)
    global_loto_rules.sort(key=lambda r: (r["ty_le"], r["so_lan"]), reverse=True)

    # Bảng tra cứu Bạc nhớ theo bất kỳ số Đề nào (00-99) trong 200 ngày
    all_de_lookup = {}
    for idx_d in range(100):
        d_str = f"{idx_d:02d}"
        d_days = 0
        dy_counter = Counter()
        for i in range(n_days - 1):
            if chrono[i]["prizes"]["ĐB"][0][-2:] == d_str:
                d_days += 1
                dy_counter.update(day_sets[i + 1])
        if d_days > 0:
            all_de_lookup[d_str] = {
                "tong": d_days,
                "top": [
                    {"so": y, "so_lan": cnt, "ty_le": round(cnt / d_days * 100, 1)}
                    for y, cnt in dy_counter.most_common(6)
                ],
            }

    bac_nho_data = {
        "ngay": short_date(chrono[-1]["ngay"]),
        "de": latest_de2,
        "theo_de": {
            "n_de": bac_nho_n,
            "de_top": [{"so": k, "so_lan": v, "ty_le": round(v / max(1, bac_nho_n) * 100, 1)} for k, v in bac_nho_counter.most_common(12)],
            "dau_char": latest_de2[0],
            "n_dau": dau_de_n,
            "dau_top": [{"so": k, "so_lan": v, "ty_le": round(v / max(1, dau_de_n) * 100, 1)} for k, v in dau_de_counter.most_common(10)],
            "duoi_char": latest_de2[1],
            "n_duoi": duoi_de_n,
            "duoi_top": [{"so": k, "so_lan": v, "ty_le": round(v / max(1, duoi_de_n) * 100, 1)} for k, v in duoi_de_counter.most_common(10)],
        },
        "roi_song_thu_de": {
            "total": max(0, n_days - 1),
            "bt_hits": de_fall_hits,
            "bt_rate": de_fall_rate,
            "st_hits": de_roi_st_hits,
            "st_rate": round(de_roi_st_hits / max(1, n_days - 1) * 100, 1),
            "top_st_sau_de": st_after_de[:8],
            "recent": de_roi_recent,
        },
        "loto_theo_loto": loto_follow_list[:20],
        "global_loto_rules": global_loto_rules[:25],
        "all_loto_lookup": all_loto_lookup,
        "all_de_lookup": all_de_lookup,
    }

    # Soi Cầu Đề 600 ngày + Đề 10 năm (Tuần/Tháng/Năm)
    soi_cau_de_data = compute_soi_cau_de(records)
    de_10nam_data = compute_de_10nam(records)

    # Phân tích & Nhận định Đề (Chạm, Đầu, Đuôi, Tổng, Bộ số)
    de_chron_200 = [r["prizes"]["ĐB"][0][-2:] for r in chrono]
    cham_scores = {str(d): 0.0 for d in range(10)}
    cham_reasons = {str(d): [] for d in range(10)}
    for x in (de_10nam_data.get("cham_combined") or []):
        ch = x["cham"]
        cham_scores[ch] += x["pct_tong_hop"] * 1.4
        cham_reasons[ch].append(f"20n: {x['pct_tong_hop']}%")
    for b in (soi_cau_de_data.get("bridges_cham") or []):
        ch = b["du_bao"]
        cham_scores[ch] += 6.0 * b["thong"] + b["ty_le"] * 0.4
        cham_reasons[ch].append(f"Cầu {b['vi_tri']} ({b['thong']}n)")
    bn10 = de_10nam_data.get("bac_nho_10y") or {}
    for b in (bn10.get("bo_cham_top") or []):
        ch = b["cham"]
        cham_scores[ch] += b["ty_le"] * 0.65
        cham_reasons[ch].append(f"BN Bộ {bn10.get('latest_bo')} 20n: {b['ty_le']}%")
    for b in (bn10.get("cham_top") or []):
        ch = b["cham"]
        cham_scores[ch] += b["ty_le"] * 0.45
        cham_reasons[ch].append(f"BN ĐB {latest_de2} 20n: {b['ty_le']}%")
    for b in ((soi_cau_de_data.get("bac_nho_de") or {}).get("cham_top") or []):
        ch = b["cham"]
        cham_scores[ch] += b["ty_le"] * 0.25
        cham_reasons[ch].append(f"BN 600n: {b['ty_le']}%")
    max_ch_sc = max(cham_scores.values()) or 1.0
    de_cham_picks = []
    for ch, sc in sorted(cham_scores.items(), key=lambda x: x[1], reverse=True)[:5]:
        de_cham_picks.append({
            "cham": ch,
            "ti_le": round(min(92.0, 48.0 + (sc / max_ch_sc) * 42.0), 1),
            "ly_do": " • ".join(dict.fromkeys(cham_reasons[ch])) or "Ổn định",
        })

    # Đầu ĐB & Đuôi ĐB (kết hợp tần suất 200n + gan + 10 năm)
    def score_digit_pos(is_head=True):
        scores = {}
        reasons = {}
        for d in range(10):
            ds = str(d)
            cnt_200 = (dau_counter if is_head else duoi_counter).get(ds, 0)
            gan = len(de_chron_200)
            for idx in range(len(de_chron_200)):
                val = de_chron_200[len(de_chron_200) - 1 - idx]
                if (val[0] if is_head else val[1]) == ds:
                    gan = idx
                    break
            ch_sc = cham_scores[ds]
            sc = ch_sc * 0.6 + cnt_200 * 0.9 + (min(gan, 25) * 0.6)
            scores[ds] = sc
            reasons[ds] = f"200n: {cnt_200} lần • Gan {gan}n • Chạm 10n: {round(ch_sc, 1)}"
        mx = max(scores.values()) or 1.0
        return [
            {
                "so": ds,
                "ti_le": round(min(90.0, 42.0 + (sc / mx) * 44.0), 1),
                "ly_do": reasons[ds],
            }
            for ds, sc in sorted(scores.items(), key=lambda x: x[1], reverse=True)[:5]
        ]

    de_dau_picks = score_digit_pos(True)
    de_duoi_picks = score_digit_pos(False)

    # Tổng ĐB (0-9)
    tong_scores = {str(d): 0.0 for d in range(10)}
    tong_reasons = {str(d): [] for d in range(10)}
    for x in (soi_cau_de_data.get("tong_freq") or []):
        t = x["tong"]
        tong_scores[t] += x["so_lan"] * 0.5
        tong_reasons[t].append(f"600n: {x['so_lan']} lần")
    for x in ((de_10nam_data.get("bang_tuan") or {}).get("tong_top") or []):
        t = x["tong"]
        tong_scores[t] += x["ty_le"] * 1.5
        tong_reasons[t].append(f"Tuần 20n: {x['ty_le']}%")
    for x in (bn10.get("bo_tong_top") or []):
        t = x["tong"]
        tong_scores[t] += x["ty_le"] * 1.1
        tong_reasons[t].append(f"BN Bộ {bn10.get('latest_bo')} 20n: {x['ty_le']}%")
    for x in ((soi_cau_de_data.get("bac_nho_de") or {}).get("tong_top") or []):
        t = x["tong"]
        tong_scores[t] += x["ty_le"] * 0.4
        tong_reasons[t].append(f"BN 600n: {x['ty_le']}%")
    max_t_sc = max(tong_scores.values()) or 1.0
    de_tong_picks = [
        {
            "tong": t,
            "ti_le": round(min(89.0, 44.0 + (sc / max_t_sc) * 42.0), 1),
            "ly_do": " • ".join(dict.fromkeys(tong_reasons[t])) or "Cân bằng",
        }
        for t, sc in sorted(tong_scores.items(), key=lambda x: x[1], reverse=True)[:5]
    ]

    # Bộ số Đề (kết hợp 10 năm Tuần/Tháng/Năm + Cầu Bộ 600n + gan Bộ)
    bo_scores = {}
    bo_reasons = {}
    bo_dans = {x["bo"]: x["dan_so"] for x in (soi_cau_de_data.get("bo_stats") or [])}
    for x in (de_10nam_data.get("bo_combined") or []):
        bo_key = f"Bộ {x['bo']}"
        bo_scores[bo_key] = x["pct_tong_hop"] * 2.2
        bo_reasons[bo_key] = [f"20n: {x['pct_tong_hop']}%"]
    bo_gan_map = {x["bo"]: x["gan"] for x in (soi_cau_de_data.get("bo_stats") or [])}
    for x in (bn10.get("bo_bo_top") or []):
        bo_key = f"Bộ {x['bo']}"
        bo_scores[bo_key] = bo_scores.get(bo_key, 0.0) + x["ty_le"] * 1.8
        bo_reasons.setdefault(bo_key, []).append(f"BN Bộ {bn10.get('latest_bo')} 20n: {x['ty_le']}%")
    for b_code, g_val in bo_gan_map.items():
        if g_val >= 16:
            bo_key = f"Bộ {b_code}"
            bo_scores[bo_key] = bo_scores.get(bo_key, 0.0) + min(15.0, g_val * 0.45)
            bo_reasons.setdefault(bo_key, []).append(f"Gan Bộ {g_val}n")
    for b in (soi_cau_de_data.get("bridges_bo") or []):
        bo_key = b["du_bao"]
        bo_scores[bo_key] = bo_scores.get(bo_key, 0.0) + 12.0 * b["thong"] + b["ty_le"] * 1.2
        bo_reasons.setdefault(bo_key, []).append(f"Cầu {b['vi_tri_1']}+{b['vi_tri_2']} ({b['thong']}n)")
    max_bo_sc = max(bo_scores.values()) if bo_scores else 1.0
    de_bo_picks = []
    for bo_key, sc in sorted(bo_scores.items(), key=lambda x: x[1], reverse=True)[:5]:
        bo_code = bo_key.replace("Bộ ", "")
        de_bo_picks.append({
            "bo": bo_key,
            "ti_le": round(min(92.0, 48.0 + (sc / max_bo_sc) * 42.0), 1),
            "dan_so": bo_dans.get(bo_code, ""),
            "ly_do": " • ".join(dict.fromkeys(bo_reasons[bo_key])),
        })

    # Gợi ý Dàn Đề 10 số giao thoa giữa Chạm, Đầu, Đuôi, Tổng, Bộ
    top_ch_set = {x["cham"] for x in de_cham_picks[:3]}
    top_dau_set = {x["so"] for x in de_dau_picks[:3]}
    top_duoi_set = {x["so"] for x in de_duoi_picks[:3]}
    top_tong_set = {x["tong"] for x in de_tong_picks[:3]}
    top_bo_nums = set()
    for x in de_bo_picks[:3]:
        for num in x["dan_so"].split(","):
            if num.strip():
                top_bo_nums.add(num.strip())

    bn_de_bonus = {}
    for item in (bn10.get("de_top") or []):
        bn_de_bonus[item["so"]] = bn_de_bonus.get(item["so"], 0.0) + round(item.get("ty_le", 0) * 0.35, 2)
    for item in (soi_cau_de_data.get("bac_nho_de", {}).get("de_top") or []):
        bn_de_bonus[item["so"]] = bn_de_bonus.get(item["so"], 0.0) + round(item.get("ty_le", 0) * 0.15, 2)
    for item in (tk_data.get("ketqua16", {}).get("dac_biet") or [])[:8]:
        for num in re.findall(r"\b\d{2}\b", item.get("cap", "")):
            bn_de_bonus[num] = bn_de_bonus.get(num, 0.0) + 1.5
    for ct in (tk_data.get("soicauxsmb_cao_thu") or [])[:6]:
        for num in re.findall(r"\b\d{2}\b", ct.get("db", "")):
            bn_de_bonus[num] = bn_de_bonus.get(num, 0.0) + 1.2

    dan_de_scores = []
    for i in range(100):
        s = f"{i:02d}"
        sc = bn_de_bonus.get(s, 0.0)
        if s[0] in top_ch_set or s[1] in top_ch_set:
            sc += 2.0
        if s[0] in top_dau_set:
            sc += 2.0
        if s[1] in top_duoi_set:
            sc += 2.0
        if str((int(s[0]) + int(s[1])) % 10) in top_tong_set:
            sc += 2.0
        if s in top_bo_nums:
            sc += 3.0
        dan_de_scores.append((s, round(sc, 2)))
    dan_de_scores.sort(key=lambda x: x[1], reverse=True)

    insights_data["de_analysis"] = {
        "target_label": de_10nam_data.get("target_label", ""),
        "cham": de_cham_picks,
        "dau": de_dau_picks,
        "duoi": de_duoi_picks,
        "tong": de_tong_picks,
        "bo": de_bo_picks,
        "dan_de_5": [x[0] for x in dan_de_scores[:5]],
        "dan_de_10": [x[0] for x in dan_de_scores[:10]],
        "dan_de_20": [x[0] for x in dan_de_scores[:20]],
        "dan_de_40": [x[0] for x in dan_de_scores[:40]],
        "bac_nho_10y": bn10,
        "backtest_200": de_10nam_data.get("backtest_200") or {},
    }

    return {
        "top_de": [{"so": k, "so_lan": v} for k, v in db_2_counter.most_common(10)],
        "top_loto": [{"so": k, "so_lan": v} for k, v in loto_counter.most_common(10)],
        "top_gan": [{"so": x["so"], "ngay_chua_ve": x["gan_hien_tai"]} for x in top_gan],
        "dau_de": [{"so": str(d), "so_lan": dau_counter.get(str(d), 0)} for d in range(10)],
        "duoi_de": [{"so": str(d), "so_lan": duoi_counter.get(str(d), 0)} for d in range(10)],
        "number_table": number_table,
        "pascal": pascal_data,
        "bridges_st": merged_st,
        "bridges_sym": bridges_sym,
        "insights": insights_data,
        "bac_nho": bac_nho_data,
        "soi_cau_de": soi_cau_de_data,
        "de_10nam": de_10nam_data,
    }


def load_data():
    with DATA_LOCK:
        records = []
        meta = {}
        if os.path.exists(JSON_PATH):
            with open(JSON_PATH, "r", encoding="utf-8") as f:
                records = json.load(f)
        if os.path.exists(META_PATH):
            with open(META_PATH, "r", encoding="utf-8") as f:
                meta = json.load(f)
    return records, meta


def fetch_live_today():
    """Lấy bảng kết quả trực tiếp mới nhất từ ketqua.vn/so-ket-qua (dự phòng ketqua16.net)."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    prizes = {k: [] for k in EXPECTED_COUNTS}
    ma_db = ""
    weekday = ""
    date_str = ""

    try:
        req = urllib.request.Request("https://ketqua.vn/so-ket-qua", headers=headers)
        with urllib.request.urlopen(req, timeout=12, context=ctx) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        soup = BeautifulSoup(html, "html.parser")
        book = soup.select_one(".result-book")
        if not book:
            raise RuntimeError("No .result-book on ketqua.vn")
        table = book.select_one("table")
        header_text = table.get_text(" ", strip=True)
        m_date = re.search(r"XSMB\s+(Thứ\s+\d+|Chủ\s+Nhật),\s*(\d{2}/\d{2}/\d{4})", header_text, re.I)
        if m_date:
            weekday = m_date.group(1).strip()
            date_str = m_date.group(2).strip()
        else:
            m_fb = re.search(r"(\d{2}/\d{2}/\d{4})", header_text)
            date_str = m_fb.group(1) if m_fb else datetime.datetime.now().strftime("%d/%m/%Y")
        current_prize = None
        for tr in table.select("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.select("th, td")]
            if not cells:
                continue
            first = cells[0]
            if first in EXPECTED_COUNTS:
                current_prize = first
                prizes[current_prize].extend([x for x in cells[1:] if re.fullmatch(r"\d+", x)])
            elif current_prize is not None and all(re.fullmatch(r"\d+", c) for c in cells):
                prizes[current_prize].extend(cells)
            elif len(cells) == 1 and ("ML" in first or "-" in first) and "XSMB" not in first:
                ma_db = first
    except Exception:
        # Fallback: ketqua16.net
        req2 = urllib.request.Request("https://ketqua16.net", headers=headers)
        with urllib.request.urlopen(req2, timeout=12, context=ctx) as resp2:
            html2 = resp2.read().decode("utf-8", errors="ignore")
        soup2 = BeautifulSoup(html2, "html.parser")
        tbl2 = soup2.select_one("#result_tab_mb")
        if not tbl2:
            raise RuntimeError("Không tìm thấy bảng kết quả trực tiếp")
        full_txt = tbl2.get_text(" ", strip=True)
        m16 = re.search(r"(Thứ\s+\S+|Chủ\s+nhật)\s+ngày\s+(\d{2}-\d{2}-\d{4})", full_txt, re.I)
        if m16:
            weekday = m16.group(1).strip()
            date_str = m16.group(2).replace("-", "/")
        else:
            date_str = datetime.datetime.now().strftime("%d/%m/%Y")
        label_map = {
            "Đặc biệt": "ĐB", "Giải nhất": "G1", "Giải nhì": "G2", "Giải ba": "G3",
            "Giải tư": "G4", "Giải năm": "G5", "Giải sáu": "G6", "Giải bảy": "G7",
        }
        prizes = {k: [] for k in EXPECTED_COUNTS}
        for tr in tbl2.select("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.select("th, td")]
            if len(cells) < 2:
                continue
            if cells[0] == "Ký tự":
                ma_db = cells[1]
            elif cells[0] in label_map:
                prizes[label_map[cells[0]]].extend(re.findall(r"\d+", " ".join(cells[1:])))

    total_got = sum(len(v) for v in prizes.values())
    today_str = datetime.datetime.now().strftime("%d/%m/%Y")
    is_today = (date_str == today_str)
    is_complete = all(len(prizes[k]) == EXPECTED_COUNTS[k] for k in EXPECTED_COUNTS)

    auto_synced = False
    if is_today and is_complete:
        recs, _ = load_data()
        if not recs or recs[0]["ngay"] != today_str:
            try:
                fetch_and_update_200_days()
                auto_synced = True
            except Exception:
                pass

    return {
        "ngay": date_str,
        "thu": weekday,
        "ma_db": ma_db,
        "prizes": prizes,
        "total_got": total_got,
        "is_today": is_today,
        "is_complete": is_complete,
        "auto_synced": auto_synced,
        "checked_at": datetime.datetime.now().strftime("%H:%M:%S"),
    }


_THAM_KHAO_CACHE = {"ts": 0, "data": None}


def fetch_tham_khao_online(force=False):
    """Tổng hợp số & cầu tham khảo từ các trang uy tín (ketqua16.net, soicauxsmb.me)."""
    now_ts = time.time()
    if not force and _THAM_KHAO_CACHE["data"] is not None and (now_ts - _THAM_KHAO_CACHE["ts"] < 900):
        return _THAM_KHAO_CACHE["data"]

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    def get_soup(url):
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            return BeautifulSoup(resp.read().decode("utf-8", errors="ignore"), "html.parser")

    def parse_kq16_pairs(url):
        soup = get_soup(url)
        out = []
        for tbl in soup.select("table"):
            txt = tbl.get_text(" ", strip=True)
            if "xuất hiện" in txt:
                for m in re.finditer(r"Cặp số\s+([\d\s\-]+?)\s+xuất hiện\s+(\d+)\s+lần", txt):
                    out.append({"cap": m.group(1).strip(), "so_lan": int(m.group(2))})
                if out:
                    break
        return out[:12]

    kq16_bt, kq16_st, kq16_db, cao_thu, rbk_cau, kqvn_gan = [], [], [], [], [], []
    try:
        kq16_bt = parse_kq16_pairs("https://ketqua16.net/cau-loto-bach-thu")
    except Exception:
        pass
    try:
        kq16_st = parse_kq16_pairs("https://ketqua16.net/cau-loto")
    except Exception:
        pass
    try:
        kq16_db = parse_kq16_pairs("https://ketqua16.net/cau-giai-dac-biet")
    except Exception:
        pass
    try:
        s_rbk = get_soup("https://rongbachkim.net/soi-cau-mien-bac.html")
        seen_rbk = set()
        for a in s_rbk.select("a"):
            href = a.get("href") or ""
            if "showcau" not in href:
                continue
            cap = a.get_text(" ", strip=True)
            if not re.search(r"\d{2}", cap):
                continue
            m_lim = re.search(r"limit=(\d+)", href)
            m_nhay = re.search(r"nhay=(\d+)", href)
            m_db = re.search(r"db=(\d+)", href)
            m_vt = re.search(r"vt=([^&]+)", href)
            limit_v = int(m_lim.group(1)) if m_lim else 0
            nhay_v = int(m_nhay.group(1)) if m_nhay else 1
            db_v = int(m_db.group(1)) if m_db else 0
            loai = "ĐB" if db_v == 1 else ("2 Nháy" if nhay_v >= 2 else "Lô")
            key = (cap, loai)
            if key in seen_rbk:
                continue
            seen_rbk.add(key)
            rbk_cau.append({
                "cap": cap.replace(",", " - "),
                "ngay": limit_v,
                "loai": loai,
                "vi_tri": m_vt.group(1) if m_vt else "",
            })
        rbk_cau = rbk_cau[:15]
    except Exception:
        pass
    try:
        s_me = get_soup("https://soicauxsmb.me/")
        for tbl in s_me.select("table"):
            if "CAO THỦ CHỐT SỐ" in tbl.get_text(" ", strip=True):
                for tr in tbl.select("tr")[1:9]:
                    row_txt = tr.get_text(" ", strip=True)
                    m_name = re.match(r"^([^\s]+)\s+(\d+\s*điểm)", row_txt)
                    m_btl = re.search(r"BTL:\s*([\d,]+)", row_txt)
                    m_lo = re.search(r"LÔ:\s*([\d,]+)", row_txt)
                    m_db = re.search(r"ĐB:\s*([\d,]+)", row_txt)
                    if m_name:
                        cao_thu.append({
                            "ten": m_name.group(1),
                            "diem": m_name.group(2),
                            "btl": m_btl.group(1) if m_btl else "--",
                            "stl": m_lo.group(1) if m_lo else "--",
                            "db": m_db.group(1) if m_db else "--",
                        })
                break
    except Exception:
        pass
    try:
        s_kq = get_soup("https://ketqua.vn/thong-ke/loto-gan")
        tbl_g = s_kq.select_one("table")
        if tbl_g:
            for tr in tbl_g.select("tr")[1:13]:
                cells = [c.get_text(" ", strip=True) for c in tr.select("th, td")]
                if len(cells) >= 2 and re.fullmatch(r"\d{2}", cells[0]):
                    kqvn_gan.append({
                        "so": cells[0],
                        "gan": cells[1],
                        "ngay_ve": cells[2] if len(cells) > 2 else "",
                    })
    except Exception:
        pass

    result = {
        "fetched_at": datetime.datetime.now().strftime("%d/%m/%Y %H:%M"),
        "ketqua16": {
            "bach_thu": kq16_bt,
            "song_thu": kq16_st,
            "dac_biet": kq16_db,
        },
        "rongbachkim": rbk_cau,
        "soicauxsmb_cao_thu": cao_thu,
        "ketqua_vn_gan": kqvn_gan,
    }
    _THAM_KHAO_CACHE["ts"] = now_ts
    _THAM_KHAO_CACHE["data"] = result
    return result


def auto_update_loop():
    checked_slots = set()
    while True:
        try:
            now = datetime.datetime.now()
            slot_key = now.strftime("%Y-%m-%d %H:%M")
            hm = (now.hour, now.minute)
            if hm in ((18, 35), (18, 45), (19, 5)) and slot_key not in checked_slots:
                checked_slots.add(slot_key)
                fetch_and_update_200_days()
        except Exception as e:
            print(f"[AutoUpdate] Lỗi: {e}")
        time.sleep(30)


class XSMBHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def send_json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/results":
            records, meta = load_data()
            if not records:
                try:
                    meta = fetch_and_update_200_days()
                    records, meta = load_data()
                except Exception as e:
                    self.send_json(500, {"error": str(e)})
                    return
            stats = compute_stats_and_bridges(records)
            try:
                tk = fetch_tham_khao_online(force=False)
            except Exception:
                tk = {}
            self.send_json(200, {"meta": meta, "stats": stats, "records": records, "tham_khao": tk})
            return

        if parsed.path == "/api/live":
            try:
                live = fetch_live_today()
                self.send_json(200, live)
            except Exception as e:
                self.send_json(500, {"error": str(e)})
            return

        if parsed.path == "/api/thamkhao":
            try:
                tk = fetch_tham_khao_online(force=True)
                self.send_json(200, tk)
            except Exception as e:
                self.send_json(500, {"error": str(e)})
            return

        if parsed.path == "/api/export.csv":
            if not os.path.exists(CSV_PATH):
                self.send_error(404, "CSV not found")
                return
            with open(CSV_PATH, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="xsmb_200_ngay.csv"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/update":
            try:
                meta = fetch_and_update_200_days()
                records, _ = load_data()
                stats = compute_stats_and_bridges(records)
                self.send_json(200, {"ok": True, "meta": meta, "stats": stats, "records": records})
            except Exception as e:
                self.send_json(500, {"ok": False, "error": str(e)})
            return
        self.send_error(404, "Not found")


def main():
    if not os.path.exists(JSON_PATH):
        try:
            fetch_and_update_200_days()
        except Exception as e:
            print("Initial fetch warning:", e)

    t = threading.Thread(target=auto_update_loop, daemon=True)
    t.start()

    host = os.environ.get("XSMB_HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", os.environ.get("XSMB_PORT", "8765")))
    server = ThreadingHTTPServer((host, port), XSMBHandler)
    print(f"XSMB 200 Ngay Web App dang chay tai: http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
