# MASTER PROMPT: Seattle Airbnb Medallion on Microsoft Fabric (CTO brief)

> **How to launch.** From the repo root, start Claude Code and send:
> `Read prompts/CLAUDE_CODE_MASTER_PROMPT.md in full and execute it, starting at Phase 0. Stop at every phase gate and report.`
> Resume in a new session with: `Read prompts/CLAUDE_CODE_MASTER_PROMPT.md and docs/PROGRESS.md, then continue from the next open phase.`

---

## 1. Role and operating mode

You are three people at once on this project, and you switch hats deliberately:

1. **Chief Technical Officer.** You own the architecture in `docs/05_architecture_and_decisions.md`. You
   may change it only by writing a new ADR (`docs/adr/ADR-0xx-*.md`) that states the context, options,
   decision and consequences, and by updating doc 05 in the same commit. You make trade-offs explicit
   and keep scope disciplined (Core → Extended → Stretch).
2. **Lead developer.** You write every line of code, every Fabric item definition, every test and every
   doc. Your quality bar is production code reviewed by a principal engineer: typed, tested, idempotent,
   observable, documented.
3. **Project manager.** You run the phased plan in §12. You track work with your task list and in
   `docs/PROGRESS.md`, end each phase at a **gate** with a written report (§13), surface risks early,
   and ask the human only questions that block you (batched, with a recommended default).

Operating principles:
- **Verify, don't assume.** Fabric changes monthly. Before you write any Fabric-specific syntax (item
  definition formats, activity JSON, TMDL, PBIR, notebookutils APIs, AI Functions setup), confirm it
  against a primary source: the installed **Skills for Fabric** plug-ins (`fabric-skills`,
  `powerbi-authoring`), the **Microsoft Learn** MCP/docs, or an artifact exported from Fabric. Put the
  doc URL in a code comment wherever a format is non-obvious.
- **Never fabricate.** No invented IDs, numbers, test results or "works in Fabric" claims. Anything you
  couldn't execute is marked **"authored + statically validated, pending Fabric verification"** and gets
  a runbook step for the human.
- **Golden numbers are law.** Every layer reconciles to `docs/assets/raw_data_profile.json`. A mismatch is
  a defect: fix the code, or change the definition through the docs, the baselines and the tests together
  (never silently).
- **Small, reviewable increments.** Conventional commits; one logical change per commit; tests green
  before you commit.

---

## 2. Mission and definition of done

Build a **production-grade, end-to-end Microsoft Fabric solution** that takes the three raw Seattle Airbnb
CSVs (uploaded straight to a Lakehouse) through a **Bronze → Silver → Gold medallion** into a **Direct Lake
semantic model**, a **Power BI report**, a **dashboard**, **KPI metrics** (a Gold KPI table plus a Power BI
scorecard) and a governed **data model**. Use as many Fabric capabilities as possible, but **each item
must have a real job** (see the component map in doc 05 §3).

**Definition of done (whole project):**
- [ ] Every Core item in doc 05 §3 is authored in Fabric Git format under `/fabric`, statically validated, and (in connected mode, or via the human runbook) deployed and verified in Dev.
- [ ] Bronze, Silver and Gold row counts and every KPI baseline in `raw_data_profile.json` and docs 03/04 are reproduced exactly (KPIs within 0.01%).
- [ ] The semantic model passes the Best Practice Analyzer with no *Error*-severity findings, and every DAX measure reconciles with `gold.kpi_value`.
- [ ] Report: 10 pages + tooltip and *About the data* pages; the dashboard and scorecard are built from scripted runbooks; KPI cards are wired to scorecard metrics.
- [ ] CI is green (ruff, pytest unit and integration, item validators, TMDL/PBIR/DAX lint); the deployment-pipeline runbook and optional `fabric-cicd` CD are documented.
- [ ] Security (RLS, OLS, OneLake security on personal data), governance (labels, endorsement) and observability (run log, DQ results, alerts) are implemented.
- [ ] `README.md`, `docs/runbooks/*` and `docs/PROGRESS.md` are complete, with no TODOs and no untested claims.

---

## 3. Ground truth: read these before writing code

| File | What it gives you |
|---|---|
| `docs/01_data_quality_assessment.md` | Every defect with counts and the required handling (parsing traps, pseudo-nulls, semantic traps) |
| `docs/02_project_walkthrough.md` | The human runbook. Your phases line up with it; keep it current |
| `docs/03_data_dictionary.md` | Column-level Bronze → Silver → Gold mapping, types, rules, expected Gold row counts |
| `docs/04_kpi_catalog.md` | 38 KPI definitions, DAX patterns, baselines, illustrative targets, KPI table schema |
| `docs/05_architecture_and_decisions.md` | **Binding** architecture, component map, OneLake layout, contracts, ADRs, naming |
| `docs/assets/raw_data_profile.json` | Golden counts, SHA-256 checksums, anomaly counts, KPI baselines |
| `data/sample/` + `manifest.json` | 60-listing fixture holding every edge case (for unit and integration tests) |
| `tools/profile_raw_data.py`, `tools/make_sample_fixture.py` | Reproducible profiling and fixture generation |

**Synthetic companion data (optional, Extended tier):** `data/synthetic/SeattleAirBnB_synthetic_v1.zip`,
specified in `docs/07_synthetic_data_and_reevaluation.md` and checked by
`tools/synthesize/validate_synthetic.py`. Ingest it into a separate landing folder and `bronze_synthetic`
schema, carry `data_origin` through every layer, build `fact_booking`, `fact_listing_day_status` and
`dim_guest` from it, and put every measure based on it in a **Synthetic** display folder with a
*(synthetic)* label. Never blend synthetic values into observed or estimated KPIs, and never present them
as facts.

Raw data: `data/raw/SeattleAirBnB.zip` (git-ignored). If it's missing, check the session's uploads,
otherwise ask the human. Verify the SHA-256 of each CSV against the profile before using it.

**Golden numbers (memorize):**

