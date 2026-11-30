# 05 · Target Architecture, Component Map and Architecture Decision Records

Status: **Approved baseline (CTO)**, 2026-11-30. Platform baseline: Microsoft Fabric with Runtime 2.0
(Spark 4.1, Delta Lake 4.2, Python 3.13, Java 21), schema-enabled lakehouses, Direct Lake on OneLake, PBIR
(the default report format) and TMDL. Any change to this document requires a new ADR (§9).

---

## 1. Goals and constraints

| Goals | Constraints |
|---|---|
| End-to-end medallion on Fabric: land → Bronze → Silver → Gold → semantic model → report, dashboard and scorecard | Raw CSVs are uploaded straight to the Lakehouse (`Files/landing`); no external source system |
| Use as many Fabric capabilities as possible, each with a **legitimate job** (no decorative items) | Must run end-to-end on a **Fabric trial or F2+** capacity; AI items are capability-gated |
| Production practices: idempotency, DQ gates, observability, CI/CD, security, documentation | Single snapshot (2016-01-04), but the design must be **snapshot- and SCD2-ready** |
| Every number reconciles with [`assets/raw_data_profile.json`](assets/raw_data_profile.json) | Dashboards and scorecards are **not** Git-supported, so they get scripted runbooks |

---

## 2. High-level architecture

```mermaid
flowchart LR
  subgraph SRC["Source"]
    CSV[("SeattleAirBnB.zip<br/>listings, calendar, reviews CSV")]
  end

  subgraph WS["Fabric workspace: ws_seattle_airbnb_dev, test, prod"]
    direction LR
    subgraph BR["lh_bronze"]
      LND["Files/landing/seattle_airbnb"]
      ARC["Files/raw/entity/ingest_date=..."]
      BT[("bronze.listings_raw<br/>bronze.calendar_raw<br/>bronze.reviews_raw")]
    end
    subgraph SV["lh_silver"]
      ST[("silver.listing, silver.host<br/>silver.listing_amenity, silver.listing_calendar<br/>silver.review, silver.review_enrichment")]
      RF[("ref.* via Dataflow Gen2")]
      QT[("quarantine.*, ops.dq_result")]
    end
    subgraph GD["lh_gold"]
      DIM[("gold.dim_*, bridge_*")]
      FCT[("gold.fact_*")]
      MLV[("gold.agg_* materialized lake views")]
      KPI[("gold.kpi_definition, gold.kpi_value")]
    end
    WH[("wh_seattle_airbnb<br/>KPI history, serving views")]
    SQLDB[("sqldb_ops<br/>run log, watermarks")]
    SM{{"sm_seattle_airbnb<br/>Direct Lake on OneLake"}}
    RPT["rpt_seattle_airbnb<br/>PBIR report"]
    DASH["dash_seattle_airbnb"]
    SC["sc_seattle_airbnb_kpis<br/>scorecard"]
    PRPT["prpt_listing_fact_sheet<br/>paginated"]
    APP["app_seattle_airbnb<br/>org app"]
    DA["da_seattle_airbnb<br/>data agent (paid)"]
    ML["mlexp / mlm_listing_price"]
    MON[("Workspace monitoring<br/>Eventhouse + RTD")]
    ACT(("Activator"))
    PL["pl_00_master"]
  end

  CSV -->|"manual upload / OneLake file explorer / fab cp"| LND
  LND -->|"OneLake FileCreated event"| ACT -->|run| PL
  PL --> ARC --> BT --> ST --> DIM & FCT --> MLV & KPI
  RF --> ST
  KPI --> WH
  PL -. run log .-> SQLDB
  DIM & FCT & KPI --> SM --> RPT --> DASH
  RPT --> SC
  SM --> PRPT & DA
  RPT & DASH & SC --> APP
  FCT --> ML -->|"batch scores"| FCT
  PL -. telemetry .-> MON
```

The data agent requires a paid F2+ capacity (or P1+) and tenant AI settings.

