# 04 · KPI Catalog (semantic model measures, KPI tables, scorecard)

This catalog is the **single source of truth** for KPI definitions. It drives five things:

1. `gold.kpi_definition` (one row per KPI) and `gold.kpi_value` (KPI × period × scope), which together form the **KPI Metrics table**;
2. the DAX measures in `sm_seattle_airbnb` (display folder = KPI category);
3. the **Power BI scorecard** (metrics connected to report visuals, with targets from `ref_kpi_target`);
4. the dashboard tiles and data alerts;
5. reconciliation tests. Baselines come from [`assets/raw_data_profile.json`](assets/raw_data_profile.json), and both Spark (Gold) and DAX must reproduce them within **0.01%**.

**Stakeholder framing.** A Seattle short-term-rental market-intelligence team (a property-management
company or a city tourism and housing office) monitoring supply, pricing, availability, guest experience
and host quality.
**Targets are illustrative** (`is_illustrative = true`). The dataset contains no business targets.

Conventions: model table names are `'Date'`, `'Listing'`, `'Host'`, `'Neighbourhood'`, `'Amenity'`,
`'Listing Amenity'`, `'Listing Snapshot'`, `'Listing Calendar'`, `'Review'`, `'KPI Definition'`,
`'KPI Value'`, `'Occupancy Parameter'`. "↑" means higher is better.
Measures use `DIVIDE`, never `/`. `DISTINCTCOUNT` counts BLANK as a value, so use `DISTINCTCOUNTNOBLANK`
or precompute flags in Gold.

---

## A. Supply and market structure

| ID | KPI (measure name) | Definition | Baseline | Unit / format | Dir | Illustrative target |
|---|---|---|---:|---|:-:|---|
| K01 | **Active Listings** | Listings present in the selected snapshot | 3,818 | `#,0` | — | Monitor |
| K02 | **Active Hosts** | Distinct hosts with ≥ 1 active listing | 2,751 | `#,0` | — | Monitor |
| K03 | **Multi-listing Host Listing Share %** | Share of listings whose host has > 1 listing in the scrape (`host_listings_count_local > 1`) | 35.80% | `0.0%` | ↓ (policy lens) | ≤ 35% |
| K04 | **Entire Home Share %** | Share of listings with room type *Entire home/apt* | 66.55% | `0.0%` | ↓ (housing lens) | ≤ 65% |
| K05 | **Top-5 Neighbourhood Share %** | Listings in the 5 largest neighbourhoods ÷ all listings | 28.58% | `0.0%` | ↓ | ≤ 30% |
| K06 | **Professional Host Listing Share %** | Share of listings whose host has ≥ 3 local listings | 20.74% | `0.0%` | ↓ | ≤ 20% |

```dax
Active Listings =
VAR _snap = MAX ( 'Listing Snapshot'[snapshot_date_key] )   // latest snapshot in context
RETURN CALCULATE ( COUNTROWS ( 'Listing Snapshot' ), 'Listing Snapshot'[snapshot_date_key] = _snap )

Active Hosts =
VAR _snap = MAX ( 'Listing Snapshot'[snapshot_date_key] )
RETURN CALCULATE ( DISTINCTCOUNT ( 'Listing Snapshot'[host_sk] ), 'Listing Snapshot'[snapshot_date_key] = _snap )

Multi-listing Host Listing Share % =
DIVIDE ( CALCULATE ( [Active Listings], 'Listing Snapshot'[host_listings_count_local] > 1 ), [Active Listings] )

Entire Home Share % =
DIVIDE ( CALCULATE ( [Active Listings], 'Listing'[room_type] = "Entire home/apt" ), [Active Listings] )

Top-5 Neighbourhood Share % =
VAR _top5 = TOPN ( 5, ALL ( 'Neighbourhood'[neighbourhood] ), [Active Listings] )
RETURN DIVIDE ( CALCULATE ( [Active Listings], _top5 ), CALCULATE ( [Active Listings], ALL ( 'Neighbourhood' ) ) )

Professional Host Listing Share % =
DIVIDE ( CALCULATE ( [Active Listings], 'Listing Snapshot'[host_listings_count_local] >= 3 ), [Active Listings] )
```

