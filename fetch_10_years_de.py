import datetime
import json
import os
import re
import ssl
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_10Y = os.path.join(BASE_DIR, "data", "xsmb_de_10nam.json")
os.makedirs(os.path.dirname(OUT_10Y), exist_ok=True)

ctx = ssl._create_unverified_context()
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "X-Requested-With": "XMLHttpRequest",
}
URL = "https://ketqua.vn/thong-ke/dac-biet-thang"
WEEKDAYS_VN = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]


def fetch_year(year: int):
    data = urllib.parse.urlencode({"year": str(year)}).encode("utf-8")
    req = urllib.request.Request(URL, data=data, headers=HEADERS, method="POST")
    html = urllib.request.urlopen(req, timeout=20, context=ctx).read().decode("utf-8", "ignore")
    soup = BeautifulSoup(html, "html.parser")
    tbl = soup.select_one("table")
    if not tbl:
        return []
    rows = []
    for tr in tbl.select("tr")[1:]:
        cells = [c.get_text(" ", strip=True) for c in tr.select("th, td")]
        if not cells or not cells[0].isdigit():
            continue
        day = int(cells[0])
        for month_idx, val in enumerate(cells[1:13], 1):
            m = re.search(r"(\d{5})", val)
            if not m:
                continue
            try:
                d_obj = datetime.date(year, month_idx, day)
            except ValueError:
                continue
            rows.append({
                "ngay": d_obj.strftime("%d/%m/%Y"),
                "thu": WEEKDAYS_VN[d_obj.weekday()],
                "db": m.group(1),
            })
    return rows


def main():
    all_rows = {}
    years = list(range(2016, 2027))
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(fetch_year, y): y for y in years}
        for fut in as_completed(futs):
            y = futs[fut]
            res = fut.result()
            print(f"Year {y}: {len(res)} draws")
            for r in res:
                all_rows[r["ngay"]] = r

    sorted_rows = sorted(
        all_rows.values(),
        key=lambda x: datetime.datetime.strptime(x["ngay"], "%d/%m/%Y"),
        reverse=True,
    )
    with open(OUT_10Y, "w", encoding="utf-8") as f:
        json.dump(sorted_rows, f, ensure_ascii=False)
    print(f"Saved {len(sorted_rows)} draws to {OUT_10Y}: {sorted_rows[-1]['ngay']} -> {sorted_rows[0]['ngay']}")


if __name__ == "__main__":
    main()