### 2.1 Environment topology and promotion

```mermaid
flowchart LR
  GH[("GitHub repo<br/>branch main, folder /fabric")] <-->|"Git integration"| DEV["ws_seattle_airbnb_dev"]
  DEV -->|"Deployment pipeline<br/>value set dev to test"| TEST["ws_seattle_airbnb_test"]
  TEST -->|"approval + value set prod"| PROD["ws_seattle_airbnb_prod"]
  CI["GitHub Actions CI<br/>ruff, pytest, item validators"] --> GH
  CD["Optional: fabric-cicd CD<br/>service principal"] -.->|"headless alternative"| TEST & PROD
```

* **Dev** is the only Git-connected workspace. Promotion uses a **Fabric deployment pipeline**, and the
  variable library's active value set changes per stage (`dev`, `test`, `prod`).
* **CI** runs on every PR. **CD with `fabric-cicd`** is provided but disabled by default; it needs a
  service principal and tenant API settings.

---

## 3. Component map (each item has one job)

Tier: **C** = Core (must; works on trial), **E** = Extended (should), **S** = Stretch (could).
Gate: `paid` = paid F2+/P1+ only. Git = supported by Fabric Git integration (Nov 2026).

| # | Item (name) | Fabric component | Job in this solution | Tier | Gate | Git |
|---|---|---|---|:-:|:-:|:-:|
| 1 | `lh_bronze`, `lh_silver`, `lh_gold` | Lakehouse (schemas enabled) | Medallion storage; Files + Delta tables | C | | ✅ |
| 2 | `env_seattle_airbnb` | Environment | Runtime 2.0, Native Execution Engine, pinned libraries (`vaderSentiment`, `langdetect`, project wheel) | C | | ✅ |
| 3 | `vl_seattle_airbnb` | Variable library | All environment-specific settings: value sets `dev`/`test`/`prod` | C | | ✅ |
| 4 | `nb_00_…` to `nb_9x_…` | Notebooks (PySpark, Spark SQL) | Bronze load, Silver cleansing, Gold modelling, KPIs, tests | C | | ✅ |
| 5 | `gold.agg_*` | Materialized lake views | Declarative Gold aggregates with `CONSTRAINT … ON MISMATCH` DQ rules plus the built-in DQ report | C | | (in notebook) |
| 6 | `pl_00_master`, `pl_10…pl_90` | Data pipelines | Orchestration, retries, failure paths, notifications, refresh activities, maintenance | C | | ✅ |
| 7 | `df_reference_data` | Dataflow Gen2 | Curated reference tables (`ref_*`) → `lh_silver.ref` | C | | ✅ |
| 8 | `sm_seattle_airbnb` | Semantic model (Direct Lake on OneLake, TMDL) | Star schema, 38 KPI measures, calculation group, field parameters, RLS/OLS | C | | ✅ |
| 9 | `rpt_seattle_airbnb` | Power BI report (PBIR) | 10 pages: executive → drill-through → DQ | C | | ✅ |
| 10 | `dash_seattle_airbnb` | Power BI dashboard | Pinned KPI tiles, live page, data alerts, mobile layout | C | | ❌ runbook |
| 11 | `sc_seattle_airbnb_kpis`, `sc_platform_health` | Power BI scorecard (Metrics) | Connected metrics, targets, status rules, check-ins | C | | ❌ runbook |
| 12 | Git + deployment pipeline | ALM | Source control, Dev → Test → Prod | C | | — |
| 13 | `wh_seattle_airbnb` | Warehouse | T-SQL serving views for SQL consumers; KPI history via stored procedure; cross-database queries | E | | ✅ |
| 14 | `sqldb_ops` | SQL database | OLTP run log, watermarks, batch control (called from pipelines); auto-mirrored to OneLake | E | | ✅ |
| 15 | `lh_gold.ref` schema shortcut → `lh_silver.ref` | OneLake shortcut | Reuse reference data in Gold and the model without copying | E | | ✅ (metadata) |
| 16 | `act_landing_trigger`, `act_kpi_alerts` | Activator (+ OneLake events / Real-Time hub; creates an Eventstream) | File-arrival trigger for `pl_00_master`; KPI and job-failure alerts | E | | ✅ |
| 17 | Workspace monitoring + `kqs_platform_ops` + `rtd_platform_health` | Eventhouse / KQL queryset / Real-Time Dashboard | Ops telemetry: Spark, pipeline and semantic-model query logs | E | | ✅ |
| 18 | `mlexp_listing_price`, `mlm_listing_price` | ML experiment and model (MLflow) | Price-benchmark regression; batch `PREDICT` into Gold | E | | ✅ (preview) |
| 19 | `prpt_listing_fact_sheet` | Paginated report (RDL) | Printable, parameterized listing and neighbourhood fact sheet | E | | ✅ (preview) |
| 20 | `app_seattle_airbnb` | Org app | Audience-based distribution of report, dashboard and scorecard | E | | ✅ |
| 21 | Fabric AI Functions in `nb_24_…` | AI Functions | Review language, translation, sentiment, topics | E | **paid** (VADER fallback) | (in notebook) |
| 22 | Semantic Link / Semantic Link Labs in `nb_9x_…` | Notebooks + `sempy`, `sempy_labs` | Bind and refresh the model, Best Practice Analyzer, DAX reconciliation tests | E | | (in notebook) |
| 23 | OneLake security, sensitivity labels, endorsement, Purview hub | Governance | Restrict personal-data columns; certify the model; lineage | E | | — |
| 24 | `da_seattle_airbnb` | Data agent | Natural-language Q&A over the model and Gold | S | **paid** | ✅ |
| 25 | Copilot in Power BI | Copilot | Report narratives, DAX authoring assistance | S | **paid** | — |
| 26 | `udf_listing_annotation` | User data functions (+ translytical task flow) | Analyst write-back of listing tags from the report into `sqldb_ops` | S | | ✅ |
| 27 | `gql_seattle_airbnb` | API for GraphQL | Read API over Gold for apps | S | | ✅ |
| 28 | `sjd_dq_profiler` | Spark job definition | Weekly packaged profiling job → `ops.dq_profile` | S | | ✅ |
| 29 | Fabric Maps | Map item (Real-Time Intelligence) | Geospatial listing density layer (preview) | S | | ✅ |

