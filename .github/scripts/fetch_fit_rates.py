#!/usr/bin/env python3
"""Monthly end-of-month check for MOEA rooftop solar FiT rates (GL001913) and update data/fit-rates.json."""

from __future__ import annotations

import json
import pathlib
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
DATA_FILE = ROOT / "data" / "fit-rates.json"
TW_TZ = timezone(timedelta(hours=8))

SOURCES = [
    "https://law.moea.gov.tw/LawContentSource.aspx?id=GL001913",
    "https://law.moea.gov.tw/LawContent.aspx?id=GL001913",
]


def is_last_day_of_month(dt: datetime) -> bool:
    return (dt + timedelta(days=1)).day == 1


def parse_rooftop_rates(html_text: str) -> list[dict] | None:
    text = re.sub(r"<[^>]+>", " ", html_text)
    text = re.sub(r"\s+", " ", text)
    patterns = [
        (10, "1kWp以上不及10kWp", r"不及\s*十瓩[^\d]{0,30}(\d\.\d{4})"),
        (20, "10kWp以上不及20kWp", r"十瓩以上不及二十瓩[^\d]{0,30}(\d\.\d{4})"),
        (50, "20kWp以上不及50kWp", r"二十瓩以上不及五十瓩[^\d]{0,30}(\d\.\d{4})"),
        (100, "50kWp以上不及100kWp", r"五十瓩以上不及一百瓩[^\d]{0,30}(\d\.\d{4})"),
        (500, "100kWp以上不及500kWp", r"一百瓩以上不及五百瓩[^\d]{0,30}(\d\.\d{4})"),
        (None, "500kWp以上", r"五百瓩以上[^\d]{0,30}(\d\.\d{4})"),
    ]
    tiers = []
    for max_kwp, label, pat in patterns:
        m = re.search(pat, text)
        if not m:
            return None
        rate = float(m.group(1))
        if not (2.0 <= rate <= 8.0):
            return None
        tiers.append({"max_kwp": max_kwp, "rate": rate, "label": label})
    return tiers if len(tiers) == 6 else None


def main() -> None:
    now_tw = datetime.now(TW_TZ)
    force = "--force" in sys.argv
    if not force and not is_last_day_of_month(now_tw):
        print(f"Not month-end in Taiwan ({now_tw.strftime('%Y-%m-%d')}); skipping.")
        return

    current = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    today_str = now_tw.strftime("%Y-%m-%d")
    updated_tiers = None

    for url in SOURCES:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                body = resp.read().decode("utf-8", errors="ignore")
            parsed = parse_rooftop_rates(body)
            if parsed:
                updated_tiers = parsed
                break
        except Exception as exc:
            print(f"Source {url} skipped: {exc}")

    current["last_checked"] = today_str
    if updated_tiers and updated_tiers != current.get("rooftop_tiers"):
        current["rooftop_tiers"] = updated_tiers
        current["updated_at"] = today_str
        print(f"Updated rooftop FiT tiers on {today_str}")
    else:
        print(f"Checked on {today_str}; keeping verified GL001913 tiers.")

    DATA_FILE.write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