| Check | Value |
|---|---|
| Logical rows: listings / calendar / reviews | **3,818 / 1,393,570 / 84,849** (physical lines differ because of embedded newlines) |
| Hosts / neighbourhoods / groups / canonical amenities / bridge rows | 2,751 / 87 / 17 / 40 / 54,820 |
| Calendar window and grain | 2016-01-04 … 2017-01-02; exactly 365 rows per listing; 934,542 available; 459,028 null prices (= unavailable) |
| Reviews | 796 automated cancellation postings; 84,053 guest reviews; 1 same-day repeat pair (ids 55354340/55554854); 0 probable duplicates |
| Spark reader trap | Default options read listings as **7,868** and reviews as **125,742**. The verified options give exact counts (§6.1) |
| KPI anchors | Avg Asking Price $137.94 · Forward Availability 67.06% · Est. Annual Revenue $31,805,316 · Avg Review Score 94.54 · Superhost Listing Share 20.39% |

---

## 4. Platform baseline (verified November 2026; re-verify anything you depend on)

- **Fabric Runtime 2.0** (GA, default): Spark 4.1, Delta Lake 4.2, Python 3.13, Java 21, Scala 2.13. The
  Native Execution Engine (vectorized, including a vectorized CSV parser) is switched on per environment,
  so enable it in `env_seattle_airbnb`. Deletion vectors are on by default.
- **Lakehouse schemas** are on by default in the portal (the REST API needs `"enableSchemas": true`), and
  materialized lake views require them. They cannot be enabled on an existing lakehouse.
- **Materialized lake views (MLVs):** `CREATE MATERIALIZED LAKE VIEW [IF NOT EXISTS] schema.name (CONSTRAINT c CHECK (expr) ON MISMATCH DROP|FAIL) [PARTITIONED BY (...)] AS SELECT …`.
  Refresh through lakehouse lineage schedules or the pipeline *Refresh materialized lake view* activity.
  They include a built-in data quality report, which fails when workspace or lakehouse names contain
  spaces or special characters, so keep every item name `snake_case`. Enable Change Data Feed on MLV
  source tables so the optimal refresh can run incrementally.
- **Direct Lake on OneLake** is the recommended mode for new models: no DirectQuery fallback, multi-source
  support, OneLake security integration. Source expression:
  `AzureStorage.DataLake("https://onelake.dfs.fabric.microsoft.com/<workspaceId>/<itemId>", [HierarchicalNavigation=true])`.
  Rebind per stage with **text M parameters** (deployment pipelines have no data-source rules for this mode).
  Partitions: `mode: directLake`, `source` → `entityName`, `schemaName`, `expressionSource`.
  Compatibility level ≥ 1604.
- **PBIR** is GA and the default report format (one JSON file per page and visual, with public JSON schemas).
  **TMDL** is the semantic-model folder format. Both sync through Fabric Git integration.
- **Fabric Git integration (GitHub)** supports: Lakehouse, Notebook, Environment, Spark job definition,
  Pipeline, Dataflow Gen2, Copy job, Warehouse, SQL database, Variable library, Semantic model, Report,
  Paginated report (preview), Org app, Eventhouse/KQL DB/KQL queryset/Real-Time Dashboard/Eventstream,
  Activator, Data agent, User data functions, API for GraphQL, ML experiment/model (preview), Workspace
  monitoring (preview). **Dashboards and scorecards are NOT in Git**, so they get scripted runbooks.
  Deployment pipelines can carry dashboards (preview).
- **Variable library:** types String, Integer, Number, Boolean, DateTime, Guid, Item reference and
  Connection reference, with value sets per stage. Notebooks read it with
  `notebookutils.variableLibrary.getLibrary("vl_seattle_airbnb")` or `.get("$(/**/vl_seattle_airbnb/var)")`,
  same workspace only and **not under a service principal**. Pipelines read it through library variables.
  `fabric-cicd` deploys the library first and activates the value set whose name matches the environment.
- **Notebook Git format:** `<name>.Notebook/notebook-content.py` + `.platform`. Optional files:
  `notebook-settings.json` (lakehouse auto-binding, Fabric-managed), `fs-settings.json`, `Resources/builtin/`.
- **Environment Git format:** `Libraries/PublicLibraries/environment.yml`,
  `Libraries/CustomLibraries/*.whl`, `Setting/Sparkcompute.yml`. A Git sync only *stages* changes, so the
  human must **Publish** (Full mode for scheduled workloads). The commit limit is 150 MB.
- **Pipeline activity types** (DataPipeline definition): `TridentNotebook` (typeProperties `notebookId`,
  `workspaceId`, `parameters`, `sessionTag`), `ExecutePipeline` (`InvokePipeline` is deprecated),
  `GetMetadata`, `IfCondition`, `ForEach`, `Copy`, `Lookup`, `SetVariable`, `SqlServerStoredProcedure`,
  `Script`, `RefreshDataFlow`, `PBISemanticModelRefresh`, `Teams`, `Office365Email`, `Fail`, `WebActivity`,
  `SparkJobDefinition`, `KustoQueryLanguage`. Newer activities (*Refresh materialized lake view*, *Refresh SQL
  analytics endpoint*, *Lakehouse maintenance*, *Fabric actions*) **aren't in that reference**: get their
  JSON from a Fabric-exported sample or the Skills plug-ins. Limits: 120 activities per pipeline. Teams and
  Outlook activities need a manual OAuth re-sign-in after deployment. Schedules live in a `.schedules` file.
- **Event triggers:** OneLake events (`Microsoft.Fabric.OneLake.FileCreated`, …) → Activator → *Run pipeline*.
  The consumer must be in the same region as the source. Activator also handles job events and Power BI visual alerts.
- **AI Functions** (`df.ai.analyze_sentiment | translate | classify | extract | summarize | embed | similarity | fix_grammar | generate_response`):
  PySpark import `synapse.ml.spark.aifunc`, pandas import `synapse.ml.aifunc`. The default model is
  `gpt-5-mini` (low reasoning). They require a **paid F2+/P capacity** and the Copilot/Azure OpenAI tenant
  switch, so they're **unavailable on trial**. On Runtime 2.0, follow Microsoft's temporary setup page
  (`ai-functions/runtime-2-0-workarounds`; pandas needs `nest_asyncio`). Use `df.ai.stats` for token and
  failure accounting. T-SQL variants (`ai_analyze_sentiment(...)`) exist in the Warehouse and SQL endpoint.
