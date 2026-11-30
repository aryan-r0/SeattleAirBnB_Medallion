# 03 · Data Dictionary and Bronze → Silver → Gold Mapping

Source: Inside Airbnb, Seattle WA, scrape `2016-01-04`. Null % = blank strings measured on the raw file
(pseudo-null tokens are listed separately). Types are Spark/Delta types. **Bronze stores every source
column as `STRING`** plus audit columns; typing starts in Silver.

Legend for **Gold target**: `DL` = dim_listing, `DH` = dim_host, `DN` = dim_neighbourhood,
`DA`/`BLA` = dim_amenity / bridge_listing_amenity, `FS` = fact_listing_snapshot,
`FC` = fact_listing_calendar_day, `FR` = fact_review, `—` = Silver only (lineage), `✗` = dropped.

Universal Silver rules (apply to every string column unless overridden):
`trim` → empty string becomes null → the exact pseudo-null token set
`{'N/A','n/a','na','-','None','[]','{}'}` becomes null (or an empty array for array columns). This
**excludes person-name columns**: `Nan` and `Na` are real names. Spark reads empty CSV fields as null
already (verified), so the rule mostly protects pandas and Python-notebook code paths.

---

## 1. Bronze audit columns (all Bronze tables)

| Column | Type | Description |
|---|---|---|
| `_batch_id` | STRING | Pipeline run id (`@pipeline().RunId`), or a UUID for manual runs |
| `_ingest_ts` | TIMESTAMP | UTC ingestion time |
| `_ingest_date` | DATE | Partition column |
| `_source_file` | STRING | Full OneLake path of the archived raw file |
| `_source_file_modified_ts` | TIMESTAMP | File modification time from `notebookutils.fs.ls` / Spark `_metadata.file_modification_time` |
| `_source_file_sha256` | STRING | Checksum, used to reconcile against [`assets/raw_data_profile.json`](assets/raw_data_profile.json) |
| `_record_hash` | STRING | `sha2(concat_ws('‖', all source columns), 256)`; drives change detection in Silver |
| `_corrupt_record` | STRING | Spark PERMISSIVE corrupt-row capture; must be 0 rows with the verified reader options |

Reader contract (verified with Spark 4.1.1 on the real files):
`format=csv, header=true, multiLine=true, quote='"', escape='"', encoding='UTF-8', inferSchema=false, mode=PERMISSIVE, columnNameOfCorruptRecord='_corrupt_record'`
and an **explicit all-string schema including `_corrupt_record`**. Without `multiLine` and `escape`,
listings parse to 7,868 rows and reviews to 125,742 rows.

---

## 2. `listings.csv` (3,818 rows × 92 columns) → `silver.listing`, `silver.host`, `silver.listing_amenity`

### 2.1 Identity and scrape metadata

| Source column | Raw example | Null % | Silver column : type | Rule | Gold |
|---|---|---:|---|---|---|
| `id` | `241032` | 0 | `listing_id : BIGINT` | NOT NULL, unique (PK) | DL, FS, FC, FR, BLA |
| `listing_url` | `https://www.airbnb.com/rooms/241032` | 0 | `listing_url : STRING` | Validate it ends with `/rooms/{id}` | DL (data category: Web URL) |
| `scrape_id` | `20160104002432` | 0 | `scrape_id : BIGINT` | Constant; becomes the snapshot identifier | — |
| `last_scraped` | `2016-01-04` | 0 | `snapshot_date : DATE` | Constant; part of snapshot grain | FS, FC (`snapshot_date_key`) |
| `calendar_last_scraped` | `2016-01-04` | 0 | `calendar_last_scraped : DATE` | Constant | — |
| `experiences_offered` | `none` | 0 | — | Constant `none` | ✗ |

### 2.2 Descriptive text

| Source column | Null % | Silver column : type | Rule | Gold |
|---|---:|---|---|---|
| `name` | 0 | `listing_name : STRING` | Collapse whitespace; **not unique (51 duplicates)** | DL |
| `summary` | 4.64 | `summary : STRING` | Universal rules | — |
| `space` | 14.90 | `space : STRING`, `space_is_truncated : BOOLEAN` | `length = 1000` → truncated (1,090 rows) | — |
| `description` | 0 | `description : STRING`, `description_is_truncated : BOOLEAN` | 2,857 rows truncated at 1,000 characters | DL (`description_is_truncated` only) |
| `neighborhood_overview` | 27.03 | `neighborhood_overview : STRING` | One `-` token → null | — |
| `notes` | 41.96 | `notes : STRING` | `n/a` ×3, `na` ×1 → null | — |
| `transit` | 24.46 | `transit : STRING` | Universal rules | — |
| `thumbnail_url`, `medium_url`, `xl_picture_url` | 8.38 | same names : STRING | Keep in Silver | ✗ |
| `picture_url` | 0 | `picture_url : STRING` | 2016 CDN links are probably dead | DL (data category: Image URL, optional) |

