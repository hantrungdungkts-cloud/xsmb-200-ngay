import datetime
import json
import os
import re
import ssl
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_600 = os.path.join(BASE_DIR, "data", "xsmb_600_ngay.json")
os.makedirs(os.path.dirname(OUT_600), exist_ok=True)

ctx = ssl._create_unverified_context()
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
EXPECTED_COUNTS = {"ĐB": 1, "G1": 1, "G2": 2, "G3": 6, "G4": 4, "G5": 6, "G6": 3, "G7": 4}
WEEKDAYS_VN = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]


def fetch_500_ketqua():
    req = urllib.request.Request("https://ketqua.vn/so-ket-qua-500-ngay", headers=HEADERS)
    html = urllib.request.urlopen(req, timeout=45, context=ctx).read().decode("utf-8", "ignore")
    soup = BeautifulSoup(html, "html.parser")
    records = []
    for book in soup.select(".result-book"):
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
            d_obj = datetime.datetime.strptime(date_str, "%d/%m/%Y").date()
            weekday = WEEKDAYS_VN[d_obj.weekday()]

        prizes = {k: [] for k in EXPECTED_COUNTS}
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
        if all(len(prizes[k]) == v for k, v in EXPECTED_COUNTS.items()):
            records.append({"ngay": date_str, "thu": weekday, "prizes": prizes})
    return records


def fetch_one_xoso(d_obj: datetime.date):
    url = f"https://xoso.com.vn/xsmb-{d_obj.strftime('%d-%m-%Y')}.html"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        html = urllib.request.urlopen(req, timeout=15, context=ctx).read().decode("utf-8", "ignore")
        soup = BeautifulSoup(html, "html.parser")
        tbl = soup.select_one("table.table-result")
        if not tbl:
            return None
        txt = tbl.get_text(" ", strip=True)
        m = re.search(
            r"ĐB\s+(\d{5})\s+1\s+(\d{5})\s+2\s+(\d{5})\s+(\d{5})\s+3\s+((?:\d{5}\s+){6})4\s+((?:\d{4}\s+){4})5\s+((?:\d{4}\s+){6})6\s+((?:\d{3}\s+){3})7\s+(\d{2}\s+\d{2}\s+\d{2}\s+\d{2})",
            txt,
        )
        if not m:
            return None
        prizes = {
            "ĐB": [m.group(1)],
            "G1": [m.group(2)],
            "G2": [m.group(3), m.group(4)],
            "G3": m.group(5).split(),
            "G4": m.group(6).split(),
            "G5": m.group(7).split(),
            "G6": m.group(8).split(),
            "G7": m.group(9).split(),
        }
        return {
            "ngay": d_obj.strftime("%d/%m/%Y"),
            "thu": WEEKDAYS_VN[d_obj.weekday()],
            "prizes": prizes,
        }
    except Exception:
        return None


def main():
    recs = fetch_500_ketqua()
    by_date = {r["ngay"]: r for r in recs}
    print(f"Fetched {len(by_date)} days from ketqua.vn/so-ket-qua-500-ngay")

    oldest = min(datetime.datetime.strptime(d, "%d/%m/%Y").date() for d in by_date)
    need = max(0, 600 - len(by_date)) + 15
    dates_to_fetch = [oldest - datetime.timedelta(days=i) for i in range(1, need + 1)]

    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(fetch_one_xoso, d) for d in dates_to_fetch]
        for fut in as_completed(futs):
            res = fut.result()
            if res and res["ngay"] not in by_date:
                by_date[res["ngay"]] = res

    sorted_recs = sorted(
        by_date.values(),
        key=lambda x: datetime.datetime.strptime(x["ngay"], "%d/%m/%Y"),
        reverse=True,
    )[:600]

    with open(OUT_600, "w", encoding="utf-8") as f:
        json.dump(sorted_recs, f, ensure_ascii=False)

    print(f"Saved {len(sorted_recs)} days to {OUT_600}: {sorted_recs[-1]['ngay']} -> {sorted_recs[0]['ngay']}")


if __name__ == "__main__":
    main()
