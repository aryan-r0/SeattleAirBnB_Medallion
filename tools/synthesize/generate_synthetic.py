#!/usr/bin/env python3
"""Generate SYNTHETIC companion tables for the Seattle Airbnb dataset (scrape 2016-01-04).

Every table is clearly labelled (`data_origin = synthetic_v1`) and anchored to real facts so that
it correlates with the real data by construction:

* every real guest review  -> one completed stay ending 0-14 days before the review date
* every automated "host canceled" posting -> one cancelled_by_host booking with the stated lead days
* every real unavailable calendar day (2016) -> split into `booked` (confirmed bookings) or `blocked`
* historical listing snapshots (quarterly 2015) -> number_of_reviews counted from real review dates
* per-review star ratings -> listing's real review_scores_* + the review text's VADER sentiment
* guest country -> language the guest actually wrote in; party type -> words in the review text
* nightly rates -> real base price x real 2016 month/day-of-week seasonality x 2.5%/yr price drift

Usage:
    python tools/synthesize/generate_synthetic.py --input data/raw/SeattleAirBnB.zip --output data/synthetic

Requires pandas, numpy, langdetect, vaderSentiment. Deterministic for a given --seed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from profile_raw_data import FILES, _safe_extract  # noqa: E402

SNAP = pd.Timestamp("2016-01-04")
CAL_END = pd.Timestamp("2017-01-02")
HIST_START = pd.Timestamp("2015-01-04")
SNAPSHOTS = [pd.Timestamp(d) for d in ("2015-01-04", "2015-04-04", "2015-07-04", "2015-10-04")]
ORIGIN = "synthetic_v1"
DAY = pd.Timedelta(days=1)

LANG_COUNTRY = {
    "fr": [("FR", .7), ("CA", .2), ("BE", .1)], "de": [("DE", .75), ("AT", .1), ("CH", .15)],
    "zh-cn": [("CN", 1.0)], "zh-tw": [("TW", .8), ("HK", .2)], "es": [("ES", .45), ("MX", .4), ("AR", .15)],
    "ko": [("KR", 1.0)], "ja": [("JP", 1.0)], "nl": [("NL", .85), ("BE", .15)], "it": [("IT", 1.0)],
    "pt": [("BR", .7), ("PT", .3)], "ru": [("RU", 1.0)], "sv": [("SE", 1.0)], "da": [("DK", 1.0)],
    "no": [("NO", 1.0)], "fi": [("FI", 1.0)], "pl": [("PL", 1.0)],
}
EN_COUNTRY = [("US", .78), ("CA", .09), ("GB", .06), ("AU", .04), ("NZ", .01), ("IE", .01), ("SG", .01)]
US_STATES = [("WA", .22), ("CA", .18), ("OR", .07), ("NY", .06), ("TX", .05), ("IL", .03), ("CO", .03),
             ("MA", .03), ("FL", .03), ("AZ", .02), ("ID", .02), ("MN", .02), ("UT", .02), ("VA", .02),
             ("PA", .02), ("NC", .02), ("GA", .02), ("OTHER", .14)]
PARTY_RE = [
    ("family", re.compile(r"\b(kids?|children|family|son|daughter|baby|toddler|grandchildren)\b", re.I)),
    ("business", re.compile(r"\b(business|work trip|conference|meeting|interview|for work)\b", re.I)),
    ("group", re.compile(r"\b(friends|group|girls'? (trip|weekend)|bachelor(ette)?)\b", re.I)),
    ("couple", re.compile(r"\b(husband|wife|boyfriend|girlfriend|partner|fianc[eé]e?|anniversary|honeymoon)\b", re.I)),
]
WE_RE = re.compile(r"\b(we|our|us)\b", re.I)
SUBS = ["accuracy", "cleanliness", "checkin", "communication", "location", "value"]


def _read(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, dtype=str, keep_default_na=False, na_values=[], encoding="utf-8")


def _money(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.str.replace(r"[$,]", "", regex=True).replace("", np.nan), errors="coerce")


def _fmt_money(x: float) -> str:
    return f"${x:,.2f}"


def _detect(text: str) -> str:
    from langdetect import DetectorFactory, detect
    DetectorFactory.seed = 0
    t = (text or "").strip()
    if len(t) < 3:
        return "unknown"
    try:
        return detect(t)
    except Exception:
        return "unknown"


def _pick(rng, pairs):
    keys, probs = zip(*pairs)
    p = np.array(probs, dtype=float)
    return keys[rng.choice(len(keys), p=p / p.sum())]


class Gen:
    def __init__(self, raw: Path, seed: int):
        self.rng = np.random.default_rng(seed)
        self.L, self.C, self.R = (_read(raw / f) for f in FILES)
        self.defects: dict = {}
        self._prep()

    # ------------------------------------------------------------------ preparation
    def _prep(self):
        L, C, R, rng = self.L, self.C, self.R, self.rng
        mn = pd.to_numeric(L["minimum_nights"])
        self.lst = pd.DataFrame({
            "listing_id": L["id"].astype(int), "host_id": L["host_id"].astype(int),
            "base": _money(L["price"]), "cleaning": _money(L["cleaning_fee"]).fillna(0.0),
            "extra": _money(L["extra_people"]).fillna(0.0),
            "gi": pd.to_numeric(L["guests_included"]).clip(lower=1),
            "acc": pd.to_numeric(L["accommodates"]),
            "min_n": np.where(mn > 365, 3, mn).astype(int),
            "max_n": pd.to_numeric(L["maximum_nights"]).clip(upper=1125).astype(int),
            "policy": L["cancellation_policy"], "instant": L["instant_bookable"] == "t",
            "superhost": L["host_is_superhost"] == "t",
            "host_since": pd.to_datetime(L["host_since"].replace("", None)),
            "first_review": pd.to_datetime(L["first_review"].replace("", None)),
            "group": L["neighbourhood_group_cleansed"], "neigh": L["neighbourhood_cleansed"],
            "lat": pd.to_numeric(L["latitude"]), "lon": pd.to_numeric(L["longitude"]),
            "rating": pd.to_numeric(L["review_scores_rating"].replace("", np.nan)),
            **{f"s_{k}": pd.to_numeric(L[f"review_scores_{k}"].replace("", np.nan)) for k in SUBS},
        }).set_index("listing_id")
        # real 2016 seasonality and day-of-week factors (available nights only)
        C["d"] = pd.to_datetime(C["date"])
        C["avail"] = C["available"] == "t"
        C["p"] = _money(C["price"])
        C["listing_id"] = C["listing_id"].astype(int)
        av = C[C["avail"]]
        ann = av.loc[av["d"].dt.year == 2016, "p"].mean()
        self.month_idx = (av.groupby(av["d"].dt.month)["p"].mean() / ann).to_dict()
        dow = av.groupby(av["d"].dt.day_of_week)["p"].mean()
        self.dow_idx = (dow / dow.mean()).to_dict()
        dyn = av.groupby("listing_id")["p"].nunique()
        self.lst["noise_sd"] = np.where(self.lst.index.map(dyn).fillna(0) > 1, 0.08, 0.02)
        # reviews
        R["listing_id"] = R["listing_id"].astype(int)
        R["review_id"] = R["id"].astype(int)
        R["reviewer_id"] = R["reviewer_id"].astype(int)
        R["d"] = pd.to_datetime(R["date"])
        R["auto"] = R["comments"].str.contains("automated posting", case=False)
        # listing go-live date (never after first stay; handled again after stays are placed)
        fr, hs = self.lst["first_review"], self.lst["host_since"]
        off = pd.to_timedelta(rng.integers(7, 121, len(fr)), "D")
        new = SNAP - pd.to_timedelta(rng.integers(14, 200, len(fr)), "D")
        reviewed = fr - off
        unreviewed = pd.Series(new, index=fr.index).where(hs.isna() | (hs <= new), hs)
        self.lst["live"] = reviewed.where(fr.notna(), unreviewed)

    # ------------------------------------------------------------------ guests
    def guests_from_reviews(self):
        R, rng = self.R, self.rng
        g = R[~R["auto"]]
        with Pool(4) as p:
            langs = p.map(_detect, g["comments"].tolist(), chunksize=500)
        R.loc[g.index, "lang"] = langs
        R["lang"] = R["lang"].fillna("unknown")

        def party(t: str) -> str:
            for name, rx in PARTY_RE:
                if rx.search(t or ""):
                    return name
            return "couple" if WE_RE.search(t or "") else "solo"

        R.loc[g.index, "party"] = [party(t) for t in g["comments"]]
        rows = []
        for rid, grp in R.groupby("reviewer_id"):
            lang = Counter(grp["lang"]).most_common(1)[0][0]
            prt = grp["party"].dropna()
            prt = Counter(prt).most_common(1)[0][0] if len(prt) else "solo"
            country = _pick(rng, LANG_COUNTRY.get(lang, EN_COUNTRY if lang in ("en", "unknown") else [("OTHER", 1.0)]))
            rows.append((rid, "reviewer", lang, country, _pick(rng, US_STATES) if country == "US" else "", prt))
        self.guests = pd.DataFrame(rows, columns=["guest_id", "guest_type", "review_language", "country_code", "us_state", "party_type"])
        self.guest_party = dict(zip(self.guests["guest_id"], self.guests["party_type"]))
        self.next_guest = 900_000_000

    def new_guest(self) -> int:
        rng = self.rng
        self.next_guest += 1
        country = _pick(rng, EN_COUNTRY) if rng.random() < .93 else _pick(rng, [("FR", 1), ("DE", 1), ("CN", 1), ("JP", 1), ("KR", 1), ("ES", 1), ("MX", 1), ("NL", 1)])
        prt = _pick(rng, [("couple", .42), ("solo", .25), ("family", .13), ("group", .1), ("business", .1)])
        self._extra_guests.append((self.next_guest, "anonymous", "", country, _pick(rng, US_STATES) if country == "US" else "", prt))
        self.guest_party[self.next_guest] = prt
        return self.next_guest

    # ------------------------------------------------------------------ helpers
    def nights(self, lid: int, party: str) -> int:
        r = self.lst.loc[lid]
        mu = {"business": np.log(2.3), "family": np.log(4.0), "group": np.log(3.0)}.get(party, np.log(3.0))
        n = int(round(self.rng.lognormal(mu, 0.55)))
        return int(np.clip(max(n, r.min_n), 1, min(r.max_n, 60)))

    def party_size(self, lid: int, party: str) -> int:
        lo, hi = {"solo": (1, 1), "business": (1, 1), "couple": (2, 2), "family": (3, 5), "group": (3, 6)}.get(party, (2, 2))
        return int(min(self.rng.integers(lo, hi + 1), self.lst.at[lid, "acc"]))

    def nightly_rates(self, lid: int, ci: pd.Timestamp, n: int) -> np.ndarray:
        r = self.lst.loc[lid]
        days = pd.date_range(ci, periods=n)
        yrs = np.maximum(((SNAP - days).days / 365.25).to_numpy(), 0)
        f = np.array([self.month_idx[d.month] * self.dow_idx[d.day_of_week] for d in days])
        return np.round(r.base * f * (1 - 0.025) ** yrs * self.rng.normal(1, r.noise_sd, n))

    def lead_days(self, party: str) -> int:
        med = 7 if party == "business" else 25
        return int(min(self.rng.lognormal(np.log(med), 1.0), 330))

    # ------------------------------------------------------------------ bookings
    def build_bookings(self):
        rng, R, lst = self.rng, self.R, self.lst
        self._extra_guests: list = []
        bookings: list[dict] = []
        occ: dict[int, tuple[pd.Timestamp, np.ndarray]] = {}
        gr = R[~R["auto"]].sort_values(["listing_id", "d", "review_id"])
        stays_by_listing: dict[int, list] = {}
        lag_days = []
        for lid, grp in gr.groupby("listing_id"):
            keys = grp.groupby(["reviewer_id", "d"], sort=False)["review_id"].apply(list).reset_index()
            keys = keys.sort_values("d", ascending=False).reset_index(drop=True)
            next_ci, stays = None, []
            for i, row in keys.iterrows():
                rd = row["d"]
                lag = min(int(rng.geometric(0.35)) - 1, 14)
                co = rd - lag * DAY
                if next_ci is not None and co > next_ci:
                    co = next_ci
                party = self.guest_party.get(row["reviewer_id"], "couple")
                n = self.nights(lid, party)
                prev_rd = keys.at[i + 1, "d"] if i + 1 < len(keys) else None
                if prev_rd is not None:
                    n = int(max(1, min(n, (co - prev_rd).days)))
                ci = co - n * DAY
                next_ci = ci
                lag_days.append((rd - co).days)
                stays.append(dict(listing_id=lid, guest_id=int(row["reviewer_id"]), checkin=ci, nights=n,
                                  status="completed", review_ids=row["review_id"], party=party))
            stays_by_listing[lid] = stays
        self.defects["review_to_checkout_lag_days_p50_p95_max"] = [float(np.percentile(lag_days, 50)), float(np.percentile(lag_days, 95)), int(max(lag_days))]

        # day-level occupancy per listing from go-live to snapshot-1
        for lid in lst.index:
            stays = stays_by_listing.get(lid, [])
            live = lst.at[lid, "live"]
            if stays:
                live = min(live, min(s["checkin"] for s in stays))
                lst.at[lid, "live"] = live
            arr = np.zeros(max((SNAP - live).days, 0), dtype=bool)
            for s in stays:
                a = (s["checkin"] - live).days
                arr[a:a + s["nights"]] = True
            occ[lid] = (live, arr)

        # unreviewed completed stays (review rate per listing ~ Beta(6,4), mean 0.6)
        skipped = 0
        for lid in lst.index:
            live, arr = occ[lid]
            stays = stays_by_listing.get(lid, [])
            if stays:
                rr = rng.beta(6, 4)
                n_extra = int(round(len(stays) * (1 / rr - 1)))
                anchors = [s["checkin"] for s in stays]
            else:
                n_extra = int(rng.poisson(0.8)) if len(arr) > 10 else 0
                anchors = [SNAP - int(rng.integers(5, 60)) * DAY for _ in range(n_extra)]
            for _ in range(n_extra):
                g = self.new_guest()
                n = self.nights(lid, self.guest_party[g])
                target = (anchors[rng.integers(len(anchors))] - live).days + int(rng.normal(0, 25))
                placed = False
                for off in (o for k in range(61) for o in ((k, -k) if k else (0,))):
                    a = target + off
                    if a >= 0 and a + n <= len(arr) and not arr[a:a + n].any():
                        arr[a:a + n] = True
                        stays_by_listing.setdefault(lid, []).append(dict(
                            listing_id=lid, guest_id=g, checkin=live + a * DAY, nights=n, status="completed",
                            review_ids=[], party=self.guest_party[g]))
                        placed = True
                        break
                skipped += 0 if placed else 1
        self.defects["unreviewed_stays_not_placed_no_gap"] = skipped
        self.occ = occ

        # forward period: split real unavailable runs into bookings vs host blocks
        C = self.C
        ltm = R[(R["d"] >= SNAP - 365 * DAY) & ~R["auto"]].groupby("listing_id").size()
        status_rows = []
        fwd_stays = []
        for lid, grp in C.sort_values(["listing_id", "d"]).groupby("listing_id"):
            av = grp["avail"].to_numpy()
            dates = grp["d"].to_numpy()
            st = np.where(av, "available", "blocked").astype(object)
            fully_blocked = not av.any()
            act = min(1.0, ltm.get(lid, 0) / 12) * 0.8 + 0.1
            i = 0
            while i < len(av):
                if av[i]:
                    i += 1
                    continue
                j = i
                while j < len(av) and not av[j]:
                    j += 1
                run = j - i
                lead = i
                p = act * np.exp(-lead / 120) * (0.25 if run > 21 else 1) * (0.03 if run > 60 else 1)
                min_n = self.lst.at[lid, "min_n"]
                if not fully_blocked and run >= min_n and rng.random() < min(0.97, p + 0.15 * (run <= 7)):
                    k = i
                    while k < j:
                        if j - k < min_n:
                            break  # leftover shorter than minimum stay remains a host block
                        g = self.new_guest()
                        n = min(self.nights(lid, self.guest_party[g]), j - k)
                        st[k:k + n] = "booked"
                        fwd_stays.append(dict(listing_id=lid, guest_id=g, checkin=pd.Timestamp(dates[k]), nights=n,
                                              status="confirmed_future", review_ids=[], party=self.guest_party[g]))
                        k += n
                i = j
            status_rows.append(pd.DataFrame({"listing_id": lid, "date": grp["date"].to_numpy(), "status": st}))
        self.cal2016 = pd.concat(status_rows, ignore_index=True)

        # assemble bookings with prices, fees and lead times
        all_stays = [s for v in stays_by_listing.values() for s in v] + fwd_stays
        for s in all_stays:
            bookings.append(self._price(s))
        # host cancellations from the 796 automated postings
        auto = R[R["auto"]]
        for _, r in auto.iterrows():
            m = re.search(r"(\d+) days? before arrival", r["comments"])
            before = int(m.group(1)) if m else (1 if "the day before" in r["comments"] else 0)
            party = self.guest_party.get(r["reviewer_id"], "couple")
            s = dict(listing_id=r["listing_id"], guest_id=int(r["reviewer_id"]), checkin=r["d"] + before * DAY,
                     nights=self.nights(r["listing_id"], party), status="cancelled_by_host", review_ids=[int(r["review_id"])],
                     party=party, cancel_date=r["d"])
            bookings.append(self._price(s))
        # guest cancellations (do not occupy the calendar)
        p_cancel = {"flexible": .09, "moderate": .07, "strict": .05}
        for s in list(all_stays):
            if rng.random() < p_cancel.get(self.lst.at[s["listing_id"], "policy"], .07):
                g = self.new_guest()
                c = dict(listing_id=s["listing_id"], guest_id=g, checkin=s["checkin"] + int(rng.integers(-30, 31)) * DAY,
                         nights=self.nights(s["listing_id"], self.guest_party[g]), status="cancelled_by_guest", review_ids=[],
                         party=self.guest_party[g])
                b = self._price(c)
                if b["status"] == "cancelled_by_guest" and pd.Timestamp(b["booking_date"]) < SNAP:
                    bookings.append(b)
        B = pd.DataFrame(bookings).sort_values(["booking_ts", "listing_id"]).reset_index(drop=True)
        B.insert(0, "booking_id", [f"BK{100000 + i:07d}" for i in range(len(B))])
        self.bookings = B
        self.guests = pd.concat([self.guests, pd.DataFrame(self._extra_guests, columns=self.guests.columns)], ignore_index=True)

    def _price(self, s: dict) -> dict:
        rng, r = self.rng, self.lst.loc[s["listing_id"]]
        ci, n = pd.Timestamp(s["checkin"]), int(s["nights"])
        rates = self.nightly_rates(s["listing_id"], ci, n)
        sub = float(rates.sum())
        guests = self.party_size(s["listing_id"], s["party"])
        drift = (1 - 0.025) ** max((SNAP - ci).days / 365.25, 0)
        cleaning = round(float(r.cleaning) * drift)
        extra = float(r.extra) * max(0, guests - int(r.gi)) * n
        base_total = sub + cleaning + extra
        fee_rate = 0.12 if base_total < 500 else (0.09 if base_total < 2000 else 0.06)
        guest_fee = round(base_total * fee_rate, 2)
        lead = self.lead_days(s["party"])
        bdate = ci - lead * DAY
        if s["status"] in ("confirmed_future", "cancelled_by_guest") and bdate >= SNAP:
            bdate = SNAP - int(rng.integers(1, 11)) * DAY
        if s["status"] == "cancelled_by_host":
            bdate = min(bdate, s["cancel_date"] - int(rng.integers(1, 30)) * DAY)
        bdate = max(bdate, ci - 365 * DAY)
        cancel = s.get("cancel_date")
        refund = 0.0
        if s["status"] == "cancelled_by_guest":
            span = max((ci - bdate).days, 1)
            cancel = bdate + int(rng.integers(0, span)) * DAY
            if cancel >= SNAP:
                cancel = SNAP - DAY
            days_before = (ci - cancel).days
            pol = r.policy
            refund = base_total if (pol == "flexible" and days_before >= 1) or (pol == "moderate" and days_before >= 5) else (0.5 * sub if pol in ("moderate", "strict") and days_before >= 7 else 0.0)
        elif s["status"] == "cancelled_by_host":
            refund = base_total + guest_fee
        hh, mm = int(rng.integers(6, 24)), int(rng.integers(0, 60))
        host_fee = round(0.03 * base_total, 2)
        return dict(
            listing_id=int(s["listing_id"]), host_id=int(r.host_id), guest_id=int(s["guest_id"]),
            booking_date=bdate.date().isoformat(), booking_ts=f"{bdate.date().isoformat()}T{hh:02d}:{mm:02d}:00-08:00",
            checkin_date=ci.date().isoformat(), checkout_date=(ci + n * DAY).date().isoformat(), nights=n, guests=guests,
            status=s["status"], cancellation_date=cancel.date().isoformat() if cancel is not None else "",
            nightly_rate_usd=round(sub / n, 2), accommodation_subtotal_usd=round(sub, 2), cleaning_fee_usd=float(cleaning),
            extra_guest_fee_usd=round(extra, 2), guest_service_fee_usd=guest_fee, total_guest_price=_fmt_money(base_total + guest_fee),
            host_service_fee_usd=host_fee, host_payout_usd=round(base_total - host_fee, 2) if s["status"] in ("completed", "confirmed_future") else 0.0,
            refund_usd=round(refund, 2), lead_time_days=(ci - bdate).days,
            booking_channel=_pick(rng, [("web", .52), ("ios", .3), ("android", .18)]),
            is_instant_book=bool(r.instant and rng.random() < .9),
            review_id=str(s["review_ids"][0]) if s["review_ids"] else "", data_origin=ORIGIN,
            _review_ids="|".join(map(str, s["review_ids"])),
        )

    # ------------------------------------------------------------------ ratings
    def ratings(self):
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
        rng, R, lst = self.rng, self.R, self.lst
        sia = SentimentIntensityAnalyzer()
        g = R[~R["auto"]].copy()
        g["compound"] = [sia.polarity_scores(t)["compound"] if (lang == "en" and t.strip()) else np.nan
                         for t, lang in zip(g["comments"], g["lang"])]
        gsd = g["compound"].std()
        grp_mean = lst.groupby("group")["rating"].mean()
        out = []
        for lid, grp in g.groupby("listing_id"):
            r = lst.loc[lid]
            m = (r.rating if pd.notna(r.rating) else grp_mean[r.group]) / 20
            comp = grp["compound"].to_numpy()
            z = np.nan_to_num((comp - np.nanmean(comp)) / gsd) if np.isfinite(comp).any() else np.zeros(len(comp))
            x = m + 0.55 * z + rng.normal(0, 0.3, len(z))
            x += m - x.mean()
            row = {"overall": np.clip(np.round(x), 1, 5)}
            for k in SUBS:
                mk = (r[f"s_{k}"] if pd.notna(r[f"s_{k}"]) else m * 2) / 2
                xk = mk + 0.6 * (x - m) + rng.normal(0, 0.35, len(z))
                xk += mk - xk.mean()
                row[k] = np.clip(np.round(xk), 1, 5)
            df = pd.DataFrame({"review_id": grp["review_id"].to_numpy(), "listing_id": lid,
                               "rating_overall": row["overall"].astype(int),
                               **{f"rating_{k}": row[k].astype(int) for k in SUBS},
                               "vader_compound": np.round(comp, 4)})
            out.append(df)
        RT = pd.concat(out, ignore_index=True)
        # every review of a completed stay (incl. same-day repeat reviews) maps to its booking
        bk = self.bookings[(self.bookings["status"] == "completed") & (self.bookings["_review_ids"] != "")]
        bk = bk[["booking_id", "_review_ids"]].assign(review_id=bk["_review_ids"].str.split("|")).explode("review_id")
        bk["review_id"] = bk["review_id"].astype(int)
        RT = RT.merge(bk[["review_id", "booking_id"]], on="review_id", how="left")
        RT["data_origin"] = ORIGIN
        self.review_ratings = RT

    # ------------------------------------------------------------------ calendar history 2015
    def calendar_history(self):
        rng, lst = self.rng, self.lst
        B = self.bookings[self.bookings["status"] == "completed"]
        frames = []
        days_all = pd.date_range(HIST_START, SNAP - DAY)
        for lid in lst.index:
            live = max(lst.at[lid, "live"], HIST_START)
            if live >= SNAP:
                continue
            days = days_all[days_all >= live]
            st = np.full(len(days), "available", dtype=object)
            lv, arr = self.occ[lid]
            idx = (days - lv).days
            ok = (idx >= 0) & (idx < len(arr))
            booked = np.zeros(len(days), dtype=bool)
            booked[ok] = arr[idx[ok]]
            st[booked] = "booked"
            # host blocks: a few runs per year, more for inactive listings
            n_runs = rng.poisson(3 if booked.any() else 6)
            for _ in range(n_runs):
                a = int(rng.integers(0, len(days)))
                ln = int(min(rng.geometric(1 / 7), 45))
                seg = slice(a, min(a + ln, len(days)))
                st[seg] = np.where(st[seg] == "booked", "booked", "blocked")
            rates = self.nightly_rates(lid, days[0], len(days))
            price = np.where(st == "available", [_fmt_money(p) for p in rates], "")
            frames.append(pd.DataFrame({"listing_id": lid, "date": days.strftime("%Y-%m-%d"),
                                        "available": np.where(st == "available", "t", "f"), "price": price, "status": st}))
        self.cal2015 = pd.concat(frames, ignore_index=True)
        self.cal2015["data_origin"] = ORIGIN

    # ------------------------------------------------------------------ snapshot history
    def snapshots(self):
        rng, lst, R = self.rng, self.lst, self.R
        RT = self.review_ratings.merge(R[["review_id", "d"]], on="review_id")
        # availability windows from a snapshot run into 2016, so continue them with the REAL calendar
        real16 = self.C[["listing_id", "d", "available"]]
        cal = pd.concat([self.cal2015.assign(d=pd.to_datetime(self.cal2015["date"]))[["listing_id", "d", "available"]],
                         real16], ignore_index=True)
        became = {}
        for lid in lst.index:
            if lst.at[lid, "superhost"]:
                became[lid] = SNAP - int(rng.integers(30, 720)) * DAY
        rows = []
        for snap in SNAPSHOTS:
            present = lst[lst["live"] <= snap]
            hl = present.groupby("host_id").size()
            nrev = R[R["d"] < snap].groupby("listing_id").size()
            first = R[R["d"] < snap].groupby("listing_id")["d"].min()
            rt = RT[RT["d"] < snap].groupby("listing_id")
            mean_r = rt["rating_overall"].mean()
            cw = cal[(cal["d"] >= snap) & (cal["d"] < snap + 365 * DAY)]
            avail = {w: cw[(cw["d"] < snap + w * DAY) & (cw["available"] == "t")].groupby("listing_id").size() for w in (30, 60, 90, 365)}
            yrs = (SNAP - snap).days / 365.25
            for lid, r in present.iterrows():
                n = int(nrev.get(lid, 0))
                fr = first.get(lid)
                months = max((snap - fr).days / 30.44, 1) if fr is not None and n else None
                price = round(r.base * (1 - 0.025) ** yrs * (1 + (rng.normal(0, .05) if rng.random() < .3 else 0)))
                rows.append(dict(
                    snapshot_date=snap.date().isoformat(), id=lid, host_id=int(r.host_id),
                    price=_fmt_money(max(price, 10)),
                    minimum_nights=int(r.min_n if rng.random() > .05 else max(1, r.min_n + int(rng.choice([-1, 1])))),
                    number_of_reviews=n, reviews_per_month=round(n / months, 2) if months else "",
                    review_scores_rating=int(round(mean_r[lid] * 20)) if lid in mean_r.index else "",
                    host_is_superhost="t" if lid in became and became[lid] <= snap else "f",
                    instant_bookable="t" if (r.instant and rng.random() > .05) else "f",
                    calculated_host_listings_count=int(hl.get(r.host_id, 1)),
                    **{f"availability_{w}": int(avail[w].get(lid, 0)) for w in (30, 60, 90, 365)},
                    data_origin=ORIGIN))
        self.snap_hist = pd.DataFrame(rows)

    # ------------------------------------------------------------------ small reference tables
    def reference(self):
        lst = self.lst
        cen = lst.groupby(["neigh", "group"]).agg(listing_count=("lat", "size"), centroid_lat=("lat", "mean"),
                                                   centroid_lon=("lon", "mean"), min_lat=("lat", "min"), max_lat=("lat", "max"),
                                                   min_lon=("lon", "min"), max_lon=("lon", "max")).reset_index()
        cen = cen.rename(columns={"neigh": "neighbourhood", "group": "neighbourhood_group"}).round(6)
        cen["data_origin"] = "derived_from_real"
        self.centroids = cen
        targets = [("K03", "Multi-listing Host Listing Share %", "down", .35, .38, .42), ("K04", "Entire Home Share %", "down", .65, .68, .72),
                   ("K09", "Weekend Premium %", "up", .06, .05, .03), ("K12", "Cleaning Fee Ratio %", "down", .40, .45, .50),
                   ("K13", "Dynamic Pricing Adoption %", "up", .60, .55, .45), ("K15", "Unavailable Rate %", "up", .35, .32, .28),
                   ("K16", "Est. Occupancy Rate", "up", .25, .20, .15), ("K19", "Est. Revenue per Listing", "up", 9000, 8000, 7000),
                   ("K20", "Inactive Listing Share %", "down", .15, .18, .22), ("K21", "Avg Review Score", "up", 95, 94, 92),
                   ("K22", "Top-rated Listing Share %", "up", .65, .60, .55), ("K23", "Guest Reviews YoY %", "up", .25, .10, 0),
                   ("K24", "Avg Reviews per Month", "up", 2.0, 1.8, 1.5), ("K25", "Positive Sentiment Share %", "up", .90, .85, .80),
                   ("K26", "Net Sentiment Score", "up", 85, 80, 70), ("K27", "Host Cancellation Posting Rate %", "down", .0075, .01, .015),
                   ("K29", "Superhost Listing Share %", "up", .25, .22, .18), ("K30", "Avg Host Response Rate %", "up", .95, .92, .88),
                   ("K31", "Hosts Responding Within 1h %", "up", .50, .45, .35), ("K32", "Identity-verified Host Share %", "up", .80, .75, .70),
                   ("K33", "Instant Bookable Share %", "up", .25, .20, .15), ("K35", "DQ Rule Pass Rate %", "up", .995, .99, .98),
                   ("K36", "Quarantined Rows", "down", 0, 10, 100), ("K37", "Data Freshness (h)", "down", 24, 36, 48),
                   ("K38", "Pipeline Success Rate %", "up", .95, .90, .80)]
        self.targets = pd.DataFrame(targets, columns=["kpi_id", "kpi_name", "direction", "target_value", "amber_threshold", "red_threshold"])
        self.targets["is_illustrative"] = True
        self.targets["owner"] = "Market Intelligence Lead"
        self.targets["data_origin"] = ORIGIN

    # ------------------------------------------------------------------ realistic defects (documented)
    def inject_defects(self):
        rng, B = self.rng, self.bookings
        n = len(B)
        dup = B.sample(n=max(1, int(n * .001)), random_state=7)
        blank = rng.choice(n, int(n * .002), replace=False)
        B["guests"] = B["guests"].astype(object)
        B.loc[blank, "guests"] = ""
        us_fmt = rng.choice(n, int(n * .005), replace=False)
        B.loc[us_fmt, "booking_ts"] = pd.to_datetime(B.loc[us_fmt, "booking_ts"].str[:16]).dt.strftime("%m/%d/%Y %H:%M")
        self.bookings = pd.concat([B, dup], ignore_index=True)
        G = self.guests
        gb = rng.choice(len(G), int(len(G) * .03), replace=False)
        G.loc[gb, "country_code"] = ""
        gl = rng.choice(len(G), int(len(G) * .01), replace=False)
        G.loc[gl, "country_code"] = G.loc[gl, "country_code"].str.lower()
        G["data_origin"] = ORIGIN
        self.defects.update({
            "bookings_exact_duplicate_rows (API retry)": int(len(dup)),
            "bookings_guests_blank": int(len(blank)),
            "bookings_booking_ts_us_format_MM/DD/YYYY": int(len(us_fmt)),
            "bookings_total_guest_price_currency_string": "all rows ('$1,234.56' like listings.price)",
            "guests_country_code_blank": int(len(gb)),
            "guests_country_code_lowercase": int(len(gl)),
        })

    def write(self, out: Path, seed: int):
        out.mkdir(parents=True, exist_ok=True)
        tables = {
            "bookings.csv": self.bookings.drop(columns=["_review_ids"]), "guests.csv": self.guests, "review_ratings.csv": self.review_ratings,
            "listing_snapshots_history.csv": self.snap_hist, "calendar_history_2015.csv": self.cal2015,
            "calendar_status_2016.csv": self.cal2016.assign(data_origin=ORIGIN), "kpi_targets.csv": self.targets,
            "neighbourhood_centroids.csv": self.centroids,
        }
        for name, df in tables.items():
            df.to_csv(out / name, index=False, lineterminator="\n")
        manifest = {
            "generator": "tools/synthesize/generate_synthetic.py", "seed": seed, "data_origin": ORIGIN,
            "WARNING": "SYNTHETIC data anchored to the real 2016-01-04 Inside Airbnb Seattle scrape. Never present as observed facts.",
            "row_counts": {k: int(len(v)) for k, v in tables.items()},
            "booking_status_counts": {k: int(v) for k, v in self.bookings["status"].value_counts().items()},
            "calendar_2016_status_counts": {k: int(v) for k, v in self.cal2016["status"].value_counts().items()},
            "injected_defects": self.defects,
        }
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        return manifest


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--seed", type=int, default=20160104)
    a = ap.parse_args()

    def run(raw: Path):
        g = Gen(raw, a.seed)
        print("guests from reviews (language detection)...", flush=True)
        g.guests_from_reviews()
        print("bookings...", flush=True)
        g.build_bookings()
        print("ratings...", flush=True)
        g.ratings()
        print("calendar history 2015...", flush=True)
        g.calendar_history()
        print("snapshot history...", flush=True)
        g.snapshots()
        g.reference()
        g.inject_defects()
        m = g.write(a.output, a.seed)
        print(json.dumps(m["row_counts"], indent=1))

    if a.input.is_dir():
        run(a.input)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            run(_safe_extract(a.input, Path(tmp)))


if __name__ == "__main__":
    main()