**Deliberately not used** (ADR-012): Mirroring (no source database), Copy job (pipeline Copy is enough
for a file archive), dbt job (would duplicate the Spark Gold logic), Airflow job (orchestration is covered
by pipelines), and synthetic streaming (no real stream; fake data would undermine trust).

---

## 4. OneLake layout

```text
lh_bronze (schemas enabled)
├── Files/landing/seattle_airbnb/                    ← humans drop listings.csv, calendar.csv, reviews.csv (or the .zip)
├── Files/raw/<entity>/ingest_date=YYYY-MM-DD/<batch_id>/<file>.csv   ← immutable archive (pipeline Copy)
├── Files/processed/ and Files/rejected/             ← landing files moved after success / failure
└── Tables/bronze/{listings_raw, calendar_raw, reviews_raw}   ← all STRING + audit cols, partitioned by _ingest_date

lh_silver (schemas enabled)
├── Tables/silver/{listing, host, listing_amenity, listing_calendar, review, review_enrichment}
├── Tables/ref/{ref_property_type_group, ref_amenity_category, ref_kpi_target, ref_occupancy_model, ref_security_user_scope}
├── Tables/quarantine/{listing, calendar, review}    ← hard DQ failures only (+ rule_id, reason, _batch_id)
└── Tables/ops/{dq_result, dq_profile, row_count_reconciliation}

lh_gold (schemas enabled)
├── Tables/gold/{dim_date, dim_listing, dim_host, dim_neighbourhood, dim_amenity, bridge_listing_amenity,
│                fact_listing_snapshot, fact_listing_calendar_day, fact_review, kpi_definition, kpi_value,
│                measure_table}
├── Tables/gold/agg_* (materialized lake views): agg_neighbourhood_snapshot, agg_month_availability_price,
│                agg_host_portfolio, agg_review_month_sentiment
└── Tables/ref → shortcut to lh_silver/Tables/ref
```

