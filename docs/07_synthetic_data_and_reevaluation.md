# 07 · Synthetic Companion Data (`synthetic_v1`) and Re-evaluation

> ⚠️ **Everything in `data/synthetic/` is SYNTHETIC.** It is generated, not observed. It exists to make the
> Fabric/Power BI project demonstrate transaction-level KPIs, history and incremental loads. Every row
> carries `data_origin = synthetic_v1`. Never present synthetic figures as facts about the Seattle market.

Generator: [`tools/synthesize/generate_synthetic.py`](../tools/synthesize/generate_synthetic.py) (seed `20160104`, deterministic, about 5 min).
Validation: [`tools/synthesize/validate_synthetic.py`](../tools/synthesize/validate_synthetic.py) → [`assets/synthetic_validation.json`](assets/synthetic_validation.json).
Package: `data/synthetic/SeattleAirBnB_synthetic_v1.zip` (16.7 MB zipped, 141 MB unzipped) + `manifest.json`.

## 1. What was generated and how it is anchored to the real data

| Table | Rows | Fills this gap | Anchored to (real) |
|---|---:|---|---|
| `bookings.csv` | 161,705 (143,547 completed · 7,533 confirmed future · 9,829 guest-cancelled · 796 host-cancelled) | Reservations, prices paid, fees, lead time, cancellations | Every real guest review is one completed stay ending 0–14 days before the review (median 2). The 796 automated postings are host cancellations with the stated "N days before arrival". Nightly rate = real base price × **real 2016 month and day-of-week seasonality** × 2.5%/yr drift. Real cleaning fee, extra-guest fee, `guests_included`, `minimum_nights`, `maximum_nights` and cancellation policy (drives refunds). No overlapping stays per listing |
| `guests.csv` | 160,778 (75,730 reviewers + anonymous guests) | Guest attributes | **Country from the language the reviewer actually wrote in** (fr → FR/CA/BE, zh-cn → CN …); **party type from the review text** (kids → family, conference → business, husband → couple …) |
| `review_ratings.csv` | 84,053 (all guest reviews) | Per-review star ratings (1–5, plus 6 subscores) | The listing's **real** `review_scores_*` (the listing mean is calibrated to it) plus the review text's **VADER sentiment** |
| `calendar_status_2016.csv` | 1,393,570 | Booked vs host-blocked days | **Every real calendar row.** Available days are unchanged; unavailable days are split into 21,590 `booked` (confirmed future bookings, concentrated in the near term) and 437,438 `blocked` |
| `calendar_history_2015.csv` | 939,212 | A past calendar (2015-01-04 … 2016-01-03) | Booked days = the completed stays above; host blocks; prices in the same `$x.00` format as the real calendar |
| `listing_snapshots_history.csv` | 9,052 (quarterly 2015 snapshots) | Historical snapshots for SCD2 and incremental loads | `number_of_reviews` = **exact count of real reviews before each date**; rating = mean of the synthetic ratings so far; price drift; superhost promotion dates; availability windows from the 2015 history plus the real 2016 calendar |
| `kpi_targets.csv` | 25 | Business targets for the scorecard | The illustrative targets in `docs/04` |
| `neighbourhood_centroids.csv` | 87 | Geo reference (centroid and bounding box) | **Derived from real** listing coordinates (`data_origin = derived_from_real`) |

**Realistic defects injected on purpose** (documented in `manifest.json`, so DQ rules can assert exact counts):
161 exact duplicate booking rows (API retries), 323 blank `guests`, 807 `booking_ts` values in
`MM/DD/YYYY HH:MM` format, `total_guest_price` as a currency string (`$1,234.56`), 4,823 blank and 1,607
lower-case guest country codes.

## 2. Validation results

**Hard consistency checks: 11 / 11 pass**: no overlapping stays; every guest review has a rating and
a completed booking; no review before its checkout; host cancellations = 796 automated postings; 2016
calendar rows and availability identical to the real file; future booking nights = booked calendar days;
snapshot review counts = real review counts; every guest and listing referenced exists.