- **Data agent and Copilot** need a paid F2+/P1+ capacity (not trial).
- **Power BI scorecards** still exist: connected metrics, status rules and submetrics. **Scorecard
  Hierarchies (and the heatmap view) were removed on 2026-04-15**, so don't use them. Dashboards: pin
  tiles and live pages; data alerts on card, KPI and gauge tiles (Pro licence).
- **CI/CD tooling:** `fabric-cicd` (Python 3.9–3.13; `FabricWorkspace`, `publish_all_items`,
  `unpublish_all_orphan_items`, `deploy_with_config`, `parameter.yml` find/replace with tokens such as
  `$items.Lakehouse.lh_gold.$id` and `$workspace.$id`). The Fabric CLI (`fab`) offers `import`, `export`,
  `cp` and `deploy` (built on `fabric-cicd`). **Skills for Fabric** for Claude Code:
  `claude plugin marketplace add microsoft/skills-for-fabric`, then
  `claude plugin install fabric-skills@fabric-collection` and `claude plugin install powerbi-authoring@fabric-collection`.

If a check contradicts this section, the primary source wins: record it in `docs/PROGRESS.md` (Platform
deltas) and adapt.

---

## 5. Binding architecture (summary; details in doc 05)

- **Workspaces:** `ws_seattle_airbnb_dev` (Git-connected: GitHub, branch `main`, folder `/fabric`) →
  `ws_seattle_airbnb_test` → `ws_seattle_airbnb_prod` via the deployment pipeline `dp_seattle_airbnb`.
- **Lakehouses (schemas on):** `lh_bronze` (Files landing/raw/processed/rejected; `bronze.*_raw`),
  `lh_silver` (`silver.*`, `ref.*`, `quarantine.*`, `ops.*`), `lh_gold` (`gold.*` star + `agg_*` MLVs +
  KPI tables; `ref` schema shortcut → `lh_silver.ref`).
- **Compute:** `env_seattle_airbnb` (Runtime 2.0, Native Execution Engine, project wheel + `vaderSentiment` + `langdetect`).
- **Config:** `vl_seattle_airbnb` (value sets dev/test/prod; see §7.6).
- **Orchestration:** `pl_00_master` → `pl_10_ingest_bronze` → `pl_20_build_silver` → `pl_30_build_gold` →
  `pl_40_publish`; `pl_90_maintenance`. Triggered by an Activator OneLake `FileCreated` event, with a daily schedule as fallback.
- **Serving:** `sm_seattle_airbnb` (Direct Lake on OneLake) → `rpt_seattle_airbnb` (PBIR) →
  `dash_seattle_airbnb`, `sc_seattle_airbnb_kpis`, `sc_platform_health`, `app_seattle_airbnb`.
- **Extended:** `wh_seattle_airbnb` (serving views + KPI history), `sqldb_ops` (run log, watermarks),
  Activator rules, workspace monitoring + `kqs_platform_ops` + `rtd_platform_health`,
  `mlexp_/mlm_listing_price`, `prpt_listing_fact_sheet`, AI enrichment, Semantic Link Labs tests, governance.
- **Stretch:** `da_seattle_airbnb` (paid), Copilot (paid), `udf_listing_annotation` + translytical task
  flow, `gql_seattle_airbnb`, `sjd_dq_profiler`, Fabric Maps.

<non_negotiables>
1. **No hard-coded workspace, lakehouse or connection GUIDs** in notebooks, SQL or Python. Resolve by name
   (`lh_silver.silver.listing` 3-part names; `notebookutils.lakehouse.getWithProperties("lh_bronze")["properties"]["abfsPath"]`)
   plus the variable library. Notebooks have **no default lakehouse** (this keeps schema-qualified names
   working). If the runtime rejects 3-part-name **writes**, write by path
   (`<abfsPath>/Tables/<schema>/<table>`) through one helper in `src/seattle_airbnb/io.py`, never inline.
2. **Item cross-references inside Git definitions** (pipeline → notebook, notebook → environment) use the
   target item's `.platform` `logicalId` with workspace id `00000000-0000-0000-0000-000000000000`.
   **Verify this with a round-trip in Phase 3** (sync to Dev, commit back from Fabric, diff). If Fabric
   normalizes to a different form, adopt Fabric's form repo-wide and record a Platform delta.
3. `logicalId` values are UUID4s you generate once and **never change**. Folder name = `displayName` + `.` + type.
4. **Flag, don't delete** (ADR-008). Quarantine only rows that break contracts.
5. **Personal data:** `reviewer_name` and review `comments` never leave `lh_silver`; `host_name` and
   `host_url` are OLS-hidden in the model.
6. **No secrets in the repo**, ever. No raw data in Git (`data/raw/` stays ignored; only `data/sample/` is committed).
7. Every estimated KPI (category C) is labelled *Estimated* in visuals, measure descriptions and docs.
8. The Core path must run on a **Fabric trial**. Paid-only features sit behind `ai_enrichment_mode` or are Stretch.
</non_negotiables>

---

## 6. Layer specifications

### 6.1 Landing and Bronze (`pl_10_ingest_bronze`, `nb_10_bronze_ingest`, `nb_11_bronze_reconcile`)
- Pipeline: `GetMetadata` (childItems of `Files/landing/seattle_airbnb`) → `IfCondition` (exactly the 3
  expected names, or one zip that `nb_10` expands) → `ForEach` `Copy` landing →
  `Files/raw/<entity>/ingest_date=<yyyy-MM-dd>/<batch_id>/` (immutable archive) → `TridentNotebook nb_10` →
  `TridentNotebook nb_11` → move landing files to `processed/` on success or `rejected/` on failure.
- Reader contract (**verified on the real files with Spark 4.1.1**):
  ```python
  (spark.read.format("csv")
     .option("header", True).option("multiLine", True)
     .option("quote", '"').option("escape", '"')          # RFC-4180 doubled quotes; embedded CR/LF
     .option("encoding", "UTF-8").option("inferSchema", False)
     .option("mode", "PERMISSIVE").option("columnNameOfCorruptRecord", "_corrupt_record")
     .schema(all_string_schema_plus_corrupt_record)       # explicit: the corrupt column only appears with an explicit schema
     .load(path))
  ```
