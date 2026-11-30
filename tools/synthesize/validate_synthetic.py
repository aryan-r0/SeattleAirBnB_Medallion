#!/usr/bin/env python3
"""Validate the synthetic companion tables against the real Seattle Airbnb data.

Checks hard consistency rules (must be 100%) and reports realism/correlation metrics.

Usage:
    python tools/synthesize/validate_synthetic.py --raw data/raw/SeattleAirBnB.zip \
        --synthetic data/synthetic --output docs/assets/synthetic_validation.json
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from profile_raw_data import FILES, _safe_extract  # noqa: E402

SNAP = pd.Timestamp("2016-01-04")


def rd(p):
    return pd.read_csv(p, dtype=str, keep_default_na=False, na_values=[])


def money(s):
    return pd.to_numeric(s.str.replace(r"[$,]", "", regex=True).replace("", np.nan), errors="coerce")


def validate(raw: Path, syn: Path) -> dict:
    L, C, R = (rd(raw / f) for f in FILES)
    B = rd(syn / "bookings.csv")
    G = rd(syn / "guests.csv")
    RT = rd(syn / "review_ratings.csv")
    SH = rd(syn / "listing_snapshots_history.csv")
    C15 = rd(syn / "calendar_history_2015.csv")
    C16 = rd(syn / "calendar_status_2016.csv")
    res: dict = {"hard_checks": {}, "realism": {}}
    hc, rz = res["hard_checks"], res["realism"]

    Bu = B.drop_duplicates()
    for c in ["checkin_date", "checkout_date"]:
        Bu[c] = pd.to_datetime(Bu[c])
    Bu["nights"] = Bu["nights"].astype(int)
    occ = Bu[Bu["status"].isin(["completed", "confirmed_future"])].sort_values(["listing_id", "checkin_date"])
    prev_co = occ.groupby("listing_id")["checkout_date"].shift()
    hc["no_overlapping_stays_per_listing"] = int((occ["checkin_date"] < prev_co).sum()) == 0

    auto = R["comments"].str.contains("automated posting", case=False)
    guest_ids = set(R.loc[~auto, "id"])
    linked = RT.loc[RT["booking_id"] != "", "review_id"]
    hc["every_guest_review_has_a_rating"] = set(RT["review_id"]) == guest_ids
    hc["every_guest_review_linked_to_completed_booking"] = set(linked) == guest_ids
    comp = Bu[Bu["status"] == "completed"].set_index("booking_id")
    rr = RT[RT["booking_id"] != ""].merge(R[["id", "date"]], left_on="review_id", right_on="id")
    lag = (pd.to_datetime(rr["date"]) - rr["booking_id"].map(comp["checkout_date"])).dt.days
    hc["review_never_before_checkout"] = bool((lag >= 0).all())
    rz["review_lag_days_after_checkout"] = {"p50": float(lag.median()), "p90": float(lag.quantile(.9)), "share_within_14d": round(float((lag <= 14).mean()), 4)}

    hc["host_cancellations_equal_automated_postings"] = int((Bu["status"] == "cancelled_by_host").sum()) == int(auto.sum())

    m = C16.merge(C[["listing_id", "date", "available"]], on=["listing_id", "date"])
    hc["calendar_2016_rows_equal_real"] = len(m) == len(C) == 1393570
    hc["calendar_2016_available_matches_real"] = bool(((m["status"] == "available") == (m["available"] == "t")).all())
    fut = Bu[Bu["status"] == "confirmed_future"]
    booked_nights = int(fut["nights"].sum())
    hc["future_booking_nights_equal_booked_calendar_days"] = booked_nights == int((C16["status"] == "booked").sum())
    rz["calendar_2016_split"] = C16["status"].value_counts().to_dict()

    R["d"] = pd.to_datetime(R["date"])
    ok = True
    for snap, grp in SH.groupby("snapshot_date"):
        real = R[R["d"] < pd.Timestamp(snap)].groupby("listing_id").size()
        ok &= bool((grp["number_of_reviews"].astype(int).values == grp["id"].map(real).fillna(0).astype(int).values).all())
    hc["snapshot_number_of_reviews_equals_real_counts"] = ok
    hc["all_booking_guests_exist_in_guests"] = set(Bu["guest_id"]) <= set(G["guest_id"])
    hc["bookings_listing_ids_exist"] = set(Bu["listing_id"]) <= set(L["id"])

    # realism / correlation
    lst = L.set_index("id")
    mean_rt = RT.assign(r=RT["rating_overall"].astype(int)).groupby("listing_id")["r"].mean() * 20
    real_score = pd.to_numeric(lst["review_scores_rating"].replace("", np.nan))
    j = pd.concat([mean_rt, real_score.rename("real")], axis=1).dropna()
    rz["corr_listing_mean_rating_vs_real_review_scores_rating"] = round(float(j.corr().iloc[0, 1]), 3)
    rz["mean_abs_error_listing_rating_points_0_100"] = round(float((j.iloc[:, 0] - j["real"]).abs().mean()), 2)
    v = RT[RT["vader_compound"] != ""]
    rz["corr_review_rating_vs_text_sentiment"] = round(float(np.corrcoef(v["rating_overall"].astype(float), v["vader_compound"].astype(float))[0, 1]), 3)
    rz["rating_distribution"] = RT["rating_overall"].value_counts(normalize=True).round(4).sort_index().to_dict()

    comp = Bu[Bu["status"] == "completed"].copy()
    comp["nightly_rate_usd"] = comp["nightly_rate_usd"].astype(float)
    comp = comp.merge(lst[["price"]].assign(base=money(lst["price"])), left_on="listing_id", right_index=True)
    rz["corr_booking_nightly_rate_vs_listing_base_price"] = round(float(comp[["nightly_rate_usd", "base"]].corr().iloc[0, 1]), 3)
    c15 = C15[C15["status"] != ""]
    occ15 = c15.assign(b=c15["status"] == "booked").groupby("listing_id")["b"].mean()
    # Inside Airbnb model estimate for comparison
    ltm = R[(R["d"] >= SNAP - pd.Timedelta(days=365)) & ~auto].groupby("listing_id").size()
    mn = pd.to_numeric(lst["minimum_nights"])
    model = np.minimum(lst.index.map(ltm).fillna(0) / 0.5 * np.maximum(3, np.where(mn > 365, 3, mn)), 255.5) / 365
    model = pd.Series(model, index=lst.index)
    jj = pd.concat([occ15.rename("bookings"), model.rename("model")], axis=1).dropna()
    rz["corr_2015_booked_occupancy_vs_inside_airbnb_model"] = round(float(jj.corr().iloc[0, 1]), 3)
    rz["median_2015_booked_occupancy_active_listings"] = round(float(occ15[occ15 > 0].median()), 4)
    w15 = comp[(pd.to_datetime(comp["checkin_date"]) >= "2015-01-04") & (pd.to_datetime(comp["checkin_date"]) < "2016-01-04")]
    rz["revenue_2015_completed_accommodation_usd"] = round(float(w15["accommodation_subtotal_usd"].astype(float).sum()), 0)
    rz["avg_nights_completed"] = round(float(comp["nights"].mean()), 2)
    rz["booking_status_counts"] = Bu["status"].value_counts().to_dict()
    gl = G[G["guest_type"] == "reviewer"]
    rz["reviewer_country_top"] = gl["country_code"].str.upper().value_counts(normalize=True).head(8).round(4).to_dict()
    rz["party_type_mix"] = G["party_type"].value_counts(normalize=True).round(4).to_dict()
    lt = Bu["lead_time_days"].astype(int)
    rz["lead_time_days_p50_p90"] = [float(lt.median()), float(lt.quantile(.9))]
    mon = comp.assign(mo=pd.to_datetime(comp["checkin_date"]).dt.month).groupby("mo")["nightly_rate_usd"].mean()
    rz["seasonality_peak_to_trough_rate_ratio"] = round(float(mon.max() / mon.min()), 3)
    res["all_hard_checks_pass"] = all(hc.values())
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True, type=Path)
    ap.add_argument("--synthetic", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    a = ap.parse_args()
    if a.raw.is_dir():
        res = validate(a.raw, a.synthetic)
    else:
        with tempfile.TemporaryDirectory() as t:
            res = validate(_safe_extract(a.raw, Path(t)), a.synthetic)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(res, indent=2, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