> `host_listings_count_local` is copied onto `fact_listing_snapshot`. A filter on that fact column keeps
> the measure correct under neighbourhood filters without bi-directional relationships.

## B. Pricing

| ID | KPI | Definition | Baseline | Format | Dir | Target |
|---|---|---|---:|---|:-:|---|
| K07 | **Avg Asking Price** | Mean `nightly_price_usd` over **available** calendar nights (unavailable nights have no price) | $137.94 | `$#,0.00` | — | Monitor |
| K08 | **Median Base Price** | Median of `listings.price` (host default price) in the snapshot; avg = $127.98 | $100.00 | `$#,0` | — | Monitor |
| K09 | **Weekend Premium %** | Avg asking price on Fri and Sat nights ÷ other nights − 1 | 5.32% | `0.0%` | ↑ (revenue lens) | ≥ 6% |
| K10 | **Seasonal Price Index** | Avg asking price for the month ÷ avg for the calendar year (2016) | Jan 0.881 → Jul 1.103 | `0.000` | — | Monitor |
| K11 | **Avg Price per Guest** | Mean of `base_price_usd ÷ accommodates` | $41.27 | `$#,0.00` | — | Monitor |
| K12 | **Cleaning Fee Ratio %** | Mean of `cleaning_fee_usd ÷ base_price_usd`, only where a fee is specified | 46.74% | `0.0%` | ↓ | ≤ 40% |
| K13 | **Dynamic Pricing Adoption %** | Listings with > 1 distinct available-night price ÷ listings with ≥ 1 available night | 56.81% | `0.0%` | ↑ | ≥ 60% |

```dax
Avg Asking Price =
CALCULATE ( AVERAGE ( 'Listing Calendar'[nightly_price_usd] ), 'Listing Calendar'[is_available] = TRUE () )

Median Base Price = MEDIAN ( 'Listing Snapshot'[base_price_usd] )

Weekend Premium % =
DIVIDE (
    CALCULATE ( [Avg Asking Price], 'Date'[is_weekend_night] = TRUE () ),
    CALCULATE ( [Avg Asking Price], 'Date'[is_weekend_night] = FALSE () )
) - 1

Seasonal Price Index =
DIVIDE ( [Avg Asking Price], CALCULATE ( [Avg Asking Price], ALLEXCEPT ( 'Date', 'Date'[year] ) ) )

Avg Price per Guest = AVERAGE ( 'Listing Snapshot'[price_per_guest_usd] )
Cleaning Fee Ratio % = AVERAGE ( 'Listing Snapshot'[cleaning_fee_ratio] )   // null when no fee

Dynamic Pricing Adoption % =                                                 // flags precomputed in Gold
DIVIDE (
    CALCULATE ( [Active Listings], 'Listing Snapshot'[has_dynamic_pricing] = TRUE () ),
    CALCULATE ( [Active Listings], 'Listing Snapshot'[availability_365] > 0 )
)
```

`'Date'[is_weekend_night]` is TRUE for Friday and Saturday (the nights guests pay weekend rates).
`'Date'[is_weekend]` (Saturday and Sunday) is a separate column.

## C. Availability, occupancy and revenue (estimated)

> ⚠️ Calendar unavailability means **booked or blocked**. Occupancy and revenue come from the documented
> **Inside Airbnb "San Francisco model"** (`ref_occupancy_model`): `review_rate = 0.50`,
> `avg_stay = 3 nights` (or `minimum_nights` when larger), `cap = 70%`, with guest reviews from the
> 12 months before the snapshot (2015-01-04 … 2016-01-03, automated postings excluded). Every visual
> using C-KPIs carries the subtitle *"Estimated: modelled from reviews, not bookings."*

