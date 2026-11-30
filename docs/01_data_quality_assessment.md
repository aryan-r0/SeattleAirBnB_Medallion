# 01 · Data Quality Assessment: Seattle Airbnb dataset

> **Scope.** This assessment covers the three CSVs in `SeattleAirBnB.zip` (`listings.csv`, `calendar.csv`,
> `reviews.csv`), judged for **this assignment**: a production-grade Microsoft Fabric medallion pipeline
> that ends in a Power BI semantic model, reports, a dashboard and KPI metrics.
> Every number below was measured on the actual files with `tools/profile_raw_data.py`, plus a check of
> the Spark 4.1 CSV reader (the Spark version in Fabric Runtime 2.0). The machine-readable results are in
> [`docs/assets/raw_data_profile.json`](assets/raw_data_profile.json).

---

## 1. Verdict

| | Score |
|---|---|
| **Overall fitness for this assignment** | **6.5 / 10** |
| Technical quality of the data that *is* present | 8.5 / 10 |
| Business completeness for the KPIs a stakeholder expects (revenue, occupancy, bookings) | 4 / 10 |
| Achievable score with the recommended enrichments (§6) | ≈ 8 / 10 |

**In one paragraph.** This is the public Inside Airbnb scrape of Seattle taken on **2016‑01‑04**: 3,818
listings, a forward-looking 365‑day availability calendar (1,393,570 rows) and 84,849 guest reviews dating
back to 2009. Its *structural* quality is excellent. Primary keys are unique, there are zero orphan
records, the calendar grid is complete (exactly 365 days for every listing), and the summary columns in
`listings` reconcile 100% with the detail files. It is also dirty in realistic, teachable ways (currency
strings, `N/A` literals, `t/f` booleans, arrays stored as text, multi-line quoted CSV fields, inconsistent
city and zip codes), which gives a Silver layer genuine work to do. It loses points because it has **no
booking or transaction data**. Occupancy and revenue can only be *estimated*, and an unavailable calendar
day means "booked **or** blocked by the host". It is also a **single snapshot**, which limits SCD2,
incremental loads and trend analysis. And it is **ten years old**.

---

## 2. Scoring rubric (weighted for this assignment)