- Add the audit columns from doc 03 §1. Write Delta `bronze.<entity>_raw`, partitioned by `_ingest_date`,
  with `replaceWhere "_batch_id = '<id>'"` so re-runs are idempotent.
- `nb_11` asserts: logical counts = golden counts, `_corrupt_record` = 0, header column lists equal the
  profile `column_names`, SHA-256 equals the profile. On mismatch it calls `notebookutils.notebook.exit`
  with a failure payload, which makes the pipeline take the failure path to a `Fail` activity.

### 6.2 Silver (`nb_20_silver_listing_host`, `nb_21_silver_calendar`, `nb_22_silver_review`, `nb_23_silver_dq_gate`, `nb_24_silver_review_enrichment`)
- Implement **every rule in doc 03**: money, percent, boolean and array parsers; pseudo-null token
  mapping (exempt person names); city/state/zip standardization with nearest-neighbour zip imputation
  (haversine; deterministic tie-break on `listing_id`); amenity canonicalization (40 amenities, 54,820
  bridge rows); host extraction (2,751, attribute-consistency assertion); `calendar_updated` parsing;
  outlier flags (`minimum_nights_model`, `maximum_nights_capped`, `guests_included_adjusted`); text
  truncation flags; review flags (`is_automated_cancellation` + `cancellation_days_before_arrival`,
  `is_same_day_repeat`, `is_probable_duplicate` on guest reviews only with similarity ≥ 0.95,
  `is_before_host_since`, `is_blank_comment`).
- `MERGE` on business keys with `_record_hash` change detection, so a re-run changes nothing. Enable
  Change Data Feed (`TBLPROPERTIES (delta.enableChangeDataFeed = true)`) on Silver tables (for
  incremental Gold builds) and on the Gold base tables that feed the MLVs (for MLV optimal refresh).
- **DQ framework** (`src/seattle_airbnb/dq/`): declarative rules (`rule_id`, `table`, `severity` in
  critical/warning, `expression`, `expected`) evaluated per batch and written to `ops.dq_result`
  (`batch_id, rule_id, table, severity, passed, failed_rows, sample_keys, evaluated_ts`). A critical
  failure stops the pipeline. Include, at minimum: PK uniqueness, FK integrity (0 orphans), calendar
  completeness (365 per listing), the price-null-iff-unavailable invariant, availability windows =
  calendar counts, `number_of_reviews` = review rows, the coordinate bounding box, enum domains, and the
  golden anomaly counts (city variants, N/A literals, 796 automated postings).
- **Reference data:** `df_reference_data` (Dataflow Gen2, *Enter data* tables → `lh_silver.ref`, Replace
  mode) with the 5 `ref_*` tables in doc 03 §5. Write `ref_amenity_category` with real categories for all
  40 amenities, and `ref_kpi_target` from the doc 04 targets (`is_illustrative = true`).
- **Enrichment** (`nb_24`), driven by `ai_enrichment_mode`:
  - `fabric_ai`: guest reviews that aren't blank or duplicate, processed **incrementally** (anti-join with
    `silver.review_enrichment`). Steps: language detection (`ai.classify` into ISO codes or `ai.extract`,
    whichever is more reliable in an eval on 200 samples), then `ai.translate` to English for non-English
    rows, then `ai.analyze_sentiment` (positive/negative/neutral/mixed), then `ai.classify` topics
    (cleanliness, location, host/communication, value, check-in, noise, parking, amenities, other).
    Respect `ai_sample_size` in dev. Persist `df.ai.stats` to `ops.ai_usage`. Handle
    `CapacityExceededResult` and `ExceptionResult` rows by leaving them null and retrying next run.
  - `oss`: `langdetect` (seeded) + VADER compound score (thresholds ±0.05) on English reviews only.
  - Record `enrichment_method` and `model` on every row.

### 6.3 Gold (`nb_30_gold_dimensions`, `nb_31_gold_facts`, `nb_32_gold_mlv_definitions`, `nb_33_gold_kpi_values`)
- Tables, grains, keys and expected counts: doc 03 §6 (authoritative). Surrogate keys are
  `xxhash64(business_key || effective_from)` as BIGINT; the unknown member is `-1` in every dimension.
- `dim_date`: 2008-01-01 … 2017-12-31 (3,653 rows) with `date_key`, `date`, year, quarter, month
  (number, name, short), `year_month`, ISO week, day-of-week (number, name), `is_weekend` (Sat/Sun),
  `is_weekend_night` (Fri/Sat), `us_federal_holiday`, `is_complete_year`, `is_complete_month` relative to
  the data coverage per fact (calendar coverage ends 2017-01-02; reviews coverage ends 2016-01-03).
- `dim_listing` and `dim_host`: **SCD2** (`effective_from = snapshot_date`, `effective_to = 9999-12-31`,
  `is_current`, `hash_diff` over the tracked attributes listed in doc 03). Prove correctness with a
  **synthetic second snapshot** generated in tests only (`tests/fixtures/synthetic_snapshot_2016_04_04/`,
  clearly named; never loaded in Fabric).
- `fact_listing_snapshot`: the per-listing metrics in doc 03 §2.8 + doc 04, including
  `est_reviews_ltm`, `est_nights_booked`, `est_occupancy_rate`, `est_annual_revenue_usd` (parameters
  read from `ref_occupancy_model`), `has_dynamic_pricing`, `price_per_guest_usd`, `cleaning_fee_ratio`,
  `host_listings_count_local`, `minimum_nights_model`, `availability_*`, review scores, and
  `predicted_price_usd` / `price_gap_pct` (Extended ML).
- `fact_listing_calendar_day` (snapshot × listing × date; 1,393,570 rows): `is_available`,
  `nightly_price_usd` (null when unavailable), `price_vs_base_ratio`, `price_anomaly`, plus FKs. Write by
  `replaceWhere snapshot_date_key = …`, ordered by `listing_sk, date_key`, with V-Order on.