| ID | KPI | Definition | Baseline | Format | Dir | Target |
|---|---|---|---:|---|:-:|---|
| K14 | **Forward Availability Rate %** | Available listing-nights ÷ all listing-nights in the calendar window | 67.06% | `0.0%` | — | Monitor |
| K15 | **Unavailable Rate %** (booked or blocked) | 1 − K14 | 32.94% | `0.0%` | ↑ | ≥ 35% |
| K16 | **Est. Occupancy Rate** | Median `est_occupancy_rate` over listings with ≥ 1 guest review in the last 12 months (mean 25.02%) | 17.53% | `0.0%` | ↑ | ≥ 25% |
| K17 | **Est. Nights Booked** | Σ `est_nights_booked` | 281,767 | `#,0` | ↑ | Monitor |
| K18 | **Est. Annual Revenue** | Σ `est_nights_booked × base_price_usd` | $31,805,316 | `$#,0.0,,"M"` | ↑ | Monitor |
| K19 | **Est. Revenue per Listing** | K18 ÷ K01 | $8,330.36 | `$#,0` | ↑ | ≥ $9,000 |
| K20 | **Inactive Listing Share %** | Listings with 0 guest reviews in the last 12 months ÷ K01 (95 listings are blocked all year; 678 are open all year) | 19.20% | `0.0%` | ↓ | ≤ 15% |

```dax
Forward Availability Rate % =
DIVIDE ( CALCULATE ( COUNTROWS ( 'Listing Calendar' ), 'Listing Calendar'[is_available] = TRUE () ),
         COUNTROWS ( 'Listing Calendar' ) )

Unavailable Rate % = 1 - [Forward Availability Rate %]

Est. Occupancy Rate =                                             // default parameters, precomputed in Gold
MEDIANX ( FILTER ( 'Listing Snapshot', 'Listing Snapshot'[est_reviews_ltm] > 0 ), 'Listing Snapshot'[est_occupancy_rate] )

Est. Nights Booked = SUM ( 'Listing Snapshot'[est_nights_booked] )
Est. Annual Revenue = SUM ( 'Listing Snapshot'[est_annual_revenue_usd] )
Est. Revenue per Listing = DIVIDE ( [Est. Annual Revenue], [Active Listings] )
Inactive Listing Share % = DIVIDE ( CALCULATE ( [Active Listings], 'Listing Snapshot'[est_reviews_ltm] = 0 ), [Active Listings] )

// What-if variant: field parameters / numeric-range parameters for review rate, avg stay and cap
Est. Annual Revenue (What-if) =
VAR _rr = [Review Rate Value]  VAR _stay = [Avg Stay Value]  VAR _cap = [Occupancy Cap Value]
RETURN SUMX ( 'Listing Snapshot',
    VAR _n = MIN ( DIVIDE ( 'Listing Snapshot'[est_reviews_ltm], _rr )
                   * MAX ( _stay, 'Listing Snapshot'[minimum_nights_model] ), _cap * 365 )
    RETURN _n * 'Listing Snapshot'[base_price_usd] )
```

`minimum_nights_model` is `minimum_nights` with sentinel values above 365 replaced by the average stay.
The only affected listing (3594885: 1,000 minimum nights, 5 guest reviews in the last year) would
otherwise hit the 70% cap and add 225.5 nights and $33,825 of phantom revenue. The baselines above already
use the cleansed rule, and the Spark reconciliation test asserts it (raw-rule K18 = $31,839,141).

## D. Guest experience

| ID | KPI | Definition | Baseline | Format | Dir | Target |
|---|---|---|---:|---|:-:|---|
| K21 | **Avg Review Score** | Mean `review_scores_rating` (0–100) over rated listings | 94.54 | `0.0` | ↑ | ≥ 95.0 |
| K22 | **Top-rated Listing Share %** | Rated listings with score ≥ 95 ÷ rated listings | 63.80% | `0.0%` | ↑ | ≥ 65% |
| K23 | **Guest Reviews** (+ YoY %) | Review rows excluding automated postings and probable duplicates; YoY via `SAMEPERIODLASTYEAR` | 84,053 total; 2015 = 51,977, 2014 = 20,173 → **+157.66%** | `#,0` / `0.0%` | ↑ | YoY ≥ +25% |
| K24 | **Avg Reviews per Month** | Mean `reviews_per_month` over listings with reviews | 2.08 | `0.00` | ↑ | ≥ 2.0 |
| K25 | **Positive Sentiment Share %** | Guest reviews labelled `positive` ÷ guest reviews with a sentiment label | computed after enrichment | `0.0%` | ↑ | ≥ 90% |
| K26 | **Net Sentiment Score** | % positive − % negative (mixed and neutral excluded from the numerator) | computed after enrichment | `+0.0;-0.0` (pts) | ↑ | ≥ +85 |
| K27 | **Host Cancellation Posting Rate %** | Automated cancellation postings ÷ all review rows | 0.94% (796) | `0.00%` | ↓ | ≤ 0.75% |
| K28 | **Non-English Review Share %** | Guest reviews whose detected language ≠ `en` ÷ guest reviews with a detected language | ≈ 1.23% (langdetect) | `0.00%` | — | Monitor |