---

## 5. Layer contracts

| Layer | Contract | Write mode | Idempotency | Gate to next layer |
|---|---|---|---|---|
| Landing | Exactly the 3 expected file names (or one zip); UTF-8 | Human upload | — | Files present, size > 0 |
| Bronze | Byte-faithful strings + audit columns; verified reader options; `_corrupt_record` = 0 | Append per batch; `replaceWhere _batch_id` on re-run | Same batch id gives the same rows | Logical row counts = golden counts (3,818 / 1,393,570 / 84,849) and SHA-256 match, otherwise **Fail** |
| Silver | Typed, cleansed, conformed; flags rather than deletes; PII isolated | `MERGE` on business keys with `_record_hash` change detection | Re-run gives no changes | All *critical* DQ rules pass (`ops.dq_result`); warnings logged |
| Gold | Star schema; deterministic surrogate keys; SCD2 dims; snapshot facts; KPI tables | Dims `MERGE` (SCD2); facts overwrite by `snapshot_date` partition (`replaceWhere`) | Same snapshot gives identical tables | Row counts = [`03_data_dictionary.md` §6](03_data_dictionary.md); `kpi_value` = baselines ±0.01% |
| Semantic | Direct Lake framing on the latest Gold version | Pipeline refresh activity / `sempy` | — | BPA: no errors; DAX = `kpi_value` ±0.01% |

---

## 6. Orchestration (pipeline DAG)

```text
pl_00_master (params: p_batch_id, p_snapshot_date, p_run_mode = full|incremental, p_ai_enrichment = auto)
├─ SP: sqldb_ops.ops.usp_start_run
├─ Invoke pl_10_ingest_bronze  ── GetMetadata(landing) → If(3 files) → ForEach(file): Copy landing→raw archive
│                                → Notebook nb_10_bronze_ingest → Notebook nb_11_bronze_reconcile → move landing→processed
├─ Invoke pl_20_build_silver   ── Dataflow df_reference_data → nb_20_silver_listing_host → nb_21_silver_calendar
│                                → nb_22_silver_review → nb_23_silver_dq_gate → nb_24_silver_review_enrichment (gated)
├─ Invoke pl_30_build_gold     ── nb_30_gold_dimensions → nb_31_gold_facts → Refresh MLV activity (gold.agg_*)
│                                → nb_33_gold_kpi_values → SP wh: kpi.usp_snapshot_kpi_values → [nb_41_ml_score (E)]
├─ Invoke pl_40_publish        ── Refresh SQL analytics endpoint (lh_gold) → Semantic model refresh (framing)
│                                → nb_91_semantic_model_tests (DAX vs kpi_value, BPA)
├─ SP: ops.usp_end_run (Succeeded)
└─ On failure (any) → SP ops.usp_end_run (Failed) → Teams + Outlook activity → Fail activity (error code)
pl_90_maintenance (weekly) ── Lakehouse maintenance activity (OPTIMIZE + V-Order, VACUUM 7d) on all 3 lakehouses
```

Triggers: Activator on OneLake `FileCreated` under `Files/landing/seattle_airbnb/` (primary) and a daily
schedule (fallback, stored in `.schedules`). Every activity has a timeout and a retry policy (2 retries,
60 s); notebooks are idempotent so retries are safe.

---

## 7. Semantic model (star schema)