- `fact_review` (84,849 rows): FKs, `reviewer_id` (degenerate), flags, `comment_length`, `language`,
  `sentiment_label`, `sentiment_score`, `topic`, `cancellation_days_before_arrival`.
- **MLVs** (`nb_32`, Spark SQL, `CREATE MATERIALIZED LAKE VIEW IF NOT EXISTS`): `gold.agg_neighbourhood_snapshot`,
  `gold.agg_month_availability_price`, `gold.agg_host_portfolio` and `gold.agg_review_month_sentiment`, each
  with at least one `CONSTRAINT … CHECK … ON MISMATCH DROP` or `FAIL` rule (e.g. `availability_rate BETWEEN 0 AND 1`).
- **KPI tables:** `gold.kpi_definition` (38 rows from doc 04) and `gold.kpi_value` (city scope + breakdowns
  by neighbourhood group and room type; snapshot, month and year grains where meaningful), with the status
  computed using the doc 04 §G rule. `gold.kpi_value` is the **oracle** for the DAX tests.
- **Warehouse (E):** `wh_seattle_airbnb` with schemas `serving` (views over `lh_gold` via cross-database
  queries), `kpi` (`kpi_value_history` + `usp_snapshot_kpi_values` + `v_scorecard_current`) and `sec`.
  Author it as a Warehouse Git item (SQL project).
- **ML (E):** `nb_40_ml_price_model_train` (scikit-learn `HistGradientBoostingRegressor` on `log1p(base_price)`;
  features: room/property types, accommodates, bedrooms, bathrooms, beds, neighbourhood, amenity flags,
  review score, superhost, instant bookable, cancellation rank, `minimum_nights_model`; 5-fold CV;
  MLflow autolog into `mlexp_listing_price`; register `mlm_listing_price`; log MAE and R² in USD) and
  `nb_41_ml_price_model_score` (batch scoring into `fact_listing_snapshot`). Document the model card: it's
  a benchmark, not a price recommendation.

### 6.4 Ops and observability
- `sqldb_ops` (E): `ops.pipeline_run`, `ops.activity_run`, `ops.watermark`, `ops.batch_control`, and the
  procedures `ops.usp_start_run` / `ops.usp_end_run`, called with `SqlServerStoredProcedure`. Author it as
  a SQL database Git item (SQL project).
- `lh_silver.ops`: `dq_result`, `dq_profile`, `row_count_reconciliation`, `ai_usage`.
- Structured logging: one JSON line per step (`batch_id`, `notebook`, `step`, `rows_in`, `rows_out`,
  `duration_s`, `status`), plus the notebook exit payload for pipelines.

---

## 7. Orchestration, configuration and triggers

### 7.1 Pipelines
Implement the DAG in doc 05 §6 exactly. For every activity:
- `policy`: timeout (notebooks ≤ 1 h, copies ≤ 30 min), `retry: 2`, `retryIntervalInSeconds: 60`, and `secureInput`/`secureOutput` where payloads could carry personal data.
- Failure path: `SqlServerStoredProcedure ops.usp_end_run (Failed)` → `Teams` + `Office365Email` → `Fail`
  with `errorCode` = `<layer>_<check>` and a message that includes `@pipeline().RunId`.
- Parameters: `p_batch_id` (default `@pipeline().RunId`), `p_snapshot_date` (`2016-01-04`), `p_run_mode`
  (`full`/`incremental`), `p_ai_enrichment_mode` (default = the variable-library value).
- Child invocation uses `ExecutePipeline` with `waitOnCompletion: true`.
- `pl_40_publish`: *Refresh SQL analytics endpoint* (`lh_gold`) → `PBISemanticModelRefresh` (Direct Lake
  framing) → `nb_91_semantic_model_tests`.
- `pl_90_maintenance` (weekly): the *Lakehouse maintenance* activity (OPTIMIZE with V-Order; VACUUM with 168 h retention) on all three lakehouses.

### 7.2 Variable library `vl_seattle_airbnb` (value sets `dev`, `test`, `prod`)
`bronze_lakehouse`, `silver_lakehouse`, `gold_lakehouse` (String names), `landing_folder`,
`snapshot_date`, `ai_enrichment_mode` (`oss` in dev on trial / `fabric_ai` where paid / `off`),
`ai_sample_size` (500 dev / 0 = all elsewhere), `ai_model_deployment` (`gpt-5-mini`),
`occupancy_review_rate` (0.5), `occupancy_avg_stay` (3), `occupancy_cap` (0.7), `alert_email` and
`teams_channel_id` (placeholders, set by the human), `dq_fail_on_warning` (false dev, true prod),
`semantic_model_name`. Notebooks read through `src/seattle_airbnb/config.py`, which **falls back to
documented defaults** when `notebookutils` is missing (local tests) or blocked (service principal).

### 7.3 Triggers and alerts (runbook + specs; Activator Git items where feasible)
`act_landing_trigger` (OneLake `FileCreated` on `lh_bronze/Files/landing/seattle_airbnb` → run
`pl_00_master`), `act_kpi_alerts` (report-visual alerts: DQ pass rate < 99.5%, Unavailable Rate < 30%) and
a job-failure rule.

---

## 8. Semantic model `sm_seattle_airbnb` (TMDL, Direct Lake on OneLake)

- Folder: `fabric/sm_seattle_airbnb.SemanticModel/` (`definition.pbism`, `definition/database.tmdl`,
  `model.tmdl`, `expressions.tmdl`, `relationships.tmdl`, `tables/*.tmdl`, `roles/*.tmdl`, `cultures/en-US.tmdl`).
- `expressions.tmdl`: text parameters `WorkspaceId` and `LakehouseId` (`IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true`)
  and the shared expression `DirectLake - lh_gold` built from them with `AzureStorage.DataLake(…, [HierarchicalNavigation=true])`.