### 2.3 Host attributes → `silver.host` (deduplicated by `host_id`; 2,751 rows, 0 attribute drift)

| Source column | Raw example | Null % (pseudo-null) | Silver column : type | Rule | Gold |
|---|---|---:|---|---|---|
| `host_id` | `956883` | 0 | `host_id : BIGINT` | PK of `silver.host`; FK on `silver.listing` | DH, FS, FC, FR |
| `host_url` | `https://www.airbnb.com/users/show/956883` | 0 | `host_url : STRING` | — | DH |
| `host_name` | `Maija` | 0.05 | `host_name : STRING` | Personal data: OLS-hidden in the model. `Nan` is a valid name | DH (restricted) |
| `host_since` | `2011-08-11` | 0.05 | `host_since : DATE` | 2 listings blank → `host_profile_missing = true` | DH (+ `host_tenure_years` as of snapshot) |
| `host_location` | `Seattle, Washington, United States` | 0.21 | `host_location : STRING`, `host_is_local : BOOLEAN` | Local when it contains "Seattle" (530 are not) | DH |
| `host_about` | free text | 22.50 | `host_about : STRING` | Normalize `\r\n` → `\n` | — |
| `host_response_time` | `within an hour` | 0.05 (`N/A` ×521) | `host_response_time : STRING`, `host_response_time_rank : TINYINT` | 1 = within an hour, 2 = within a few hours, 3 = within a day, 4 = a few days or more; `N/A` → null | DH |
| `host_response_rate` | `96%` | 0.05 (`N/A` ×521) | `host_response_rate_pct : DECIMAL(5,2)` | Strip `%`; `N/A` → null; range 17–100 | DH (+ band) |
| `host_acceptance_rate` | `100%` | 0.05 (`N/A` ×771) | `host_acceptance_rate_pct : DECIMAL(5,2)` | Only `100%`, `0%` and `N/A` occur | DH (do not use in KPIs) |
| `host_is_superhost` | `t` | 0.05 | `host_is_superhost : BOOLEAN` | `t/f` → boolean | DH |
| `host_thumbnail_url`, `host_picture_url` | URL | 0.05 | same : STRING | — | ✗ |
| `host_neighbourhood` | `Queen Anne` | 7.86 | `host_neighbourhood : STRING` | — | — |
| `host_listings_count` | `3` | 0.05 | `host_listings_count_global : INT` | Count across all of Airbnb (max 502) | DH |
| `host_total_listings_count` | `3` | 0.05 | — | Identical to `host_listings_count` in 100% of rows | ✗ |
| `host_verifications` | `['email', 'phone', 'reviews']` | 0 (`None` ×2, `[]` ×1) | `host_verifications : ARRAY<STRING>`, `host_verification_count : INT` | Parse the Python-list literal; `None`/`[]` → empty array. 14 tokens | DH (count + flags) |
| `host_has_profile_pic` | `t` | 0.05 | `host_has_profile_pic : BOOLEAN` | — | DH |
| `host_identity_verified` | `t` | 0.05 | `host_identity_verified : BOOLEAN` | — | DH |
| `calculated_host_listings_count` | `2` | 0 | `host_listings_count_local : INT` | Count within this scrape (max 37) | DH, FS |

### 2.4 Location

| Source column | Null % | Silver column : type | Rule | Gold |
|---|---:|---|---|---|
| `street` | 0 | `street : STRING` | Generalized (not an exact address) | — |
| `neighbourhood` | 10.90 | `neighbourhood_host_entered : STRING` | Disagrees with the cleansed value in 1,185 rows | — |
| `neighbourhood_cleansed` | 0 | `neighbourhood : STRING` | 87 values; business key of `DN` | DN |
| `neighbourhood_group_cleansed` | 0 | `neighbourhood_group : STRING` | 17 values; "Other neighborhoods" is a catch-all (794) | DN |
| `city` | 0 | `city : STRING`, `city_raw : STRING` | 7 variants → `Seattle` (trim, case-fold, `西雅图`, district prefixes) | — |
| `state` | 0 | `state : STRING` | Upper-case (`wa` ×1) | — |
| `zipcode` | 0.18 | `zipcode : STRING(5)`, `zipcode_imputed : BOOLEAN` | Extract the last `\d{5}` (`99\n98122` → `98122`); impute 7 blanks from the nearest listing | DL |
| `market`, `smart_location`, `country_code`, `country`, `jurisdiction_names` | 0 | — | Constants (smart_location just repeats city/state) | ✗ |
| `latitude` | 0 | `latitude : DOUBLE` | Range 47.505–47.733; validate the bounding box | DL (Latitude), DN centroid |
| `longitude` | 0 | `longitude : DOUBLE` | Range −122.417 to −122.241 | DL (Longitude), DN centroid |
| `is_location_exact` | 0 | `is_location_exact : BOOLEAN` | 406 `f` (Airbnb fuzzes up to about 150 m) | DL |

