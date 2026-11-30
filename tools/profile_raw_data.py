#!/usr/bin/env python3
"""Reproducible raw-data profiler for the Seattle Airbnb (Inside Airbnb, scrape 2016-01-04) dataset.

Produces the "golden" expectations that the Fabric Bronze/Silver/Gold pipelines and the
semantic model are reconciled against (row counts, checksums, null/pseudo-null counts,
known anomalies and KPI baselines).

Usage:
    python tools/profile_raw_data.py --input data/raw/SeattleAirBnB.zip \
        --output docs/assets/raw_data_profile.json

`--input` may be the original .zip or a directory containing listings.csv, calendar.csv
and reviews.csv. Requires pandas >= 2.2 and numpy.

Design notes
------------
* CSVs are read with dtype=str and keep_default_na=False. The pandas default NA list would
  silently turn real reviewer names such as "Nan" and "Na" into NaN, and it would hide the
  literal "N/A" tokens that the Silver layer must handle on purpose.
* No free-text or personal values (comments, reviewer names, host about) are written to the
  output. Only aggregate counts are emitted.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import tempfile
import zipfile
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

FILES = ("listings.csv", "calendar.csv", "reviews.csv")
SCRAPE_DATE = pd.Timestamp("2016-01-04")
PSEUDO_NULL_TOKENS = {"n/a", "na", "none", "null", "nan", "-", "[]", "{}"}
# Columns whose sample values must never be emitted (free text / personal data).
NO_SAMPLE_COLUMNS = {
    "comments", "reviewer_name", "host_about", "host_name", "summary", "space", "description",
    "neighborhood_overview", "notes", "transit", "name", "street", "host_location",
}
# Inside Airbnb "San Francisco model" occupancy parameters (documented assumptions).
OCC_REVIEW_RATE = 0.50
OCC_AVG_STAY_NIGHTS = 3.0
OCC_CAP = 0.70


# --------------------------------------------------------------------------------------- io
def _safe_extract(zip_path: Path, dest: Path) -> Path:
    """Extract only the three expected CSVs, refusing path traversal."""
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.infolist():
            name = Path(member.filename).name
            if name not in FILES or member.is_dir():
                continue
            target = (dest / name).resolve()
            if dest.resolve() not in target.parents:
                raise ValueError(f"Unsafe path in archive: {member.filename}")
            with zf.open(member) as src, open(target, "wb") as out:
                out.write(src.read())
    missing = [f for f in FILES if not (dest / f).exists()]
    if missing:
        raise FileNotFoundError(f"Archive is missing {missing}")
    return dest


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[], encoding="utf-8")


def _money(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.str.replace(r"[$,]", "", regex=True).replace("", np.nan), errors="coerce")


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.replace("", np.nan), errors="coerce")


def _jsonable(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return None if np.isnan(v) else round(float(v), 6)
    if isinstance(v, (pd.Timestamp, datetime, date)):
        return v.isoformat()[:10]
    return v


# ---------------------------------------------------------------------------------- profile
def column_profile(df: pd.DataFrame) -> list[dict]:
    out = []
    n = len(df)
    for c in df.columns:
        s = df[c]
        stripped = s.str.strip()
        blank = int((stripped == "").sum())
        low = stripped.str.lower()
        tokens = {k: int(v) for k, v in low[low.isin(PSEUDO_NULL_TOKENS)].value_counts().items()}
        non_blank = s[stripped != ""]
        entry = {
            "column": c,
            "blank": blank,
            "blank_pct": round(100 * blank / n, 2),
            "pseudo_null_tokens": tokens,
            "distinct_non_blank": int(non_blank.nunique()),
            "max_length": int(s.str.len().max()) if n else 0,
        }
        if c not in NO_SAMPLE_COLUMNS:
            entry["sample_values"] = non_blank.drop_duplicates().head(3).tolist()
        out.append(entry)
    return out


def profile(raw_dir: Path) -> dict:
    paths = {f: raw_dir / f for f in FILES}
    L, C, R = (_read(paths[f]) for f in FILES)

    result: dict = {
        "dataset": "Inside Airbnb - Seattle, WA (scrape 2016-01-04)",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "files": {},
    }
    for f, df in zip(FILES, (L, C, R)):
        p = paths[f]
        with open(p, "rb") as fh:
            physical_lines = sum(1 for _ in fh)
        result["files"][f] = {
            "bytes": p.stat().st_size,
            "sha256": _sha256(p),
            "physical_lines_incl_header": physical_lines,
            "logical_records": len(df),
            "columns": len(df.columns),
            "column_names": list(df.columns),
            "column_profile": column_profile(df),
        }

    # ------------------------------------------------------------------ keys & integrity
    lids, cids, rids = set(L["id"]), set(C["listing_id"]), set(R["listing_id"])
    result["keys_and_integrity"] = {
        "listings_id_unique": bool(L["id"].is_unique),
        "reviews_id_unique": bool(R["id"].is_unique),
        "calendar_listing_date_duplicates": int(C.duplicated(["listing_id", "date"]).sum()),
        "calendar_rows_per_listing_min": int(C.groupby("listing_id").size().min()),
        "calendar_rows_per_listing_max": int(C.groupby("listing_id").size().max()),
        "calendar_orphan_listing_ids": len(cids - lids),
        "listings_missing_calendar": len(lids - cids),
        "review_orphan_listing_ids": len(rids - lids),
        "listings_without_reviews": len(lids - rids),
        "review_dupes_same_listing_reviewer_date": int(R.duplicated(["listing_id", "reviewer_id", "date"]).sum()),
        "hosts": int(L["host_id"].nunique()),
        "host_attribute_drift_across_listings": int(
            sum((L.groupby("host_id")[c].nunique() > 1).sum() for c in
                ["host_name", "host_since", "host_is_superhost", "host_response_rate", "host_listings_count"])
        ),
    }

    # ------------------------------------------------------------------ consistency checks
    nor = _num(L["number_of_reviews"]).set_axis(L["id"])
    rc = R.groupby("listing_id").size().reindex(L["id"]).fillna(0)
    rmax = R.groupby("listing_id")["date"].max()
    start = SCRAPE_DATE
    C["_d"] = pd.to_datetime(C["date"])
    C["_avail"] = C["available"] == "t"
    avail_ok = {}
    for n, col in [(30, "availability_30"), (60, "availability_60"), (90, "availability_90"), (365, "availability_365")]:
        a = C[C["_d"] < start + pd.Timedelta(days=n)].groupby("listing_id")["_avail"].sum()
        avail_ok[col] = int((a == _num(L[col]).set_axis(L["id"]).reindex(a.index)).sum())
    result["cross_file_consistency"] = {
        "number_of_reviews_equals_review_rows": int((nor == rc).sum()),
        "last_review_equals_max_review_date": int(
            (L.set_index("id")["last_review"].reindex(rmax.index) == rmax).sum()),
        "listings_with_reviews": int(len(rmax)),
        "availability_window_matches_calendar": avail_ok,
        "calendar_price_blank_iff_unavailable": bool(
            (((C["available"] == "f") == (C["price"] == "")).all())),
    }

    # ------------------------------------------------------------------ anomalies
    price = _money(L["price"])
    zipc = L["zipcode"]
    acc = _num(L["accommodates"])
    amen_counter: Counter = Counter()
    empty_amen = 0
    for s in L["amenities"]:
        inner = s.strip()[1:-1] if s.strip().startswith("{") else s
        items = [x.strip().strip('"') for x in re.findall(r'"[^"]*"|[^,]+', inner) if x.strip()]
        empty_amen += 0 if items else 1
        amen_counter.update(items)
    auto = R["comments"].str.contains("automated posting", case=False)
    hs = pd.to_datetime(L.set_index("id")["host_since"].replace("", np.nan))
    rr = pd.to_datetime(R["date"])
    text_cols = ["summary", "space", "description", "neighborhood_overview", "notes", "transit"]
    yr = C.groupby("listing_id")["_avail"].sum()
    result["anomalies"] = {
        "city_variants": {k: int(v) for k, v in L["city"].value_counts().items()},
        "state_variants": {k: int(v) for k, v in L["state"].value_counts().items()},
        "zipcode_blank": int((zipc == "").sum()),
        "zipcode_malformed": [z for z in zipc.unique().tolist() if z and not re.fullmatch(r"\d{5}", z)],
        "property_type_blank": int((L["property_type"] == "").sum()),
        "bathrooms_null": int((L["bathrooms"] == "").sum()),
        "bedrooms_null": int((L["bedrooms"] == "").sum()),
        "bedrooms_zero_studios": int((L["bedrooms"] == "0").sum()),
        "beds_null": int((L["beds"] == "").sum()),
        "guests_included_zero": int((L["guests_included"] == "0").sum()),
        "guests_included_gt_accommodates": int((_num(L["guests_included"]) > acc).sum()),
        "minimum_nights_gt_30": sorted(_num(L["minimum_nights"])[_num(L["minimum_nights"]) > 30].astype(int).tolist()),
        "maximum_nights_gt_1125": sorted(_num(L["maximum_nights"])[_num(L["maximum_nights"]) > 1125].astype(int).tolist()),
        "price_min": _jsonable(price.min()),
        "price_max": _jsonable(price.max()),
        "price_with_thousands_separator": int(L["price"].str.contains(",").sum()),
        "calendar_price_with_thousands_separator": int(C["price"].str.contains(",").sum()),
        "host_response_rate_NA_literal": int((L["host_response_rate"] == "N/A").sum()),
        "host_response_time_NA_literal": int((L["host_response_time"] == "N/A").sum()),
        "host_acceptance_rate_NA_literal": int((L["host_acceptance_rate"] == "N/A").sum()),
        "host_fields_blank_listings": int((L["host_since"] == "").sum()),
        "host_verifications_none_or_empty": int(L["host_verifications"].isin(["None", "[]"]).sum()),
        "amenities_empty_braces": empty_amen,
        "amenities_distinct": len(amen_counter),
        "amenity_counts": dict(amen_counter.most_common()),
        "text_truncated_at_1000_chars": {c: int((L[c].str.len() == 1000).sum()) for c in text_cols},
        "host_about_with_carriage_returns": int(L["host_about"].str.contains("\r").sum()),
        "listings_rated_but_no_rating": int(((nor > 0).values & (L["review_scores_rating"] == "").values).sum()),
        "license_all_blank": bool((L["license"] == "").all()),
        "square_feet_blank_pct": round(100 * (L["square_feet"] == "").mean(), 2),
        "calendar_listings_fully_blocked_365": int((yr == 0).sum()),
        "calendar_listings_fully_open_365": int((yr == 365).sum()),
        "calendar_partial_month_2017_01_rows": int((C["date"] >= "2017-01-01").sum()),
        "reviews_blank_comments": int((R["comments"].str.strip() == "").sum()),
        "reviews_automated_cancellation_postings": int(auto.sum()),
        "reviews_dated_before_host_since": int(
            (rr.values < hs.reindex(R["listing_id"]).values).sum()),
        "reviews_with_embedded_newlines": int(R["comments"].str.contains("\n").sum()),
        "reviewer_names_that_pandas_default_would_nullify": {
            k: int(v) for k, v in R.loc[R["reviewer_name"].isin(["Nan", "NaN", "nan", "NA", "Na", "N/A", "None", "null"]),
                                         "reviewer_name"].value_counts().items()},
    }

    # ------------------------------------------------------------------ KPI baselines
    C["_p"] = _money(C["price"])
    C["_dow"] = C["_d"].dt.dayofweek  # Monday=0
    wk_end = C.loc[C["_avail"] & C["_dow"].isin([4, 5]), "_p"].mean()
    wk_day = C.loc[C["_avail"] & ~C["_dow"].isin([4, 5]), "_p"].mean()
    dyn = C[C["_avail"]].groupby("listing_id")["_p"].nunique()
    chlc = _num(L["calculated_host_listings_count"])
    rating = _num(L["review_scores_rating"])
    super_l = L["host_is_superhost"]
    hosts = L.drop_duplicates("host_id")
    tenure_years = ((SCRAPE_DATE - pd.to_datetime(hosts["host_since"].replace("", np.nan))).dt.days / 365.25)
    nb_counts = L["neighbourhood_cleansed"].value_counts()
    R["_d"] = rr
    ltm = R[(R["_d"] >= SCRAPE_DATE - pd.Timedelta(days=365)) & (R["_d"] < SCRAPE_DATE) & ~auto].groupby("listing_id").size()
    occ = pd.DataFrame({"id": L["id"], "price": price, "min_n": _num(L["minimum_nights"])})
    occ["reviews_ltm"] = occ["id"].map(ltm).fillna(0)
    # minimum_nights > 365 is a sentinel/data-entry error (listing 3594885 says 1000 nights yet has
    # 5 guest reviews in the last 12 months); the model substitutes the average stay for it.
    occ["min_n_model"] = np.where(occ["min_n"] > 365, OCC_AVG_STAY_NIGHTS, occ["min_n"])
    occ["stay"] = np.maximum(OCC_AVG_STAY_NIGHTS, occ["min_n_model"])
    occ["est_nights"] = np.minimum(occ["reviews_ltm"] / OCC_REVIEW_RATE * occ["stay"], OCC_CAP * 365)
    occ["est_occ"] = occ["est_nights"] / 365
    occ["est_rev"] = occ["est_nights"] * occ["price"]
    active = occ[occ["reviews_ltm"] > 0]
    # Guest reviews = all review rows minus automated cancellation postings and probable duplicates.
    # Duplicate detection runs on guest reviews only: two automated postings on the same day are two
    # different cancelled reservations (e.g. "47 days" vs "53 days before arrival"), not duplicates.
    # Probable duplicate = same listing, reviewer and date with text similarity >= 0.95 (lower id dropped);
    # otherwise the pair is a legitimate same-day repeat review.
    probable_dup_ids: set[str] = set()
    same_day_repeat_ids: set[str] = set()
    guest_rows = R[~auto]
    dup_groups = guest_rows[guest_rows.duplicated(["listing_id", "reviewer_id", "date"], keep=False)]
    for _, g in dup_groups.groupby(["listing_id", "reviewer_id", "date"]):
        g = g.assign(_id=g["id"].astype("int64")).sort_values("_id")
        texts = g["comments"].tolist()
        if len(texts) == 2 and difflib.SequenceMatcher(None, texts[0], texts[1]).ratio() >= 0.95:
            probable_dup_ids.add(str(g["id"].iloc[0]))
        else:
            same_day_repeat_ids.update(g["id"].astype(str))
    automated_same_day_pairs = int(R[auto].duplicated(["listing_id", "reviewer_id", "date"]).sum())
    guest = ~auto & ~R["id"].isin(probable_dup_ids)
    rev_year = R[guest].groupby(R.loc[guest, "_d"].dt.year).size()
    month_price = C[C["_avail"]].groupby(C["_d"].dt.to_period("M"))["_p"].mean()
    month_price_2016 = month_price[[p.year == 2016 for p in month_price.index]]
    annual_2016 = C.loc[C["_avail"] & (C["_d"].dt.year == 2016), "_p"].mean()
    cleaning = _money(L["cleaning_fee"])

    result["kpi_baselines"] = {
        "_note": "Computed from the raw CSVs with the definitions in docs/04_kpi_catalog.md. "
                 "Gold tables and DAX measures must reproduce these values (tolerance 0.01%).",
        "K01_active_listings": len(L),
        "K02_active_hosts": int(L["host_id"].nunique()),
        "K03_multi_listing_host_listing_share_pct": round(100 * (chlc > 1).mean(), 2),
        "K04_entire_home_share_pct": round(100 * (L["room_type"] == "Entire home/apt").mean(), 2),
        "K05_top5_neighbourhood_listing_share_pct": round(100 * nb_counts.head(5).sum() / len(L), 2),
        "K06_professional_host_listing_share_pct_ge3": round(100 * (chlc >= 3).mean(), 2),
        "K07_avg_asking_price_available_nights_usd": round(float(C.loc[C["_avail"], "_p"].mean()), 2),
        "K08_median_listing_base_price_usd": float(price.median()),
        "K08b_avg_listing_base_price_usd": round(float(price.mean()), 2),
        "K09_weekend_premium_pct_fri_sat_vs_other": round(100 * (wk_end / wk_day - 1), 2),
        "K10_seasonal_price_index_2016": {str(p): round(float(v / annual_2016), 4) for p, v in month_price_2016.items()},
        "K11_avg_price_per_guest_usd": round(float((price / _num(L["accommodates"])).mean()), 2),
        "K12_avg_cleaning_fee_to_price_ratio_pct": round(float(100 * (cleaning / price).mean()), 2),
        "K13_dynamic_pricing_adoption_pct_of_listings_with_availability": round(100 * (dyn > 1).mean(), 2),
        "K14_forward_availability_rate_pct": round(100 * C["_avail"].mean(), 2),
        "K15_unavailable_booked_or_blocked_rate_pct": round(100 * (1 - C["_avail"].mean()), 2),
        "K16_est_occupancy_median_active_pct": round(100 * active["est_occ"].median(), 2),
        "K16b_est_occupancy_mean_active_pct": round(100 * active["est_occ"].mean(), 2),
        "K17_est_nights_booked_total": round(float(occ["est_nights"].sum()), 1),
        "K18_est_annual_revenue_total_usd": round(float(occ["est_rev"].sum()), 2),
        "K19_est_revenue_per_listing_usd": round(float(occ["est_rev"].sum() / len(L)), 2),
        "K20_inactive_listing_share_pct_no_review_ltm": round(100 * (occ["reviews_ltm"] == 0).mean(), 2),
        "K21_avg_review_score_rating": round(float(rating.mean()), 2),
        "K22_share_rated_listings_ge95_pct": round(100 * (rating >= 95).sum() / rating.notna().sum(), 2),
        "K23_guest_reviews_total": int(guest.sum()),
        "K23_guest_reviews_by_year": {str(int(k)): int(v) for k, v in rev_year.items()},
        "K23_guest_review_yoy_growth_2015_vs_2014_pct": round(100 * (rev_year.get(2015, 0) / rev_year.get(2014, 1) - 1), 2),
        "probable_duplicate_review_ids": sorted(probable_dup_ids),
        "same_day_repeat_review_ids": sorted(same_day_repeat_ids),
        "automated_postings_same_listing_reviewer_date_pairs": automated_same_day_pairs,
        "K24_avg_reviews_per_month_reviewed_listings": round(float(_num(L["reviews_per_month"]).mean()), 2),
        "K27_host_cancellation_posting_rate_pct": round(100 * auto.mean(), 2),
        "K29_superhost_listing_share_pct": round(100 * (super_l == "t").sum() / (super_l != "").sum(), 2),
        "K29b_superhost_host_share_pct": round(100 * (hosts["host_is_superhost"] == "t").sum() / (hosts["host_is_superhost"] != "").sum(), 2),
        "K30_avg_host_response_rate_pct_hosts": round(float(_num(hosts["host_response_rate"].str.replace("%", "").replace("N/A", "")).mean()), 2),
        "K31_hosts_responding_within_hour_pct": round(100 * (hosts["host_response_time"] == "within an hour").sum() / len(hosts), 2),
        "K32_identity_verified_host_share_pct": round(100 * (hosts["host_identity_verified"] == "t").sum() / (hosts["host_identity_verified"] != "").sum(), 2),
        "K33_instant_bookable_share_pct": round(100 * (L["instant_bookable"] == "t").mean(), 2),
        "K34_avg_host_tenure_years": round(float(tenure_years.mean()), 2),
        "occupancy_model_parameters": {"review_rate": OCC_REVIEW_RATE, "avg_stay_nights": OCC_AVG_STAY_NIGHTS,
                                       "occupancy_cap": OCC_CAP,
                                       "stay_rule": "max(avg_stay, minimum_nights_model); minimum_nights_model = "
                                                    "avg_stay when minimum_nights > 365 else minimum_nights",
                                       "review_window": "2015-01-04..2016-01-03, excluding automated postings"},
        "listings_with_review_in_last_12m": int(len(active)),
        "listings_hitting_occupancy_cap": int((occ["est_occ"] >= OCC_CAP - 1e-9).sum()),
    }
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", required=True, type=Path, help="Zip archive or directory with the 3 CSVs")
    ap.add_argument("--output", required=True, type=Path, help="Destination JSON file")
    args = ap.parse_args()

    if args.input.is_dir():
        res = profile(args.input)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            res = profile(_safe_extract(args.input, Path(tmp)))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(res, indent=2, ensure_ascii=False, default=_jsonable) + "\n", encoding="utf-8")
    f = res["files"]
    print(f"listings={f['listings.csv']['logical_records']} calendar={f['calendar.csv']['logical_records']} "
          f"reviews={f['reviews.csv']['logical_records']} -> {args.output}")


if __name__ == "__main__":
    main()