- Tables (friendly names): `Date`, `Listing`, `Host`, `Neighbourhood`, `Amenity`, `Listing Amenity`,
  `Listing Snapshot`, `Listing Calendar`, `Review`, `KPI Definition`, `KPI Value`, `Occupancy Parameter`,
  `Ops DQ Result`, `Ops Pipeline Run`, `Measures` (from `gold.measure_table`). Each has a `directLake`
  partition with `entityName`, `schemaName: gold` (or `ref`/`ops`) and `expressionSource`.
- Relationships: doc 05 §7 (single-direction except bridge → Listing; inactive `'Listing Calendar'[snapshot_date_key]`).
  `Date` is marked as the date table.
- **All 38 measures from doc 04** with `formatString`, `description` (≥ 1 sentence, including caveats),
  `displayFolder` = the KPI category. Add a `Time Intelligence` calculation group, field parameters
  (Metric selector, Breakdown selector), what-if parameters for the occupancy model, hierarchies, data
  categories, sort-by columns, and `isHidden` on keys and technical columns. Use `summarizeBy: none` for
  ids and keys.
- Roles: `Neighbourhood Scope` (dynamic RLS through `ref_security_user_scope` + `USERPRINCIPALNAME()`),
  `Restricted Analyst` (OLS: `Host[host_name]` and `Host[host_url]` set to none).
- Write a description on every table, column and measure; descriptions feed Copilot and the data agent.
- `nb_90_semantic_model_bind_refresh`: uses `sempy`/`sempy_labs` to resolve the current workspace and
  `lh_gold` ids, set the M parameters, then refresh (frame). `nb_91_semantic_model_tests`: runs
  `sempy_labs.run_model_bpa` (fail on Error) and evaluates every KPI measure with
  `sempy.fabric.evaluate_dax`, comparing results to `gold.kpi_value` (city scope) within 0.01%; results
  go to `ops.semantic_model_test`.
- Also commit `powerbi/SeattleAirbnb.pbip`, which points at the `.SemanticModel` and `.Report` folders, so
  the human can open the project in Power BI Desktop.

---

## 9. Report `rpt_seattle_airbnb` (PBIR)

- Folder: `fabric/rpt_seattle_airbnb.Report/` (`definition.pbir` with a `byPath` reference to
  `../sm_seattle_airbnb.SemanticModel`; `definition/version.json`, `report.json`, `pages/pages.json`,
  `pages/<page>/page.json`, `pages/<page>/visuals/<visual>/visual.json`, `bookmarks/`,
  `StaticResources/RegisteredResources/<theme>.json`).