### 2.5 Property

| Source column | Null % | Silver column : type | Rule | Gold |
|---|---:|---|---|---|
| `property_type` | 0.03 | `property_type : STRING`, `property_type_group : STRING` | Blank → `Unknown`; group via `ref_property_type_group` (16 types → 5 groups) | DL |
| `room_type` | 0 | `room_type : STRING` | Enum: Entire home/apt 2,541 · Private room 1,160 · Shared room 117 | DL |
| `accommodates` | 0 | `accommodates : INT` | 1–16 | DL, FS |
| `bathrooms` | 0.42 | `bathrooms : DECIMAL(3,1)` | Null kept (16); 0 kept (8) | DL |
| `bedrooms` | 0.16 | `bedrooms : INT`, `is_studio : BOOLEAN` | 0 = studio (372), null kept (6) | DL |
| `beds` | 0.03 | `beds : INT` | Null kept (1) | DL |
| `bed_type` | 0 | `bed_type : STRING` | 5 values | DL |
| `amenities` | 0 (`{}` ×45) | `amenities : ARRAY<STRING>`, `amenity_count : INT` → `silver.listing_amenity(listing_id, amenity)` | Parse the Postgres array literal; `Washer / Dryer` → `Washer` + `Dryer`; deduplicate → 40 amenities, 54,820 bridge rows | DA, BLA, DL (`amenity_count`, key flags) |
| `square_feet` | 97.46 | `square_feet : INT` | 0 → null | ✗ (unusable) |

### 2.6 Pricing and stay rules (money strings → `DECIMAL(10,2)`, strip `$` and `,`)

| Source column | Null % | Silver column : type | Rule | Gold |
|---|---:|---|---|---|
| `price` | 0 | `base_price_usd : DECIMAL(10,2)` | NOT NULL; $20–$1,000; `$1,000.00` contains a comma | FS, DL (price band) |
| `weekly_price` | 47.38 | `weekly_price_usd : DECIMAL(10,2)`, `weekly_no_discount : BOOLEAN` | Flag `weekly > 7 × base` (460) | FS |
| `monthly_price` | 60.27 | `monthly_price_usd : DECIMAL(10,2)`, `monthly_no_discount : BOOLEAN` | Flag `monthly > 30 × base` (115) | FS |
| `security_deposit` | 51.13 | `security_deposit_usd : DECIMAL(10,2)` | Null = not specified | FS |
| `cleaning_fee` | 26.98 | `cleaning_fee_usd : DECIMAL(10,2)` | Null = not specified | FS |
| `guests_included` | 0 | `guests_included : INT`, `guests_included_adjusted : BOOLEAN` | 0 → 1 (92); cap at `accommodates` (22) | FS |
| `extra_people` | 0 | `extra_person_fee_usd : DECIMAL(10,2)` | 0 in 2,048 rows | FS |
| `minimum_nights` | 0 | `minimum_nights : INT`, `minimum_nights_outlier : BOOLEAN`, `minimum_nights_model : INT` | Flag > 365 (listing 3594885 = 1000); `minimum_nights_model` = 3 (avg stay) for outliers, otherwise the raw value | FS |
| `maximum_nights` | 0 | `maximum_nights : INT`, `maximum_nights_capped : BOOLEAN` | Cap at 1,125 (1825, 100000) | FS |

### 2.7 Availability, reviews summary and booking policy