```mermaid
erDiagram
  DATE ||--o{ LISTING_CALENDAR : "date_key"
  DATE ||--o{ REVIEW : "review_date_key"
  DATE ||--o{ LISTING_SNAPSHOT : "snapshot_date_key"
  LISTING ||--o{ LISTING_SNAPSHOT : "listing_sk"
  LISTING ||--o{ LISTING_CALENDAR : "listing_sk"
  LISTING ||--o{ REVIEW : "listing_sk"
  LISTING ||--o{ LISTING_AMENITY : "listing_sk (bi-di)"
  AMENITY ||--o{ LISTING_AMENITY : "amenity_sk"
  HOST ||--o{ LISTING_SNAPSHOT : "host_sk"
  HOST ||--o{ LISTING_CALENDAR : "host_sk"
  HOST ||--o{ REVIEW : "host_sk"
  NEIGHBOURHOOD ||--o{ LISTING_SNAPSHOT : "neighbourhood_sk"
  NEIGHBOURHOOD ||--o{ LISTING_CALENDAR : "neighbourhood_sk"
  NEIGHBOURHOOD ||--o{ REVIEW : "neighbourhood_sk"
  KPI_DEFINITION ||--o{ KPI_VALUE : "kpi_id"
```

* **Direct Lake on OneLake** (no DirectQuery fallback). The source expression uses text M parameters
  `WorkspaceId` and `LakehouseId` so the model can be rebound per stage. `'Listing Calendar'[snapshot_date_key]`
  → `'Date'` is an **inactive** relationship (`USERELATIONSHIP` when needed).
* Dimensions are denormalized (no snowflake). Facts carry `host_sk` and `neighbourhood_sk` directly.
  The only bi-directional relationship is bridge → Listing.
* Model objects: a `Time Intelligence` calculation group (Current, PY, YoY, YoY %, YTD, Rolling 3M);
  field parameters (Metric selector, Breakdown selector); what-if parameters for the occupancy model;
  hierarchies (Year › Quarter › Month › Date; Neighbourhood group › Neighbourhood › Listing;
  Property group › Property type › Room type); data categories (Latitude, Longitude, Web URL, Image URL);
  sort-by columns; descriptions on **every** table, column and measure.
* Security: dynamic RLS role `Neighbourhood Scope` (`ref_security_user_scope` + `USERPRINCIPALNAME()`); OLS
  role `Restricted Analyst` hides `'Host'[host_name]` and `host_url`; a fixed-identity cloud connection
  for Direct Lake.

---

## 8. Security and governance

| Concern | Control |
|---|---|
| Workspace access | Entra groups: `sg-airbnb-admins` (Admin), `sg-airbnb-engineers` (Member/Contributor), `sg-airbnb-viewers` (Viewer, via org app only) |
| Personal data (reviewer names, host names, free text) | `reviewer_name` and `comments` stay in `lh_silver` under a OneLake security role granted to engineers only; Gold has no reviewer names; model OLS hides host identity columns |
| Row-level scoping | Semantic model dynamic RLS by neighbourhood group |
| Secrets | None in the repo. Pipelines use Fabric connections, CI/CD uses GitHub environment secrets, notebooks use workspace identity / `notebookutils.credentials` |
| Classification | Sensitivity label *Confidential* on Silver; *General* on Gold, the model and the report |
| Trust | Endorse `sm_seattle_airbnb` as **Certified** (or Promoted); lineage view reviewed; Purview hub |
| Licensing and attribution | Inside Airbnb data is CC BY 4.0: attribution on the report's "About the data" page |

---

## 9. Architecture Decision Records