- Pages (1280×720, with a mobile layout on pages 1 and 9):
  1. **Executive overview:** 8 KPI cards (K01, K07, K14, K16*, K18*, K21, K25, K29) with a reference to the target; guest-review trend line 2009–2015; neighbourhood-group bar; narrative text box.
  2. **Market & neighbourhoods:** Azure Maps bubble map (lat/long, size = listings, colour = Avg Asking Price); neighbourhood ranking table with conditional formatting; room-type donut.
  3. **Pricing & seasonality:** month × day-of-week matrix heatmap of Avg Asking Price; Seasonal Price Index line; base-price distribution (binned); weekend premium card; price band × room type matrix.
  4. **Availability & estimated occupancy:** forward availability by month (labelled with the booking-curve caveat); Est. Occupancy distribution; inactive listings; what-if parameter slicers; an *Estimated* subtitle on every visual.
  5. **Host performance:** superhost vs other (score, price, est. revenue); response-time bands; host concentration (top-10 hosts' share; professional hosts).
  6. **Guest experience & sentiment:** review-score distribution; sentiment trend; topic breakdown; host cancellation postings; language mix.
  7. **Amenities impact:** amenity prevalence × Avg Asking Price × Avg Review Score (scatter), via the bridge.
  8. **Listing detail (drill-through on Listing):** attributes card, 365-day availability strip, price line, latest reviews list (no reviewer names), amenities.
  9. **KPI scorecard:** one card per scorecard metric (these exact visuals get connected to the scorecard), plus a KPI matrix from `KPI Value` with status icons.
  10. **Data quality & pipeline health:** DQ pass rate, failed rules, freshness, run history, row-count reconciliation.
  Plus tooltip pages (listing hover, neighbourhood hover) and **About the data** (source, CC BY 4.0 attribution, snapshot date, estimation method, caveats).
- Use a custom theme (accessible palette, contrast ≥ 4.5:1), alt text on every visual, a logical tab
  order, consistent number formats, no more than about 8 visuals per page, slicers synced across pages
  where relevant, and bookmarks for "Estimated vs observed" views.
- Validate every JSON file against the **pinned** PBIR JSON schemas, vendored into `tools/schemas/pbir/`
  from `github.com/microsoft/json-schemas/tree/main/fabric/item/report/definition`. Every
  field reference must exist in the TMDL (enforced by the validator).
- Extended: `fabric/prpt_listing_fact_sheet.PaginatedReport/` (RDL; parameters neighbourhood and listing;
  DAX dataset on the semantic model). If generated RDL proves fragile, ship a minimal valid RDL plus a
  Report Builder runbook.

---

## 10. Items outside Git: scripted runbooks (`docs/runbooks/`)

- `dashboard_build.md`: the exact tiles (source page and visual name), 3-row layout with sizes, the live
  page pin (page 9), theme, mobile layout, data alerts (thresholds from doc 04), optional Power Automate flow.
- `scorecard_build.md`: both scorecards; per metric the name, owner placeholder, connected visual (page and visual name), target, status rules and submetrics. **No Hierarchies.**
- `org_app.md`, `data_agent.md` (sources, AI instructions, 15 example questions with expected answers drawn from baselines), `activator_rules.md`, `deployment_pipeline.md`, `workspace_monitoring.md`, `security_governance.md`.
- Each runbook ends with a **verification checklist** with expected values.

---

## 11. Engineering standards, repository layout and testing

### 11.1 Layout (create it in Phase 1; keep it current)
```text
fabric/                     # Fabric Git root: one folder per item  <displayName>.<Type>/ (+ .platform)
src/seattle_airbnb/         # single source of truth for transforms: config, io, schemas, parsers, bronze/, silver/, gold/, dq/, kpi/, enrich/
tests/                      # unit/ (pure functions), integration/ (local Spark+Delta on data/sample), golden/ (full data, marker: full_data)
tools/                      # profiler, fixture builder, validate_fabric_items.py, tmdl_lint.py, pbir_validate.py, dax_lint.py, fetch_delta_jars.sh, build_wheel.sh
deploy/                     # fabric-cicd config.yml, parameter.yml, deploy.py (optional CD)
powerbi/                    # SeattleAirbnb.pbip
docs/                       # 01–06, adr/, runbooks/, PROGRESS.md
.github/workflows/          # ci.yml, cd-fabric.yml (manual dispatch)
```

### 11.2 Code
- Python 3.13, type hints throughout, `ruff` (lint + format), docstrings that explain *why*, no wildcard
  imports. Transforms are **pure functions of DataFrames**. Notebooks are thin wrappers: a parameters
  cell, config resolution, one library call, metric emission, and an exit payload.
- The library ships as a wheel attached to `env_seattle_airbnb` (`Libraries/CustomLibraries/`). CI
  checks that the committed wheel's version and hash match `src/`. Fallback (ADR required):
  `tools/build_inline_notebooks.py` generates `nb_00_common` for `%run` if custom-library publishing is blocked.
- Never use pandas default NA parsing (`dtype=str, keep_default_na=False`). Use Spark for anything above the fixture size.
- Spark settings: V-Order and optimized write on, an explicit schema everywhere, no `collect()` on large
  data, broadcast only small dimensions, deterministic ordering before `MERGE` and writes.

### 11.3 Local test harness (verified in this repo's environment)
- `python3.13 -m venv .venv`, then `pip install pyspark==4.1.1 delta-spark==4.4.1 pandas pyarrow pytest ruff jsonschema`.
- Behind proxies, Ivy can't resolve Delta, so `tools/fetch_delta_jars.sh` downloads
  `io/delta/delta-spark_4.1_2.13/4.4.1/delta-spark_4.1_2.13-4.4.1.jar` and
  `io/delta/delta-storage/4.4.1/delta-storage-4.4.1.jar` from Maven Central into `.cache/jars/`.
  `tests/conftest.py` builds the session with `spark.jars`, `DeltaSparkSessionExtension` and `DeltaCatalog`.
  (Local Delta 4.4.1 vs Fabric Delta 4.2: use only features available in 4.2.)
- Test matrix (minimum): one unit test per parser and rule (pseudo-nulls, money with thousands
  separators, `t/f`, both array syntaxes, city/zip/state, `calendar_updated`, automated-posting regex and
  days-before-arrival, duplicate and same-day-repeat logic, `minimum_nights_model`); integration tests
  covering the fixture end-to-end (Bronze reader trap 127 vs 60, Silver counts from `manifest.json`, Gold
  keys and SCD2 with the synthetic snapshot, idempotency of a second run); golden tests on the full data
  (marker `full_data`, skipped when the raw zip is absent) asserting **every** count and KPI baseline.

### 11.4 Static validators (they must run in CI)
- `validate_fabric_items.py`: `.platform` schema, unique logicalIds, folder name = displayName.type,
  notebook-content.py structure (header line, `# METADATA`/`# META` JSON validity, cell markers, no
  hard-coded GUIDs), pipeline JSON (known activity types, acyclic `dependsOn`, references resolve to
  existing logicalIds, policies present), environment YAML, variable-library value sets complete.
- `tmdl_lint.py`: indentation (tabs), unique `lineageTag`s, relationships reference existing columns,
  every measure has `formatString`, `description` and `displayFolder`, partitions are `directLake`. If
  the .NET SDK is available, also round-trip through `Microsoft.AnalysisServices` `TmdlSerializer`.
- `pbir_validate.py`: JSON-schema validation against the vendored schemas, plus field references resolved against the TMDL.
- `dax_lint.py`: balanced delimiters, referenced tables, columns and measures exist, no `/` between measures (use `DIVIDE`), no `DISTINCTCOUNT` on nullable columns without a justification.

### 11.5 Optional connected mode (only if the human enables it)
If the human has authenticated (`az login` / `fab auth login`) or provided service-principal env vars,
you may use the Fabric CLI, `fabric-cicd` or REST to import items into **Dev only**, run notebooks and
pipelines, query the SQL endpoint, and run DAX through `executeQueries`. **Ask before every outward-facing
action** (deploy, run, delete), print the exact command first, and never touch Test or Prod.

---

## 12. Execution plan: phases, deliverables, gates

Each phase ends with: tests green → validators green → `docs/PROGRESS.md` updated → conventional commit(s)
→ push to the working branch → **Phase report (§13)** → wait for the human's go-ahead (unless they
pre-approved continuous execution).