| Realism metric | Result | Reading |
|---|---:|---|
| Corr. listing mean synthetic rating vs real `review_scores_rating` | **0.952** (MAE 1.2 pts / 100) | Ratings agree with the real listing scores |
| Corr. per-review rating vs review-text sentiment | **0.797** | A rating matches what the guest wrote |
| Rating mix (1★ … 5★) | 0.6% · 0.6% · 1.9% · 18.8% · 78.1% | Airbnb's well-known positive skew |
| Corr. booking nightly rate vs listing base price | **0.989** | Prices follow each listing's real price |
| Corr. 2015 booked occupancy vs the Inside Airbnb model estimate | **0.851** | The bookings tell the same story as the documented model |
| Median 2015 booked occupancy (active listings) | 20.1% | In line with the model's 17.5% median |
| 2015 accommodation revenue (completed stays) | $30.0 M | Close to the model's $31.8 M estimate |
| Avg nights · lead time p50/p90 | 3.02 · 24 / 91 days | Typical urban short-stay pattern |
| Reviewer country mix | US 74% · CA 9% · GB 6% · AU 4% | Plausible for Seattle |
| Party mix | couple 45% · solo 31% · family 11% · group 7% · business 6% | Derived from the review text |

**Known limitations:** synthetic behaviour reflects the generator's assumptions (review rate ≈ 60%,
lognormal stay lengths and lead times). 8,350 unreviewed stays didn't fit into busy listings' calendars,
so those listings' effective review rate is higher. Delisted (churned) listings aren't simulated,
because no real anchor exists. Freshness is unchanged (2016).

## 3. Re-evaluation (same rubric as doc 01)

| Criterion (weight) | Before | After | Why |
|---|---:|---:|---|
| Structural integrity (15%) | 10 | **10** | 11/11 cross-table rules hold |
| Relational richness (15%) | 8 | **10** | Adds guest, booking, rating, snapshot-history and daily-status facts |
| Teachable messiness (10%) | 9 | **9** | Real defects plus documented injected defects |
| Business-metric completeness (20%) | 4 | **8.5** | Real-shaped transactions, fees, cancellations, lead time, booked vs blocked; capped below 10 because synthetic |
| Temporal depth (15%) | 4 | **9** | 2009–2016 bookings, 5 snapshots, daily 2015 history plus the 2016 forward calendar |
| Volume realism (5%) | 6 | **8** | About 4.2 M rows across 11 tables (1.48 M real + 2.75 M synthetic) |
| Text and geo enrichment (10%) | 9 | **9** | Plus ratings for supervised sentiment and neighbourhood centroids; still no boundary polygons |
| Freshness (5%) | 3 | **3** | Can't be fixed honestly with synthetic data |
| Documentation (5%) | 5 | **9** | Data dictionary, manifest, validation report, generator source |
| **Weighted total** | **6.6** | **8.9 ≈ 9** | |

The only thing between 8.9 and a clean 9+ is freshness. That needs **real** newer Inside Airbnb scrapes;
shifting the dates forward would misrepresent the data.

## 4. How the project uses it

- Land the zip in `lh_bronze/Files/landing/seattle_airbnb_synthetic/` → Bronze `bronze_synthetic.*` →
  Silver and Gold tables carry `data_origin`.
- New Gold facts: `fact_booking`, `fact_listing_day_status` (2015 + 2016) and `dim_guest`; per-review
  ratings join `fact_review`; historical snapshots feed SCD2 `dim_listing` and incremental-load tests.
- New measures: realized ADR, RevPAR, occupancy (booked nights ÷ available nights), lead time, length of
  stay and cancellation rate. Each lives in a **"Synthetic"** display folder, carries a *(synthetic)* suffix,
  and appears in visuals with a "Synthetic data" badge. Observed and estimated KPIs from doc 04 remain the
  default.
- DQ rules assert the injected defect counts and the 11 hard checks on every load.