| # | Criterion | Weight | Score | Evidence |
|---|---|---:|---:|---|
| 1 | Structural integrity: keys, referential integrity, completeness | 15% | 10 | Unique `listings.id` and `reviews.id`; 0 calendar or review orphans; 365/365 calendar rows for all 3,818 listings; 0 duplicate `(listing_id, date)` pairs |
| 2 | Internal consistency across files | — (in #1) | 10 | `number_of_reviews` = count of review rows for 3,818/3,818 listings; `first/last_review` match min/max review dates 3,191/3,191; `availability_30/60/90/365` match the calendar 100%; calendar `price` is blank exactly when `available = f` |
| 3 | Relational richness for a star schema | 15% | 8 | Supports 5 dimensions (date, listing, host, neighbourhood, amenity) + 3 facts + 1 bridge; one city, one scrape |
| 4 | "Teachable" messiness that justifies a Silver layer | 10% | 9 | See §4. Defects are realistic and fixable, with no corruption |
| 5 | Business-metric completeness | 20% | 4 | No reservations, stay nights, paid prices, fees or cancellations beyond 796 automated postings; occupancy and revenue must be modelled |
| 6 | Temporal depth: trends, time intelligence, incremental, SCD | 15% | 4 | One snapshot; calendar is forward-only (2016‑01‑04 → 2017‑01‑02); reviews give a 2009–2016 trend line |
| 7 | Volume realism for Fabric and Direct Lake | 5% | 6 | 1.39 M fact rows: good for demos, far below any guardrail |
| 8 | Text and geo enrichment potential (AI functions, maps) | 10% | 9 | 84 K reviews (98.7% English), lat/long on every listing; descriptions truncated at 1,000 characters; no boundary GeoJSON |
| 9 | Freshness and relevance | 5% | 3 | 2016 data, so any "current market" claim would be misleading |
| 10 | Shipped metadata and documentation | 5% | 5 | No data dictionary in the zip; reconstructed in [`03_data_dictionary.md`](03_data_dictionary.md) |
| | **Weighted total** | **100%** | **6.6 → 6.5** | |

---

## 3. Dataset at a glance

| File | Bytes | Physical lines | **Logical records** | Columns | Grain | SHA‑256 (first 12) |
|---|---:|---:|---:|---:|---|---|
| `listings.csv` | 16,871,061 | 10,467 | **3,818** | 92 | 1 row per listing at scrape time | `7960e038e927` |
| `calendar.csv` | 36,650,955 | 1,393,571 | **1,393,570** | 4 | listing × date (365 days forward) | `4da5e74ad305` |
| `reviews.csv` | 36,592,035 | 148,423 | **84,849** | 6 | 1 row per review | `54e3590a8691` |

* Snapshot: `scrape_id = 20160104002432`, `last_scraped = 2016‑01‑04` (constant).
* 2,751 distinct hosts (466 with more than one listing; the largest has 46 listings in Seattle).
* 87 neighbourhoods in 17 neighbourhood groups. The catch-all group **"Other neighborhoods" holds 794 listings (20.8%)**.
* Reviews run from 2009‑06‑07 to 2016‑01‑03; 75,730 distinct reviewers.
* Encoding is UTF‑8 without a BOM, with LF record separators. Some quoted fields contain CR/LF.

> ⚠️ **Physical lines ≠ records.** `listings.csv` has 10,467 physical lines but 3,818 records, and
> `reviews.csv` has 148,423 lines but 84,849 records, because text fields contain embedded line breaks.

---

## 4. Findings: what is wrong, how much, and what to do

Severity: 🔴 breaks the pipeline or corrupts KPIs if ignored · 🟠 skews analysis · 🟡 cosmetic or low impact.

### 4.1 Parsing traps (Bronze)

| Sev | Finding | Measured impact | Required handling |
|---|---|---|---|
| 🔴 | **Multi-line quoted fields + RFC‑4180 doubled quotes.** `host_about` (1,242 rows with `\r`), review `comments` (18,508 with newlines), one `zipcode` (`"99\n98122"`); `amenities` uses `""` inside quotes | With Spark 4.1 default options: **listings read as 7,868 rows (should be 3,818)** with 4,049 garbled rows; **reviews read as 125,742 rows (should be 84,849)** with 40,880 garbled rows | Read with `header=true, multiLine=true, quote='"', escape='"', encoding=UTF-8, inferSchema=false`, an explicit all‑string schema and `_corrupt_record`. **Verified: exact counts, 0 corrupt rows.** Reconcile against the golden counts on every run |
| 🔴 | **pandas default NA parsing destroys real values.** Reviewer names `Nan` (13) and `Na` (4); literal `N/A` tokens become indistinguishable from nulls | Silent data loss in any pandas or Python-notebook path | `dtype=str, keep_default_na=False` everywhere; Spark keeps these values intact (verified) |
| 🟠 | **Pseudo-null tokens** | `host_response_time` and `host_response_rate` = `N/A` ×521; `host_acceptance_rate` = `N/A` ×771; `amenities = {}` ×45; `host_verifications` = `None` ×2, `[]` ×1; `notes` = `n/a`/`na` ×4; one `neighborhood_overview = '-'` | Map to null or an empty array in Silver, with an explicit token list. Never rely on default null detection |
| 🟠 | **Typed values stored as strings** | Currency `"$1,000.00"` (1 listing price; **697 calendar prices** contain a thousands separator); percentages `"96%"`; booleans `t/f`; Postgres arrays `{TV,"Cable TV",...}`; Python lists `['email', 'phone']` | Strip `$` and `,` and cast to `DECIMAL(10,2)`; parse `%`; map `t/f`; parse both array syntaxes; a unit test for every parser |

### 4.2 Content defects (Silver)

| Sev | Finding | Measured | Handling |
|---|---|---|---|
| 🟠 | City spelled 7 ways | `Seattle` 3,810 · `West Seattle` 2 · `Seattle ` (trailing space) 2 · `Ballard, Seattle` 1 · `西雅图` 1 · `Phinney Ridge Seattle` 1 · `seattle` 1 | Standardize to `Seattle` and keep `city_raw` |
| 🟡 | State casing | `WA` 3,817 · `wa` 1 | Upper-case |
| 🟠 | Zip codes | 7 blank, 1 malformed (`99\n98122`) | Extract the last 5-digit token; impute blanks from the nearest listing (haversine) and set `zipcode_imputed = true` |
| 🟠 | Host-entered `neighbourhood` disagrees with Airbnb's `neighbourhood_cleansed` | 1,185 of 3,402 non-blank rows; 416 blank | Use `neighbourhood_cleansed` + `neighbourhood_group_cleansed` only |
| 🟠 | Outliers and sentinels in stay rules | `minimum_nights` ∈ {31, **1000**}; `maximum_nights` ∈ {1825, **100000**}; 1,125 is Airbnb's maximum | Flag; cap `maximum_nights` at 1,125; exclude `minimum_nights > 365` from the occupancy model |
| 🟠 | Guest counts | `guests_included = 0` ×92; `guests_included > accommodates` ×22 | Floor at 1, cap at `accommodates`, set flags |
| 🟡 | Missing or degenerate property fields | `bathrooms` null ×16 (0 ×8), `bedrooms` null ×6 (**0 ×372 = studios, valid**), `beds` null ×1, `property_type` blank ×1 | Keep nulls (never impute 0); `property_type` → `Unknown`; derive `is_studio` |
| 🟠 | Weekly and monthly prices with no discount | `weekly_price > 7 × price` for 460 listings; `monthly_price > 30 × price` for 115 | Flag only. Do not "fix" business data |
| 🟡 | Amenity vocabulary | 41 tokens; `Washer / Dryer` (2) duplicates `Washer` + `Dryer`; `Internet` ≠ `Wireless Internet` | Canonicalize to **40 amenities** (bridge = **54,820** rows) and add an `amenity_category` reference |
| 🟠 | **Text truncated at 1,000 characters** | `description` 2,857 rows (74.8%), `space` 1,090, `neighborhood_overview` 217, `transit` 97, `notes` 72 | Flag `*_is_truncated`; do not run "description length" analytics; NLP must tolerate truncation |
| 🟡 | Listing names are not unique | 51 rows share a name | Never use `name` as a key |
| 🟠 | Review ratings have a strong ceiling effect | Median `review_scores_rating` 96; mean 94.54; 63.8% of rated listings ≥ 95; minimum 20 | Report distributions and percentile bands, and pair with derived sentiment |
| 🟡 | Listings with reviews but no score | 20 | Keep null; separate "not rated" from "no reviews" |
| 🟠 | **Automated cancellation postings sit in `reviews.csv`** ("The host canceled this reservation N days before arrival. This is an automated posting.") | 796 (0.94%) | Set `is_automated_cancellation`, parse `days_before_arrival`, **exclude from sentiment and review KPIs**, and reuse as a host-cancellation KPI |
| 🟡 | Rows sharing `(listing_id, reviewer_id, date)` | 2 pairs. Listing 447523: two **automated cancellation postings for different reservations** ("47" vs "53 days before arrival"), so two real events and **not** duplicates. Listing 3533224: one guest left a full review plus a 3-character follow-up the same day | Run duplicate detection on **guest reviews only**; flag `is_same_day_repeat` (1 pair, keep both). Future-proof rule: text similarity ≥ 0.95 → `is_probable_duplicate` (0 today) |
| 🟡 | Reviews dated before `host_since` | 87 | Flag only (account history changes); do not drop |
| 🟡 | Blank or near-blank comments | 17 blank, 115 under 10 characters (e.g. `.`, `Ok`, `よかった。`) | Keep the review; exclude from sentiment |
| 🟡 | Non-English reviews | 1,036 (1.23%): fr 240, de 213, zh 183, es 80, ko 51 … | Detect language, then translate (Fabric AI Functions) or exclude from English-only sentiment |
| 🟡 | Host attributes repeated on every listing | 0 inconsistencies across 466 multi-listing hosts | Extract a clean `host` entity; 2 listings have blank host profiles, so mark `host_profile_missing` |
| 🟡 | `host_listings_count` vs `calculated_host_listings_count` | Equal in 3,189/3,818 rows; max 502 vs 37 | The first counts the host's listings **across Airbnb**, the second **in this scrape**. Use the calculated one for local concentration KPIs |
| 🟡 | Constant or useless columns | `scrape_id`, `last_scraped`, `calendar_last_scraped`, `experiences_offered = none`, `market`, `country(_code)`, `has_availability = t`, `requires_license = f`, `jurisdiction_names`, `host_total_listings_count` (= `host_listings_count`) | Keep in Bronze/Silver for lineage; drop from Gold |

### 4.3 Semantic traps (Gold and KPIs)

| Sev | Trap | Why it matters | Rule |
|---|---|---|---|
| 🔴 | **Calendar `available = f` ≠ "booked"** | Hosts block dates too. 95 listings are unavailable all 365 days (blocked or delisted, not "100% occupied"); 678 are open all 365 days | Report **"Unavailable (booked or blocked) rate"**, never "occupancy", from the calendar. Use a documented estimation model for occupancy (§4.4) |
| 🔴 | **Forward-looking booking-curve bias** | Unavailability is 44.6% for Jan‑2016 but 26.4% for Dec‑2016 because near-term dates have had more time to fill | Never compare months as if they were demand; label visuals "as observed on 2016‑01‑04" |
| 🟠 | Calendar prices exist only for available days | 459,028 blank prices are **by design** | "Average asking price" = mean over available nights ($137.94). The price of booked nights is unknown |
| 🟠 | `listings.price` is a default, not today's price | It matches the 2016‑01‑04 calendar price for only 1,140 of 1,735 available listings (65.7%); 2,115 listings use dynamic pricing | Use the calendar for price analytics and `listings.price` as "base price" |
| 🟠 | Partial periods | Jan‑2017 has only 2 days (7,636 rows); 2016 reviews cover only 3 days (223 rows) | Exclude partial periods from month/year comparisons, or flag them |
| 🟠 | Price anomalies against base price | calendar/base ratio from 0.06 to 8.38 | Flag ratios < 0.2 or > 5 as `price_anomaly` |

### 4.4 Occupancy and revenue must be modelled (documented assumption)

The dataset has no bookings, so the project adopts the **Inside Airbnb "San Francisco model"**:
`est_nights = min( reviews_LTM / review_rate × max(avg_stay, minimum_nights_model), cap × 365 )`. The
parameters are `review_rate = 0.50`, `avg_stay = 3 nights` and `cap = 70%`; reviews_LTM covers
2015‑01‑04..2016‑01‑03 and excludes automated postings. `minimum_nights_model` replaces sentinel values
above 365 with the average stay; listing 3594885 claims 1,000 minimum nights yet has 5 guest reviews in
the last year. Using the raw value would put that listing at the cap and add about $34 K of phantom
revenue. The parameters live in a reference table so a report "what-if" can change them.

| Baseline (raw data) | Value |
|---|---|
| Listings with ≥ 1 guest review in the last 12 months | 3,085 |
| Median / mean estimated occupancy (active listings) | 17.5% / 25.0% |
| Listings hitting the 70% cap | 322 |
| Estimated nights booked (all listings) | 281,767 |
| Estimated annual revenue (all listings) | **$31.81 M** (≈ $8,330 per listing) |

> These are **estimates**, and every revenue or occupancy visual must say so (subtitle or tooltip). Full
> KPI definitions and all baselines are in [`04_kpi_catalog.md`](04_kpi_catalog.md).

---

## 5. Missing data

### 5.1 Missing values inside the provided files

| Column(s) | Missing | Nature | Treatment |
|---|---:|---|---|
| `license` | **100%** | Never populated (Seattle STR licensing started later) | Drop from Gold |
| `square_feet` | **97.46%** (+5 zeros) | Optional host field | Drop from the model (unusable) |
| `monthly_price` | 60.27% | Optional | Null = "no monthly rate" |
| `security_deposit` | 51.13% | Optional | Null = "none specified"; exclude from cost metrics |
| `weekly_price` | 47.38% | Optional | Null = "no weekly rate" |
| `notes` | 41.96% | Free text | Keep null |
| `neighborhood_overview` | 27.03% | Free text | Keep null |
| `cleaning_fee` | 26.98% | Optional | Null = not specified (treat as $0 only in an explicit "total stay cost" scenario, with a flag) |
| `transit` | 24.46% | Free text | Keep null |
| `host_about` | 22.50% | Free text | Keep null |
| `review_scores_*` (7 columns) | 16.95–17.23% | 627 listings without reviews + 20 rated without scores | Keep null; distinguish *no reviews* from *not rated* |
| `first_review`, `last_review`, `reviews_per_month` | 16.42% | Listings without reviews | Keep null |
| `space` | 14.90% | Free text | Keep null |
| `neighbourhood` (host-entered) | 10.90% | Superseded by `neighbourhood_cleansed` (0% missing) | Ignore in Gold |
| `thumbnail_url`, `medium_url`, `xl_picture_url` | 8.38% | Image variants (`picture_url` is 100% populated) | Keep `picture_url` only. 2016 CDN links are probably dead, so don't rely on images in visuals |
| `host_neighbourhood` | 7.86% | Optional | Keep null |
| `summary` | 4.64% | Free text | Keep null |
| `host_response_time` / `_rate` | 13.7% (521 `N/A` + 2 blank) | Host never received messages | Null + "No response data" band |
| `host_acceptance_rate` | 20.2% (771 `N/A` + 2 blank); populated values are almost all `100%` | Near-constant | Exclude from KPIs |
| `bathrooms` / `bedrooms` / `beds` | 16 / 6 / 1 | Missing | Keep null |
| `zipcode` | 7 blank + 1 malformed | Missing or corrupt | Impute from nearest neighbour, then flag |
| Host profile (`host_name`, `host_since`, …) | 2 listings | Missing profile | `host_profile_missing = true` |
| `property_type` | 1 | Missing | `Unknown` |
| `calendar.price` | 32.94% | **Not missing**: blank exactly when unavailable | Keep null and document |
| `reviews.comments` | 17 blank | Empty review | Keep; exclude from sentiment |
| `description`, `space`, … (truncated) | 2,857 / 1,090 rows cut at 1,000 characters | Partially missing text | Flag |

### 5.2 Data the assignment needs that the dataset does not contain

| # | Missing for the assignment | Consequence | Mitigation in this project |
|---|---|---|---|
| 1 | **Reservations and transactions** (booking date, stay dates, nights, guests, amount paid, fees, cancellations) | No true occupancy, realized ADR, RevPAR, revenue, lead time or length of stay | Documented estimation model (§4.4); KPIs labelled *estimated*; a calendar-based *unavailable rate* |
| 2 | **Booked vs blocked flag** on calendar days | Calendar unavailability mixes demand and host behaviour | Report as "booked or blocked"; flag fully-blocked listings |
| 3 | **Historical snapshots** (Inside Airbnb publishes several per year) | No real SCD2 history, churn, price-change history or true incremental loads | Build SCD2- and snapshot-ready pipelines; test them with a clearly-labelled *synthetic* second snapshot; optionally ingest more real scrapes |
| 4 | **Past calendar** (only 365 days forward) | Calendar time intelligence limited to 2016 | Use reviews (2009–2016) for long-run trends |
| 5 | **Per-review star ratings** | Only listing-level aggregates; no rating trend over time | Derive sentiment from text (AI Functions, with a VADER fallback) |
| 6 | **Guest attributes** (origin, segment, party size) | No guest segmentation | Out of scope; reviewer repeat-rate only |
| 7 | **Neighbourhood boundary geometry** (`neighbourhoods.geojson`, published separately by Inside Airbnb) | No choropleth or shape map | Point and heat maps from lat/long; optional GeoJSON enrichment |
| 8 | **Host costs, platform fees, taxes** | No margin or profitability KPIs | Out of scope (stated in the report's "About the data" page) |
| 9 | **Licensing and regulatory data** | No compliance analytics (`license` 100% empty) | Out of scope |
| 10 | **Business targets and benchmarks** for KPI goals | Scorecard targets cannot come from the data | Curated `ref_kpi_target` reference table (Dataflow Gen2), explicitly marked *illustrative* |
| 11 | **Data dictionary and metadata** | Column semantics must be inferred | Reconstructed in [`03_data_dictionary.md`](03_data_dictionary.md) from Inside Airbnb conventions plus profiling |
| 12 | **Amenity taxonomy** | 40 flat tokens | Curated `ref_amenity_category` reference table |
| 13 | **Explicit currency and time zone** | Implicitly USD, America/Los_Angeles | Declared in Silver metadata and model descriptions |
| 14 | **External demand context** (events, hotel benchmarks, tourism) | No causal seasonality analysis | Optional enrichment (Seattle public holidays and events calendar) |

---

## 6. Recommendations that raise the score to ≈ 8/10

1. **Add 2–4 more Inside Airbnb Seattle scrapes** (same schema). This enables real SCD2, incremental loads, listing churn and price-change analytics: +1.0.
2. **Add `neighbourhoods.geojson`** for shape maps and spatial joins (zip imputation, neighbourhood centroids): +0.25.
3. **Formalize the occupancy model** as a reference table with what-if parameters and label every estimate: +0.25 (credibility).
4. **Curate reference data** (`ref_kpi_target`, `ref_amenity_category`, `ref_property_type_group`) with Dataflow Gen2: +0.25.
5. **Enrich reviews with AI** (language, translation, sentiment, topic classification) to compensate for the missing per-review ratings: +0.25.

## 7. Reproducibility

```bash
python tools/profile_raw_data.py --input data/raw/SeattleAirBnB.zip --output docs/assets/raw_data_profile.json
python tools/make_sample_fixture.py --input data/raw/SeattleAirBnB.zip --output data/sample
```

The profile JSON is the **golden reference**. Bronze row counts, Silver anomaly counts, Gold KPIs and DAX
measures are all asserted against it by the test suite the master prompt specifies.
