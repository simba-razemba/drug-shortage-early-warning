"""Pull raw data from openFDA and save it untouched to data/raw/."""
import io
import json
import os
import sys
import time
import zipfile
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("OPENFDA_API_KEY")
RAW = Path("data/raw")
BASE = "https://api.fda.gov/drug"


def pull_openfda(endpoint, out_name, page=1000):
    """Page through an openFDA endpoint and save every record as JSON."""
    url = f"{BASE}/{endpoint}.json"
    records, skip, total = [], 0, None

    while True:
        params = {"limit": page, "skip": skip, "api_key": API_KEY}
        r = requests.get(url, params=params, timeout=60)
        if r.status_code == 404:          # openFDA's way of saying "no more results"
            break
        r.raise_for_status()              # stop loudly on any other error
        body = r.json()

        if total is None:                 # first page: learn how many records exist
            total = body["meta"]["results"]["total"]
            print(f"{endpoint}: {total:,} records available")

        batch = body["results"]
        records.extend(batch)
        print(f"  fetched {len(records):,}")

        if len(batch) < page or len(records) >= total:
            break
        skip += page
        if skip >= 25000:                 # openFDA caps skip at 25,000
            print("  Hit the 25,000 skip limit. Use the bulk download for this endpoint.")
            break
        time.sleep(0.3)                   # be polite to the API

    RAW.mkdir(parents=True, exist_ok=True)
    out = RAW / out_name
    out.write_text(json.dumps(records))
    print(f"Saved {len(records):,} records to {out}")
    return records


def download_bulk(dataset, endpoint, out_name):
    """Download every partition of an openFDA bulk dataset (e.g. drug/ndc) via the download index."""
    index = requests.get("https://api.fda.gov/download.json", timeout=60).json()
    parts = index["results"][dataset][endpoint]["partitions"]
    print(f"{dataset}/{endpoint}: {len(parts)} file(s)")

    records = []
    for p in parts:
        print("  downloading", p["file"])
        r = requests.get(p["file"], timeout=600)
        r.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:   # each file is a zipped JSON
            with z.open(z.namelist()[0]) as f:
                records.extend(json.load(f)["results"])

    RAW.mkdir(parents=True, exist_ok=True)
    out = RAW / out_name
    out.write_text(json.dumps(records))
    print(f"Saved {len(records):,} records to {out}")
    return records


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "all"
    if target in ("shortages", "all"):
        pull_openfda("shortages", "shortages.json")
    if target in ("ndc", "all"):
        download_bulk("drug", "ndc", "ndc.json")
    if target in ("recalls", "all"):
        download_bulk("drug", "enforcement", "recalls.json")
