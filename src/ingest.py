"""Pull raw data from openFDA and save it untouched to data/raw/."""
import json
import os
import time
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


if __name__ == "__main__":
    pull_openfda("shortages", "shortages.json")
