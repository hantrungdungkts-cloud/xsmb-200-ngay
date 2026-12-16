import argparse
import json
import os
import shutil

from server import (
    CSV_PATH,
    compute_stats_and_bridges,
    fetch_and_update_200_days,
    fetch_tham_khao_online,
    load_data,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOCS_DIR = os.path.join(BASE_DIR, "docs")
DOCS_DATA_DIR = os.path.join(DOCS_DIR, "data")
STATIC_INDEX = os.path.join(BASE_DIR, "static", "index.html")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true", help="Fetch latest 200 days from ketqua.vn")
    args = parser.parse_args()

    if args.fetch:
        print("Fetching latest 200 days from ketqua.vn...")
        fetch_and_update_200_days()

    records, meta = load_data()
    if not records:
        fetch_and_update_200_days()
        records, meta = load_data()

    stats = compute_stats_and_bridges(records)
    try:
        tham_khao = fetch_tham_khao_online(force=True)
    except Exception:
        tham_khao = {}
    payload = {"meta": meta, "stats": stats, "records": records, "tham_khao": tham_khao}

    os.makedirs(DOCS_DATA_DIR, exist_ok=True)
    with open(os.path.join(DOCS_DATA_DIR, "payload.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)

    if os.path.exists(CSV_PATH):
        shutil.copy2(CSV_PATH, os.path.join(DOCS_DATA_DIR, "xsmb_200_ngay.csv"))
    shutil.copy2(STATIC_INDEX, os.path.join(DOCS_DIR, "index.html"))
    print(f"Built docs/ successfully: {meta.get('count')} records, newest={meta.get('newest_date')}")


if __name__ == "__main__":
    main()