| Source column | Null % | Silver column : type | Rule | Gold |
|---|---:|---|---|---|
| `calendar_updated` | 0 | `calendar_updated_text : STRING`, `calendar_updated_days_ago : INT`, `calendar_updated_approx_date : DATE` | `today`→0, `yesterday`→1, `N days ago`→N, `a week ago`/`1 week ago`→7, `N weeks ago`→7N, `N months ago`→30N, `never`→null | FS |
| `has_availability` | 0 | — | Constant `t` | ✗ |
| `availability_30/60/90/365` | 0 | same : INT | **Asserted equal** to calendar-derived counts (100%) | FS |
| `number_of_reviews` | 0 | `number_of_reviews : INT` | **Asserted equal** to the count of `reviews` rows (100%) | FS |
| `first_review`, `last_review` | 16.42 | same : DATE | Asserted equal to min/max review date | FS |
| `review_scores_rating` | 16.95 | `review_scores_rating : INT` | 20–100; null when no reviews (627) or not rated (20) | FS |
| `review_scores_accuracy/cleanliness/checkin/communication/location/value` | ≈17.1–17.2 | same : INT | 2–10 | FS |
| `reviews_per_month` | 16.42 | `reviews_per_month : DECIMAL(5,2)` | 0.02–12.15; null when no reviews | FS |
| `requires_license` | 0 | — | Constant `f` | ✗ |
| `license` | **100** | — | Never populated | ✗ |
| `instant_bookable` | 0 | `instant_bookable : BOOLEAN` | 591 `t` | DL |
| `cancellation_policy` | 0 | `cancellation_policy : STRING`, `cancellation_policy_rank : TINYINT` | flexible 1, moderate 2, strict 3 | DL |
| `require_guest_profile_picture` | 0 | `require_guest_profile_picture : BOOLEAN` | — | DL |
| `require_guest_phone_verification` | 0 | `require_guest_phone_verification : BOOLEAN` | — | DL |

### 2.8 Derived Silver and Gold columns for listings

`snapshot_date`, `price_band` (≤$75, $76–125, $126–200, $201–350, >$350), `price_per_guest_usd`,
`cleaning_fee_ratio`, `amenity_count`, `has_wifi`, `has_free_parking`, `has_kitchen`, `pets_allowed`,
`description_is_truncated`, `est_reviews_ltm`, `est_nights_booked`, `est_occupancy_rate`,
`est_annual_revenue_usd` (occupancy model: see [`04_kpi_catalog.md`](04_kpi_catalog.md)), `dq_flags ARRAY<STRING>`.

---

## 3. `calendar.csv` (1,393,570 rows × 4) → `silver.listing_calendar`

| Source column | Raw example | Null % | Silver column : type | Rule | Gold |
|---|---|---:|---|---|---|
| `listing_id` | `241032` | 0 | `listing_id : BIGINT` | FK to `silver.listing` (0 orphans) | FC |
| `date` | `2016-01-04` | 0 | `calendar_date : DATE` | 2016-01-04 … 2017-01-02; 365 per listing | FC (`date_key`) |
| `available` | `t` | 0 | `is_available : BOOLEAN` | 934,542 t / 459,028 f | FC |
| `price` | `$85.00` | 32.94 | `nightly_price_usd : DECIMAL(10,2)` | Null **iff** unavailable (by design, not missing); 697 values ≥ $1,000 contain a comma; $10–$1,650 | FC |
| — | | | `snapshot_date : DATE` | From the listing snapshot (grain = snapshot × listing × date) | FC |
| — | | | `is_weekend : BOOLEAN`, `day_of_week : TINYINT` | Friday and Saturday nights = weekend | via dim_date |
| — | | | `price_vs_base_ratio : DECIMAL(9,4)`, `price_anomaly : BOOLEAN` | Ratio to `base_price_usd`; anomaly when < 0.2 or > 5 | FC |

Primary key: `(snapshot_date, listing_id, calendar_date)`. Partition by `calendar_month`, or not at
all. At about 1.4 M rows, use V-Order with optimized writes instead of fine partitioning.

---

## 4. `reviews.csv` (84,849 rows × 6) → `silver.review`, `silver.review_enrichment`