```dax
Avg Review Score = AVERAGE ( 'Listing Snapshot'[review_scores_rating] )

Top-rated Listing Share % =
DIVIDE ( CALCULATE ( [Active Listings], 'Listing Snapshot'[review_scores_rating] >= 95 ),
         CALCULATE ( [Active Listings], NOT ISBLANK ( 'Listing Snapshot'[review_scores_rating] ) ) )

Guest Reviews =
CALCULATE ( COUNTROWS ( 'Review' ), 'Review'[is_automated_cancellation] = FALSE (), 'Review'[is_probable_duplicate] = FALSE () )

Guest Reviews PY = CALCULATE ( [Guest Reviews], SAMEPERIODLASTYEAR ( 'Date'[date] ) )
Guest Reviews YoY % = DIVIDE ( [Guest Reviews] - [Guest Reviews PY], [Guest Reviews PY] )

Positive Sentiment Share % =
DIVIDE ( CALCULATE ( [Guest Reviews], 'Review'[sentiment_label] = "positive" ),
         CALCULATE ( [Guest Reviews], NOT ISBLANK ( 'Review'[sentiment_label] ) ) )

Net Sentiment Score =
100 * ( [Positive Sentiment Share %]
        - DIVIDE ( CALCULATE ( [Guest Reviews], 'Review'[sentiment_label] = "negative" ),
                   CALCULATE ( [Guest Reviews], NOT ISBLANK ( 'Review'[sentiment_label] ) ) ) )

Host Cancellation Posting Rate % =
DIVIDE ( CALCULATE ( COUNTROWS ( 'Review' ), 'Review'[is_automated_cancellation] = TRUE () ), COUNTROWS ( 'Review' ) )
```

YoY must exclude partial years. 2016 holds only 3 days (219 guest reviews), so year-level visuals use
`'Date'[is_complete_year]` or show a "partial period" marker.

## E. Host quality

| ID | KPI | Definition | Baseline | Format | Dir | Target |
|---|---|---|---:|---|:-:|---|
| K29 | **Superhost Listing Share %** | Listings of superhosts ÷ listings with a known superhost flag (host share = 19.53%) | 20.39% | `0.0%` | ↑ | ≥ 25% |
| K30 | **Avg Host Response Rate %** | Host-level mean of `host_response_rate_pct` (hosts with response data) | 94.60% | `0.0%` | ↑ | ≥ 95% |
| K31 | **Hosts Responding Within 1h %** | Hosts with `host_response_time = within an hour` ÷ all hosts | 39.22% | `0.0%` | ↑ | ≥ 50% |
| K32 | **Identity-verified Host Share %** | Verified hosts ÷ hosts with a known flag | 75.19% | `0.0%` | ↑ | ≥ 80% |
| K33 | **Instant Bookable Share %** | Instant-bookable listings ÷ K01 | 15.48% | `0.0%` | ↑ | ≥ 25% |
| K34 | **Avg Host Tenure (yrs)** | Host-level mean of years from `host_since` to the snapshot date | 2.07 | `0.0` | ↑ | Monitor |