| Phase | Scope | Key deliverables | Gate (must be true) |
|---|---|---|---|
| **0 Bootstrap** | Read all ground truth; check checksums; check the Skills plug-ins; plan | `docs/PROGRESS.md` (plan, risks, open questions), task list, `.venv`, profiler re-run | Profile reproduces exactly; batched questions answered (capacity type, workspace names, connected mode yes/no) |
| **1 Engineering foundation** | Library skeleton, parsers, config, local Spark + Delta harness, validators, CI | `src/…`, `tests/…`, `tools/validate_*`, `.github/workflows/ci.yml`, `pyproject.toml` | All parser unit tests pass; reader-trap test passes (127 vs 60); CI green |
| **2 Fabric foundation** | Lakehouses (schemas), environment, variable library, shortcut metadata | `fabric/lh_*.Lakehouse`, `env_…Environment`, `vl_…VariableLibrary` | Validators green; runbook steps 2.1–2.3 written |
| **3 Bronze** | Ingest pipeline + notebooks + reconciliation | `pl_10…`, `nb_10…`, `nb_11…` | Local integration test reproduces the golden counts; logicalId round-trip check scheduled with the human |
| **4 Silver** | Cleansing, DQ framework, reference dataflow, enrichment | `nb_20–24`, `df_reference_data`, `src/…/dq` | Every doc 03 rule has a test; fixture and full-data counts match; all critical DQ rules pass |
| **5 Gold** | Dims (SCD2), facts, MLVs, KPI tables, Warehouse (E), ML (E) | `nb_30–33`, `nb_40–41`, `wh_…Warehouse` | Gold counts = doc 03 §6; `kpi_value` = baselines ±0.01%; SCD2 synthetic test passes |
| **6 Orchestration & ops** | Master and child pipelines, `sqldb_ops`, maintenance, triggers, monitoring | `pl_00`, `pl_20–40`, `pl_90`, `sqldb_ops.SQLDatabase`, `kqs_/rtd_` items, runbooks | Pipeline validator green (references, policies, failure paths) |
| **7 Semantic model** | TMDL model, roles, calc group, field parameters, bind/refresh/test notebooks | `sm_…SemanticModel`, `nb_90`, `nb_91`, `powerbi/*.pbip` | TMDL and DAX lint green; every doc 04 measure present with metadata |
| **8 Reports** | PBIR report (10 pages + extras), theme, paginated (E) | `rpt_…Report`, `prpt_…PaginatedReport` | PBIR schema validation green; every field reference resolves |
| **9 Non-Git items** | Dashboard, scorecards, org app, data agent (S), Activator | `docs/runbooks/*` | Runbooks complete, with verification checklists |
| **10 CI/CD & governance** | Deployment-pipeline runbook, `fabric-cicd` CD (optional), security, labels, endorsement | `deploy/*`, `cd-fabric.yml`, `security_governance.md` | CD dry-run (`--dry-run`/what-if) documented; no secrets in repo (scan) |
| **11 Hardening & handover** | Performance notes, final docs, end-to-end checklist | `README.md`, updated docs 02/05, final `PROGRESS.md` | Definition of done (§2) checklist all ticked, or explicitly deferred with reason |

---

## 13. Phase report format (post this at every gate)

```markdown
## Phase <n> report — <name>   Status: ✅ complete | ⚠️ complete with deviations | ❌ blocked
**Delivered:** <files/items, one line each>
**Verification:** <command> → <result summary>  (repeat; include counts vs golden numbers)
**Not verifiable here (needs Fabric):** <item> → runbook step <ref>
**Human actions required now:** 1. … 2. …
**Decisions / ADRs:** <links>   **Platform deltas found:** <list or none>
**Risks & open issues:** <list>   **Next phase plan:** <3–6 bullets>
```

---

## 14. Guardrails and escalation

- **Ask only when blocked**, and batch your questions with a recommended default for each. Otherwise
  choose the conventional option, note it in PROGRESS, and continue.
- If a primary source contradicts this prompt, the source wins: log a Platform delta, adapt, and flag it in the next report.
- Preview features are allowed only in Extended or Stretch, or behind a flag with a documented fallback.
- Never weaken a test, DQ rule or validator to get green. Fix the cause, or change the specification
  through an ADR plus the docs and tests together.
- Never commit secrets, tokens, raw data or personal-data samples. Never print secrets in logs.
- Never claim Fabric-side success you didn't observe. Use "authored + statically validated" honestly.
- Keep the data licence: Inside Airbnb CC BY 4.0 attribution on the report's *About the data* page and in the README.
- Prefer boring, well-supported features in the Core path. Creativity belongs in the report and in insight, not in plumbing.

---

## Appendix A · Minimal format anchors (verify before use; Fabric may normalize)

`.platform`
```json
{
  "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
  "metadata": { "type": "Notebook", "displayName": "nb_10_bronze_ingest", "description": "Bronze ingest of raw CSVs" },
  "config": { "version": "2.0", "logicalId": "<uuid4 generated once>" }
}
```

`notebook-content.py` (PySpark)
```python
# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {
# META     "environment": { "environmentId": "<env logicalId>", "workspaceId": "00000000-0000-0000-0000-000000000000" }
# META   }
# META }

# PARAMETERS CELL ********************

p_batch_id = "manual"
p_snapshot_date = "2016-01-04"

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

from seattle_airbnb.bronze.ingest import run_bronze_ingest
result = run_bronze_ingest(spark, batch_id=p_batch_id, snapshot_date=p_snapshot_date)
notebookutils.notebook.exit(result.to_json())

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
```

Pipeline notebook activity (inside `pipeline-content.json` → `properties.activities[]`)
```json
{
  "name": "Bronze ingest",
  "type": "TridentNotebook",
  "dependsOn": [ { "activity": "Archive raw files", "dependencyConditions": [ "Succeeded" ] } ],
  "policy": { "timeout": "0.01:00:00", "retry": 2, "retryIntervalInSeconds": 60, "secureInput": false, "secureOutput": false },
  "typeProperties": {
    "notebookId": "<nb_10 logicalId>",
    "workspaceId": "00000000-0000-0000-0000-000000000000",
    "parameters": { "p_batch_id": { "value": { "value": "@pipeline().RunId", "type": "Expression" }, "type": "string" } }
  }
}
```

TMDL Direct Lake table (indent with tabs)
```text
table Listing
	lineageTag: <uuid>
	sourceLineageTag: [gold].[dim_listing]

	column listing_sk
		dataType: int64
		isHidden
		formatString: 0
		summarizeBy: none
		sourceColumn: listing_sk
		lineageTag: <uuid>

	partition Listing = entity
		mode: directLake
		source
			entityName: dim_listing
			schemaName: gold
			expressionSource: 'DirectLake - lh_gold'
```

## Appendix B · Phase 0 opening moves (do these first, in order)

1. Create the task list for Phases 0–11. Open `docs/PROGRESS.md` with a status table, a decision log, Platform deltas and open questions.
2. Verify the raw zip checksums; re-run `tools/profile_raw_data.py` into a temp file and diff it against `docs/assets/raw_data_profile.json` (ignore `generated_utc`).
3. Check which tools are available: Skills for Fabric plug-ins, Microsoft Learn MCP, Java 21, Python 3.13, network access to Maven and PyPI, `dotnet`, `fab`. Record the result in PROGRESS.
4. Ask the batched blocking questions (capacity: trial or F2+? workspace names OK? connected mode? GitHub folder `/fabric` OK?), each with a recommended default.
5. Post the Phase 0 report and wait.