| Source column | Raw example | Null % | Silver column : type | Rule | Gold |
|---|---|---:|---|---|---|
| `listing_id` | `7202016` | 0 | `listing_id : BIGINT` | FK (0 orphans); 3,191 listings have reviews | FR |
| `id` | `38917982` | 0 | `review_id : BIGINT` | PK (unique) | FR |
| `date` | `2015-07-19` | 0 | `review_date : DATE` | 2009-06-07 … 2016-01-03 | FR (`review_date_key`) |
| `reviewer_id` | `28943674` | 0 | `reviewer_id : BIGINT` | 75,730 reviewers; 6,349 reviewed more than once | FR (degenerate) |
| `reviewer_name` | `Bianca` | 0 | `reviewer_name : STRING` | **Personal data. Silver only, under OneLake security.** Never null-ify `Nan`/`Na` | ✗ (privacy by design) |
| `comments` | free text | 0.02 | `comments : STRING` | Normalize CRLF; keep raw; 17 blank | — (text stays in Silver) |
| — | | | `is_automated_cancellation : BOOLEAN` | Regex `(?i)this is an automated posting` (796) | FR |
| — | | | `cancellation_days_before_arrival : INT` | Parse `(\d+) days before arrival`; `the day before arrival` → 1; others → null | FR |
| — | | | `comment_length : INT`, `is_blank_comment : BOOLEAN` | — | FR |
| — | | | `is_probable_duplicate : BOOLEAN`, `is_same_day_repeat : BOOLEAN` | Among **guest reviews only** (automated postings excluded), with the same `(listing_id, reviewer_id, review_date)`: text similarity ≥ 0.95 → probable duplicate (drop the lower id; 0 today), otherwise same-day repeat (1 pair: 55354340/55554854) | FR |
| — | | | `is_before_host_since : BOOLEAN` | 87 rows | FR |
| — | (enrichment) | | `language : STRING`, `comment_en : STRING`, `sentiment_label : STRING`, `sentiment_score : DOUBLE`, `topic : STRING`, `enrichment_method : STRING` | AI Functions (`ai.analyze_sentiment`, `ai.translate`, `ai.classify`) on paid F2+ capacity; VADER and langdetect fallback otherwise. Excludes automated, blank and duplicate rows | FR |

Countable guest reviews = 84,849 − 796 automated postings − 0 probable duplicates = **84,053**.
(The two automated postings on listing 447523 on 2015-07-06 are two separate cancelled reservations, so
both are counted as cancellation events.)

---

## 5. Reference data (curated, loaded by Dataflow Gen2 into `lh_silver.ref`)

| Table | Grain | Columns | Purpose |
|---|---|---|---|
| `ref_property_type_group` | property_type | `property_type, property_type_group, sort_order` | Collapse 16 types into Apartment / House / Condo & Townhouse / Unique stay / Other |
| `ref_amenity_category` | amenity | `amenity, amenity_category, is_key_amenity` | Group 40 amenities (Connectivity, Kitchen & Laundry, Safety, Family & Pets, Accessibility, Comfort, Building, Parking, Policy) |
| `ref_kpi_target` | kpi_id | `kpi_id, kpi_name, unit, direction, target_value, amber_threshold, red_threshold, owner, is_illustrative` | Scorecard targets (explicitly illustrative) |
| `ref_occupancy_model` | parameter | `parameter, value, description` | `review_rate = 0.5`, `avg_stay_nights = 3`, `occupancy_cap = 0.7` |
| `ref_security_user_scope` | user_principal_name × neighbourhood_group | `user_principal_name, neighbourhood_group` | Dynamic RLS mapping |

---

## 6. Gold model summary (expected row counts for the 2016-01-04 snapshot)

| Table | Grain | Key(s) | Expected rows |
|---|---|---|---:|
| `gold.dim_date` | day 2008-01-01 … 2017-12-31 | `date_key INT (yyyymmdd)` | 3,653 |
| `gold.dim_listing` | listing version (SCD2) | `listing_sk BIGINT`, BK `listing_id` | 3,818 current |
| `gold.dim_host` | host version (SCD2) | `host_sk BIGINT`, BK `host_id` | 2,751 + unknown member |
| `gold.dim_neighbourhood` | neighbourhood | `neighbourhood_sk BIGINT` | 87 + unknown member |
| `gold.dim_amenity` | canonical amenity | `amenity_sk BIGINT` | 40 |
| `gold.bridge_listing_amenity` | listing × amenity | (`listing_sk`, `amenity_sk`) | 54,820 |
| `gold.fact_listing_snapshot` | snapshot × listing | (`snapshot_date_key`, `listing_sk`) | 3,818 |
| `gold.fact_listing_calendar_day` | snapshot × listing × date | (`snapshot_date_key`, `listing_sk`, `date_key`) | 1,393,570 |
| `gold.fact_review` | review | `review_id` | 84,849 (flags as above) |
| `gold.kpi_definition` / `gold.kpi_value` | KPI / KPI × period × scope | `kpi_id` / (`kpi_id`, `period_key`, `scope_key`) | 38 / computed |

Surrogate keys are deterministic: `xxhash64(<business key>[, effective_from])`. The unknown member is `-1`.