```dax
Superhost Listing Share % =
DIVIDE ( CALCULATE ( [Active Listings], 'Host'[host_is_superhost] = TRUE () ),
         CALCULATE ( [Active Listings], NOT ISBLANK ( 'Host'[host_is_superhost] ) ) )

// Host-grain measures: iterate hosts reachable through the fact so neighbourhood filters apply
Avg Host Response Rate % =
DIVIDE ( AVERAGEX ( SUMMARIZE ( 'Listing Snapshot', 'Host'[host_sk], 'Host'[host_response_rate_pct] ),
                    'Host'[host_response_rate_pct] ), 100 )

Hosts Responding Within 1h % =
DIVIDE ( COUNTROWS ( FILTER ( SUMMARIZE ( 'Listing Snapshot', 'Host'[host_sk], 'Host'[host_response_time] ),
                              'Host'[host_response_time] = "within an hour" ) ),
         [Active Hosts] )

Identity-verified Host Share % =
VAR _h = SUMMARIZE ( 'Listing Snapshot', 'Host'[host_sk], 'Host'[host_identity_verified] )
RETURN DIVIDE ( COUNTROWS ( FILTER ( _h, 'Host'[host_identity_verified] = TRUE () ) ),
                COUNTROWS ( FILTER ( _h, NOT ISBLANK ( 'Host'[host_identity_verified] ) ) ) )

Instant Bookable Share % = DIVIDE ( CALCULATE ( [Active Listings], 'Listing'[instant_bookable] = TRUE () ), [Active Listings] )

Avg Host Tenure (yrs) =
AVERAGEX ( SUMMARIZE ( 'Listing Snapshot', 'Host'[host_sk], 'Host'[host_tenure_years] ), 'Host'[host_tenure_years] )
```

## F. Data platform health (ops KPIs)

| ID | KPI | Definition | Expected | Format | Dir | Target |
|---|---|---|---:|---|:-:|---|
| K35 | **DQ Rule Pass Rate %** | Passed rule evaluations ÷ all evaluations in the latest run (`ops.dq_result`) | 100% of *critical* rules | `0.00%` | ↑ | ≥ 99.5% |
| K36 | **Quarantined Rows** | Rows written to `quarantine.*` in the latest run (defects are *flagged*, not quarantined; quarantine is for hard failures only) | 0 | `#,0` | ↓ | 0 |
| K37 | **Data Freshness (h)** | Hours since the last successful Gold load (`ops.pipeline_run`) | — | `0.0` | ↓ | ≤ 24 |
| K38 | **Pipeline Success Rate %** | Successful master-pipeline runs ÷ all runs in the last 30 days | — | `0.0%` | ↑ | ≥ 95% |

---

## G. KPI tables in Gold (the "KPI Metrics table")

```text
gold.kpi_definition  (kpi_id PK, kpi_name, category, description, business_question, unit, format_string,
                      direction ['up','down','none'], dax_measure_name, grain, caveat, is_estimated BOOLEAN,
                      target_value, amber_threshold, red_threshold, is_illustrative_target BOOLEAN,
                      owner, sort_order)
gold.kpi_value       (kpi_id FK, period_key INT (yyyymmdd of period end), period_grain ['snapshot','month','year'],
                      scope_type ['city','neighbourhood_group','neighbourhood','room_type'], scope_value,
                      value DOUBLE, target_value DOUBLE, variance DOUBLE, status ['on_track','at_risk','off_track','n/a'],
                      computed_by ['spark'], _batch_id, _load_ts)
```

* `kpi_value` is computed in Spark (`nb_33_gold_kpi_values`) from the Gold star schema, at city level plus
  one breakdown per scope type. It is the **independent oracle** that DAX measures are reconciled against
  (`nb_91_semantic_model_tests`, tolerance 0.01%).
* Status rule for `direction = up`: `value ≥ target` → on_track; `value ≥ amber_threshold` → at_risk;
  otherwise off_track. The rule is mirrored for `down`.
* An optional history table (`wh_seattle_airbnb.kpi.kpi_value_history`, T-SQL stored procedure) keeps a
  row for every run so the scorecard can show trends once more snapshots are loaded.

## H. Scorecard mapping (Power BI Metrics)

Build one scorecard, **`sc_seattle_airbnb_kpis`**, with five metric groups: Supply, Pricing,
Availability & Revenue (estimated), Guest Experience, Host Quality. Each metric is **connected** to a card
visual on the report page *KPI Scorecard*, so its current value refreshes with the model.
Targets come from `ref_kpi_target`. Status rules use the thresholds above. Add submetrics per
neighbourhood group for K16, K19, K21 and K29 by hand; **scorecard Hierarchies were removed on
2026-04-15**, so don't use them. Ops KPIs (K35–K38) go on a second scorecard, `sc_platform_health`.