| ADR | Decision | Rationale | Consequences |
|---|---|---|---|
| ADR-001 | **One lakehouse per layer** (`lh_bronze`, `lh_silver`, `lh_gold`), schemas enabled | Layer-level security and lifecycle isolation; materialized lake views need schema-enabled lakehouses | Cross-lakehouse reads use 3-part names (`lh_silver.silver.listing`) |
| ADR-002 | **PySpark notebooks** for Bronze → Silver → Gold; **materialized lake views** for Gold aggregates only | Complex parsing (arrays, regex, SCD2) belongs in tested Python; aggregates benefit from declarative DQ constraints and lineage | Two authoring styles, each in its sweet spot |
| ADR-003 | **Direct Lake on OneLake** semantic model | Recommended for new models; no DirectQuery fallback; supports multi-source and OneLake security | Tables must stay within guardrails; framing after each Gold load |
| ADR-004 | **No hard-coded workspace or item IDs.** Notebooks have no default lakehouse and resolve items by name (3-part names, `notebookutils.lakehouse.getWithProperties`) plus the **variable library** | Identical item names across Dev, Test and Prod make code portable; IDs differ per workspace | Variable-library utilities are unavailable to service-principal runs, so the notebooks carry name defaults |
| ADR-005 | **Occupancy and revenue = Inside Airbnb "San Francisco model"** with parameters in `ref_occupancy_model` and a what-if in the model | There are no bookings in the dataset | All C-KPIs are labelled *estimated* |
| ADR-006 | **Snapshot-grained facts + SCD2 dimensions** with deterministic `xxhash64` keys | Ready for more Inside Airbnb scrapes; idempotent reloads | One snapshot today; SCD2 is tested with a clearly-labelled synthetic second snapshot |
| ADR-007 | **AI Functions behind a capability flag** (`vl.ai_enrichment_mode = fabric_ai | oss | off`), with VADER and langdetect as the open-source fallback | AI Functions need a paid capacity; the project must run on trial | Enrichment results are cached in `silver.review_enrichment`; only new reviews are processed |
| ADR-008 | **Flag, don't delete** defects in Silver; quarantine only rows that break contracts (unparseable keys or types) | Keeps reconciliation exact and analysis transparent | Gold measures filter on flags |
| ADR-009 | **Fabric deployment pipeline** is the primary promotion path; `fabric-cicd` + GitHub Actions is the optional headless path; CI always runs | Simplest reliable path for a single team; deployment pipelines activate variable-library value sets and support dashboards (preview) | Teams and Outlook pipeline activities need a manual re-sign-in after each deployment (known limitation) |
| ADR-010 | **Warehouse = serving and KPI-history layer**, not a second Gold | Avoid duplicated transformation logic; T-SQL consumers get views, DDM and CLS | Cross-database queries read `lh_gold` through its SQL analytics endpoint |
| ADR-011 | **SQL database for ops control** (run log, watermarks) and **Delta for DQ results** | OLTP-friendly small writes from pipeline stored-procedure activities; analytic DQ data stays in Delta | Ops KPIs read the mirrored SQL database tables and Delta |
| ADR-012 | **Do not use** Mirroring, Copy job, dbt job, Airflow job or synthetic streaming | Each would duplicate an existing job or require fake data | Documented to show intent, not omission |

---

## 10. Naming conventions

| Object | Convention | Example |
|---|---|---|
| Workspace | `ws_<project>_<stage>` (no spaces: the MLV DQ report fails on spaces) | `ws_seattle_airbnb_dev` |
| Items | type prefix + snake_case: `lh_ wh_ sqldb_ nb_ pl_ df_ env_ vl_ sjd_ sm_ rpt_ prpt_ dash_ sc_ act_ kqs_ rtd_ mlexp_ mlm_ da_ udf_ gql_ app_` | `nb_22_silver_review` |
| Notebook numbering | `00` utilities, `1x` Bronze, `2x` Silver, `3x` Gold, `4x` ML, `8x` DQ/ops, `9x` publish, tests and maintenance | `nb_91_semantic_model_tests` |
| Tables | snake_case; `dim_`, `fact_`, `bridge_`, `agg_`, `kpi_`, `ref_` | `fact_listing_calendar_day` |
| Columns | snake_case; units as suffixes (`_usd`, `_pct`, `_days`); booleans `is_`/`has_`; keys `_sk` (surrogate), `_id` (business), `_key` (date int) | `nightly_price_usd` |
| Audit columns | leading underscore | `_batch_id`, `_load_ts` |
| Model objects | Friendly Title Case tables and measures; measures in display folders by KPI category | `'Listing Calendar'`, `[Avg Asking Price]` |
