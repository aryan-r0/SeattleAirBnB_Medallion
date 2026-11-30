#!/usr/bin/env python3
"""Build a small, deterministic test fixture from the full Seattle Airbnb dataset.

The fixture keeps every known data defect (malformed zip code, blank host fields, '$1,000.00'
prices, 'N/A' literals, empty amenities, duplicate reviews, automated cancellation postings,
multi-line quoted fields, reviewer names like 'Nan' ...) so that unit tests exercise the same
parsing and cleansing traps as the full load, without committing ~90 MB of raw CSVs.

Usage:
    python tools/make_sample_fixture.py --input data/raw/SeattleAirBnB.zip --output data/sample

Output: listings.csv, calendar.csv, reviews.csv (same columns as the source; RFC-4180 quoting,
LF line endings) and manifest.json (counts plus the edge-case -> listing_id map used by tests).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import tempfile
from pathlib import Path

import pandas as pd

try:  # reuse the safe extractor from the profiler when run from the repo root
    from profile_raw_data import FILES, _safe_extract  # type: ignore
except ImportError:  # pragma: no cover
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from profile_raw_data import FILES, _safe_extract  # type: ignore

TARGET_LISTINGS = 60
MAX_REVIEWS_FOR_RANDOM_PICKS = 40
SEED = 20160104


def _read(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, dtype=str, keep_default_na=False, na_values=[], encoding="utf-8")


def _first(mask: pd.Series, ids: pd.Series) -> str | None:
    hit = ids[mask]
    return None if hit.empty else str(hit.iloc[0])


def build(raw_dir: Path, out_dir: Path) -> dict:
    L, C, R = (_read(raw_dir / f) for f in FILES)
    ids = L["id"]
    avail_days = C.assign(a=C["available"] == "t").groupby("listing_id")["a"].sum()
    review_counts = R.groupby("listing_id").size()
    auto = R["comments"].str.contains("automated posting", case=False)
    cjk = R["comments"].map(lambda s: bool(re.search(r"[぀-ヿ一-鿿가-힯]", s)))
    hs = pd.to_datetime(L.set_index("id")["host_since"].replace("", None))
    early = R[pd.to_datetime(R["date"]).values < hs.reindex(R["listing_id"]).values]

    edge: dict[str, str | None] = {
        "zipcode_malformed_newline": _first(L["zipcode"].str.contains("\n"), ids),
        "zipcode_blank": _first(L["zipcode"] == "", ids),
        "host_fields_blank_a": _first(L["host_since"] == "", ids),
        "host_fields_blank_b": str(ids[L["host_since"] == ""].iloc[-1]),
        "price_with_thousands_separator": _first(L["price"].str.contains(","), ids),
        "state_lowercase": _first(L["state"] == "wa", ids),
        "city_chinese": _first(L["city"] == "西雅图", ids),
        "city_trailing_space": _first(L["city"] == "Seattle ", ids),
        "city_lowercase": _first(L["city"] == "seattle", ids),
        "city_west_seattle": _first(L["city"] == "West Seattle", ids),
        "city_ballard_seattle": _first(L["city"] == "Ballard, Seattle", ids),
        "city_phinney_ridge": _first(L["city"] == "Phinney Ridge Seattle", ids),
        "minimum_nights_1000": _first(L["minimum_nights"] == "1000", ids),
        "maximum_nights_100000": _first(L["maximum_nights"] == "100000", ids),
        "amenities_empty": _first(L["amenities"] == "{}", ids),
        "host_verifications_none": _first(L["host_verifications"] == "None", ids),
        "property_type_blank": _first(L["property_type"] == "", ids),
        "bathrooms_null": _first(L["bathrooms"] == "", ids),
        "bedrooms_null": _first(L["bedrooms"] == "", ids),
        "beds_null": _first(L["beds"] == "", ids),
        "guests_included_zero": _first(L["guests_included"] == "0", ids),
        "host_response_na_literal": _first(L["host_response_rate"] == "N/A", ids),
        "rated_but_no_rating": _first((L["number_of_reviews"] != "0") & (L["review_scores_rating"] == ""), ids),
        "zero_reviews": _first(L["number_of_reviews"] == "0", ids),
        "calendar_fully_blocked": str(avail_days[avail_days == 0].index[0]),
        "calendar_fully_open": str(avail_days[avail_days == 365].index[0]),
        "same_day_repeat_guest_review": "3533224",
        "automated_cancellations_same_day_pair": "447523",
        "automated_cancellation_posting": str(R.loc[auto, "listing_id"].value_counts().index[-1]),
        "non_english_cjk_review": str(R.loc[cjk, "listing_id"].value_counts().index[-1]),
        "reviewer_name_Nan": str(R.loc[R["reviewer_name"] == "Nan", "listing_id"].iloc[0]),
        "reviewer_name_Na": str(R.loc[R["reviewer_name"] == "Na", "listing_id"].iloc[0]),
        "review_before_host_since": str(early["listing_id"].iloc[0]) if len(early) else None,
        "blank_review_comment": str(R.loc[R["comments"].str.strip() == "", "listing_id"].iloc[0]),
    }
    chosen = list(dict.fromkeys(v for v in edge.values() if v))

    # Stratified fill by room_type among listings with modest review counts (keeps file small).
    pool = L[~L["id"].isin(chosen)].copy()
    pool["rc"] = pool["id"].map(review_counts).fillna(0)
    pool = pool[pool["rc"] <= MAX_REVIEWS_FOR_RANDOM_PICKS]
    remaining = max(TARGET_LISTINGS - len(chosen), 0)
    shares = L["room_type"].value_counts(normalize=True)
    for room_type, share in shares.items():
        k = max(1, round(remaining * share))
        cand = pool[pool["room_type"] == room_type]
        chosen += cand.sample(n=min(k, len(cand)), random_state=SEED)["id"].tolist()
    chosen = list(dict.fromkeys(chosen))

    out_dir.mkdir(parents=True, exist_ok=True)
    sel = {
        "listings.csv": L[L["id"].isin(chosen)],
        "calendar.csv": C[C["listing_id"].isin(chosen)],
        "reviews.csv": R[R["listing_id"].isin(chosen)],
    }
    for name, df in sel.items():
        with open(out_dir / name, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
            w.writerow(df.columns)
            w.writerows(df.itertuples(index=False, name=None))

    manifest = {
        "source": "Inside Airbnb - Seattle, WA (scrape 2016-01-04); deterministic subset",
        "seed": SEED,
        "counts": {k: int(len(v)) for k, v in sel.items()},
        "listing_ids": sorted(chosen, key=int),
        "edge_cases": edge,
        "expected": {
            "automated_cancellation_postings": int(sel["reviews.csv"]["comments"].str.contains("automated posting", case=False).sum()),
            "duplicate_reviews_same_listing_reviewer_date": int(sel["reviews.csv"].duplicated(["listing_id", "reviewer_id", "date"]).sum()),
            "calendar_rows_per_listing": 365,
        },
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    a = ap.parse_args()
    if a.input.is_dir():
        m = build(a.input, a.output)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            m = build(_safe_extract(a.input, Path(tmp)), a.output)
    print(json.dumps(m["counts"]), "->", a.output)


if __name__ == "__main__":
    main()
