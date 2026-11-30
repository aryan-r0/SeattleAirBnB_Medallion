# 02 · Project Walkthrough: from raw CSVs to certified Power BI in Microsoft Fabric

This is the **human runbook**. Claude Code (driven by
[`prompts/CLAUDE_CODE_MASTER_PROMPT.md`](../prompts/CLAUDE_CODE_MASTER_PROMPT.md)) writes the code, item
definitions, tests and docs. **You** perform the steps that need the Fabric portal, Power BI Desktop or
tenant permissions. Phases here use the same numbers as the prompt's phases.

Legend: 🧑 = you, in Fabric or Power BI · 🤖 = Claude Code · ✅ = verification with the expected result ·
⚠️ = pitfall. Design reference: [`05_architecture_and_decisions.md`](05_architecture_and_decisions.md).
Expected numbers: [`assets/raw_data_profile.json`](assets/raw_data_profile.json) and
[`03_data_dictionary.md` §6](03_data_dictionary.md).

---

## Phase −1 · Prerequisites (one-off, ~1 h)

### Licences and capacity
| Need | Why | Minimum |
|---|---|---|
| Fabric capacity | Lakehouse, Spark, pipelines, Warehouse, deployment pipelines | **Trial** is enough for all Core and most Extended items |
| Paid capacity **F2+** (or P1+) | AI Functions, data agent, Copilot (not supported on trial) | Only for Stretch and AI-gated items |
| Power BI **Pro** or **PPU** | Author and share reports, dashboards and scorecards in shared workspaces; set dashboard alerts | Every author |
| GitHub account | Fabric Git integration (cloud GitHub only) | This repo |

### Tenant settings (admin portal → *Tenant settings*): ask your Fabric admin if greyed out
1. *Users can create Fabric items*.
2. *Users can synchronize workspace items with their Git repositories* **and** *…with GitHub repositories*.
3. *Service principals can use Fabric APIs* (only for the optional `fabric-cicd` path).
4. *Users can use Copilot and other features powered by Azure OpenAI* (+ cross-geo processing if your region requires it). Only for AI items on paid capacity.
5. *Workspace monitoring* (Extended).

### Local tools
* Git, Python **3.13**, Java **21** (to mirror Fabric Runtime 2.0 for local Spark tests).
* Power BI Desktop (Windows) to open the generated **PBIP** (TMDL + PBIR) for visual validation.
* Claude Code with **Skills for Fabric** (official Microsoft plug-ins):
  ```bash
  claude plugin marketplace add microsoft/skills-for-fabric
  ```
  ```bash
  claude plugin install fabric-skills@fabric-collection
  ```
  ```bash
  claude plugin install powerbi-authoring@fabric-collection
  ```
  Restart Claude Code and run `/skills` to confirm they loaded.
* Optional (connected mode): Azure CLI (`az login`), Fabric CLI (`pip install ms-fabric-cli`, `fab auth login`).

✅ `python --version` → 3.13.x · `java -version` → 21 · `/skills` lists the Fabric and Power BI skills.

---

## Phase 0 · Bootstrap and ground truth (🤖 mostly)

1. 🧑 Put the archive at `data/raw/SeattleAirBnB.zip` (git-ignored), or attach it to the Claude Code session.
2. 🧑 Start Claude Code at the repo root and paste the **launch line** from the README:
   > Read `prompts/CLAUDE_CODE_MASTER_PROMPT.md` in full and execute it, starting at Phase 0. Stop at each phase gate and report.
3. 🤖 Creates the venv, runs `tools/profile_raw_data.py`, verifies the SHA-256 checksums, writes `docs/PROGRESS.md`,
   and asks you only the blocking questions: capacity type, workspace names, whether connected mode is available.
4. 🧑 Answer the questions and approve the Phase 0 report.

✅ The profiler prints `listings=3818 calendar=1393570 reviews=84849`, and the checksums match the profile JSON.

---

## Phase 1 · Shared library and local test harness (🤖)

🤖 Builds the `src/seattle_airbnb/` package (pure, unit-testable transforms with no `notebookutils`
imports), `tests/` (pytest unit and integration tests on local Spark 4.1 + Delta), the fixture in
`data/sample/`, and the validators (`tools/validate_fabric_items.py`, TMDL and PBIR lint). It also adds a
GitHub Actions CI workflow.

✅ `pytest -m "unit or integration"` is green. The fixture test proves the naive CSV reader returns
**127** listings while the production reader returns **60**.

⚠️ Behind a corporate proxy, Spark's Ivy may fail to resolve `io.delta:delta-spark`. The harness then
downloads the Delta jars with `curl` and passes them through `spark.jars` (already scripted).

---

## Phase 2 · Fabric foundation (🧑 + 🤖)

### 2.1 Create workspaces (🧑)
*Fabric portal → Workspaces → + New workspace*
* `ws_seattle_airbnb_dev`, `ws_seattle_airbnb_test`, `ws_seattle_airbnb_prod` (no spaces; the MLV data-quality report fails on spaces or special characters).
* *Advanced* → License mode → your Fabric/trial capacity. Optional: assign a **domain** (e.g. *Hospitality Analytics*).
* Workspace settings → *Data Engineering/Science* → *Spark settings* → Runtime **2.0**; enable the **Native execution engine** on the environment (2.3).

### 2.2 Connect Dev to Git (🧑)
*Workspace settings → Git integration → GitHub → Add account* (fine-grained token with *Contents: read/write*)
→ repository `SeattleAirBnB_Medallion`, branch `main`, folder **`/fabric`** → **Connect and sync**.

⚠️ Connect **only Dev** to Git. Test and Prod receive content through the deployment pipeline (Phase 10).

### 2.3 Sync foundation items (🤖 generates, 🧑 syncs)
🤖 Phase 2 commits these items under `/fabric`:
`lh_bronze.Lakehouse`, `lh_silver.Lakehouse`, `lh_gold.Lakehouse` (schemas enabled),
`env_seattle_airbnb.Environment` (Runtime 2.0, `Setting/Sparkcompute.yml`,
`Libraries/PublicLibraries/environment.yml`), `vl_seattle_airbnb.VariableLibrary` (value sets
`dev`/`test`/`prod`).

🧑 *Source control → Updates → Update all*. Then open `env_seattle_airbnb` → **Publish**: Git sync only
stages environment changes. Use **Full** publish mode for scheduled workloads.
🧑 Open `vl_seattle_airbnb` and confirm the **active value set** is `dev`.

✅ The three lakehouses appear with `dbo` plus the schemas created on first run; the environment shows *Published*.

⚠️ If a lakehouse syncs without schemas, delete it and recreate it with *Lakehouse schemas* checked (schemas can't be enabled later).

---

## Phase 3 · Land the raw data and build Bronze

### 3.1 Upload the files (🧑)
Unzip locally first (the archive holds a `SeattleAirBnB/` folder). Use `-j` to drop it so the CSVs land directly in `data/raw/`:
```bash
unzip -j -o data/raw/SeattleAirBnB.zip -d data/raw/
```
*lh_bronze → Files → … → New subfolder* `landing/seattle_airbnb` → **Upload files** → `listings.csv`, `calendar.csv`, `reviews.csv`.
Alternatives: OneLake file explorer (drag and drop), AzCopy, or the Fabric CLI (`fab auth login` first).
Create the folder once:
```bash
fab create "ws_seattle_airbnb_dev.Workspace/lh_bronze.Lakehouse/Files/landing/seattle_airbnb"
```
Then copy each CSV (repeat for `calendar.csv` and `reviews.csv`):
```bash
fab cp ./data/raw/listings.csv "ws_seattle_airbnb_dev.Workspace/lh_bronze.Lakehouse/Files/landing/seattle_airbnb/"
```

### 3.2 Run Bronze (🧑 runs what 🤖 built)
🤖 Delivers `nb_10_bronze_ingest`, `nb_11_bronze_reconcile` and `pl_10_ingest_bronze`
(*GetMetadata → If 3 files → ForEach Copy landing→`Files/raw/<entity>/ingest_date=…/<batch_id>/` → notebooks → move landing→processed*).
🧑 Sync from Git, open `pl_10_ingest_bronze` → **Run**.

✅ Expected Bronze row counts (SQL analytics endpoint of `lh_bronze`):
```sql
SELECT 'listings', COUNT(*) FROM bronze.listings_raw UNION ALL
SELECT 'calendar', COUNT(*) FROM bronze.calendar_raw UNION ALL
SELECT 'reviews',  COUNT(*) FROM bronze.reviews_raw;
-- 3818 / 1393570 / 84849 ; _corrupt_record IS NOT NULL → 0 rows
```
⚠️ If listings show **7,868** rows, the reader is missing `multiLine=true` / `escape='"'`.

---

## Phase 4 · Silver: cleanse, conform, enrich

### 4.1 Reference data with Dataflow Gen2 (🧑 + 🤖)
🤖 Generates `df_reference_data.Dataflow` (Power Query M with *Enter data* tables: `ref_property_type_group`,
`ref_amenity_category`, `ref_kpi_target`, `ref_occupancy_model`, `ref_security_user_scope`). The data
destination is `lh_silver`, schema `ref`, mode **Replace**.
🧑 Open the dataflow → confirm the destination binding to `lh_silver` → **Save & run**.
⚠️ When a pipeline invokes a dataflow, the reference can still point to the source workspace after
promotion. Re-point it in Test and Prod (known limitation).

### 4.2 Silver notebooks (🧑 runs `pl_20_build_silver`)
`nb_20_silver_listing_host`, `nb_21_silver_calendar`, `nb_22_silver_review`, `nb_23_silver_dq_gate`.
✅ Expected:
| Check | Expected |
|---|---|
| `silver.listing` / `silver.host` | 3,818 / 2,751 |
| `silver.listing_amenity` | 54,820 rows, 40 distinct amenities |
| `silver.listing_calendar` | 1,393,570; `nightly_price_usd IS NULL` = 459,028 (= unavailable) |
| `silver.review` | 84,849; `is_automated_cancellation` = 796; `is_same_day_repeat` = 2 rows |
| City values | only `Seattle` (with `city_raw` preserving the 7 originals) |
| `zipcode` | 0 malformed; 7 imputed (`zipcode_imputed = true`) |
| `ops.dq_result` | every *critical* rule = pass |

### 4.3 Review enrichment (🧑 decides the mode)
Set `vl_seattle_airbnb.ai_enrichment_mode`:
* `fabric_ai` (paid F2+): `ai.analyze_sentiment`, `ai.translate` (non-English, about 1.2%) and `ai.classify` (topics). Start with `ai_sample_size = 500` in `dev`, check `df.ai.stats`, then run the full set (about 84 K guest reviews).
* `oss` (trial): `langdetect` + VADER on English reviews; non-English rows get `sentiment_label = NULL`.
* `off`: skip.

⚠️ AI Functions on Runtime 2.0 need Microsoft's temporary setup steps (`nest_asyncio` for pandas); the
notebook applies them automatically. Cost appears in the Capacity Metrics app as the *AI Functions* operation.

---

## Phase 5 · Gold: star schema, materialized lake views, KPI tables

🧑 Run `pl_30_build_gold` (→ `nb_30_gold_dimensions`, `nb_31_gold_facts`, *Refresh materialized lake view*
activity, `nb_33_gold_kpi_values`).

✅ Row counts (see the data dictionary §6): `dim_date` 3,653 · `dim_listing` 3,818 · `dim_host` 2,752 (incl. unknown) ·
`dim_neighbourhood` 88 · `dim_amenity` 40 · `bridge_listing_amenity` 54,820 · `fact_listing_snapshot` 3,818 ·
`fact_listing_calendar_day` 1,393,570 · `fact_review` 84,849.

✅ KPI spot checks (`gold.kpi_value`, city scope): Active Listings 3,818 · Avg Asking Price $137.94 ·
Forward Availability 67.06% · Est. Annual Revenue $31,805,316 · Avg Review Score 94.54 · Guest Reviews 84,053.

🧑 *lh_gold → Materialized lake views → Manage* → check the lineage graph, then *Data quality report → Generate report*.

### 5.1 Warehouse serving layer (Extended)
🧑 Sync `wh_seattle_airbnb` → run `kpi.usp_snapshot_kpi_values` once.
✅ `SELECT TOP 5 * FROM kpi.v_scorecard_current;` returns 38 KPIs with status.

### 5.2 ML price benchmark (Extended)
🧑 Run `nb_40_ml_price_model_train` → *Experiments → mlexp_listing_price* (compare runs) → *Save as ML model* `mlm_listing_price` → run `nb_41_ml_price_model_score`.
✅ `fact_listing_snapshot.predicted_price_usd` is populated; the test-set MAE and R² are logged in MLflow.

---

## Phase 6 · Orchestration, triggers and operations

1. 🧑 Sync `pl_00_master`, `pl_20…pl_40`, `pl_90_maintenance` and `sqldb_ops` (run its post-deployment script if prompted).
2. 🧑 **Connections**: open each pipeline once and authorize the Teams and Office 365 Outlook activities (OAuth).
3. 🧑 **Event trigger**: open `pl_00_master` → **Trigger** (*Set alert*) → source *OneLake events* →
   `Microsoft.Fabric.OneLake.FileCreated` → `lh_bronze` / `Files/landing/seattle_airbnb` → action *Run pipeline*
   → save to a new Activator `act_landing_trigger`. (This creates an eventstream behind the scenes. The
   Activator must be in the same region as the lakehouse.)
4. 🧑 **Schedule fallback**: *Schedule* → daily 06:00 → failure notifications to your group.
5. 🧑 **Maintenance**: schedule `pl_90_maintenance` weekly (Lakehouse maintenance activity: OPTIMIZE + V-Order, VACUUM 7 days).
6. 🧑 **Workspace monitoring** (Extended): *Workspace settings → Monitoring → Add monitoring Eventhouse* →
   sync `kqs_platform_ops` and `rtd_platform_health`.

✅ Drop a copy of the files into `landing/seattle_airbnb` → `pl_00_master` starts within minutes → all children succeed →
`sqldb_ops.ops.pipeline_run` gets a `Succeeded` row → the Teams message arrives only on failure (test by renaming a file).

---

## Phase 7 · Semantic model (`sm_seattle_airbnb`)

1. 🧑 Sync `sm_seattle_airbnb.SemanticModel` (TMDL).
2. 🧑 Run `nb_90_semantic_model_bind_refresh`: it sets the M parameters `WorkspaceId` and `LakehouseId` to this workspace's `lh_gold`, then refreshes (frames).
   *(Manual alternative: model → Open data model → TMDL view → edit the two parameters → Refresh.)*
3. 🧑 *Model settings → Gateway and cloud connections* → create a **fixed-identity** cloud connection for Direct Lake (recommended with RLS).
4. 🧑 *Security* → add members to `Neighbourhood Scope` and `Restricted Analyst`; test with *View as role*.
5. 🧑 Run `nb_91_semantic_model_tests`: Best Practice Analyzer (no *Error* severity) and DAX reconciliation (every measure = `gold.kpi_value` ± 0.01%).
6. 🧑 *Settings → Endorsement* → **Promoted** (or **Certified**, if your tenant allows it). Add a description. Optionally run *Prep data for AI*.

✅ The DAX query view returns `EVALUATE ROW("Listings",[Active Listings],"ADR",[Avg Asking Price])` → 3818, 137.94.

⚠️ Direct Lake on OneLake never falls back to DirectQuery. A table over the guardrails makes the
refresh fail. If that happens, run `pl_90_maintenance` (OPTIMIZE) and retry.

---

## Phase 8 · Report (`rpt_seattle_airbnb`, PBIR) and paginated report

1. 🧑 Sync `rpt_seattle_airbnb.Report`. Optionally open `powerbi/SeattleAirbnb.pbip` in Power BI Desktop and review every page.
2. Pages: **1** Executive overview · **2** Market & neighbourhoods (Azure Maps) · **3** Pricing & seasonality ·
   **4** Availability & estimated occupancy · **5** Host performance · **6** Guest experience & sentiment ·
   **7** Amenities impact · **8** Listing detail (drill-through) · **9** KPI scorecard (cards wired to scorecard metrics) ·
   **10** Data quality & pipeline health · plus tooltip pages and an *About the data* page (attribution, caveats).
3. 🧑 Check the accessibility basics (alt text, tab order, contrast), mobile layout for pages 1 and 9, bookmarks and the field-parameter selectors.
4. Extended: sync `prpt_listing_fact_sheet` (paginated). If the generated RDL doesn't render, open it in Power BI Report Builder and re-save.

✅ Every visual renders with no "Can't display" errors; slicers cross-filter as designed; drill-through from any listing works.

---

## Phase 9 · Dashboard, scorecard, app, data agent (🧑, following 🤖's scripted runbooks)

Dashboards and scorecards can't be stored in Git, so Claude Code generates exact runbooks:
`docs/runbooks/dashboard_build.md` and `docs/runbooks/scorecard_build.md`.

### 9.1 Dashboard `dash_seattle_airbnb`
*Report → page 1 → hover a card → 📌 Pin visual → New dashboard* `dash_seattle_airbnb`. Pin the tiles listed in
the runbook (8 KPI cards + 4 trend visuals), pin page 9 as a **live page**, arrange the 3-row layout, set a
theme, and edit the **mobile layout**.
**Data alerts** (*tile … → Manage alerts*): Unavailable Rate % < 30%, Avg Review Score < 94, DQ Pass Rate < 99.5%.
Optionally, *Integrate with Power Automate* for Teams.

### 9.2 Scorecard `sc_seattle_airbnb_kpis`
*Workspace → + New item → Scorecard*. Create the five metric groups from [`04_kpi_catalog.md` §H](04_kpi_catalog.md).
For each metric: **Connect to data** → `rpt_seattle_airbnb` page 9 → the matching card → current value.
Set the target from `ref_kpi_target` and add **status rules** (e.g. on track if value ≥ target, at risk if ≥ amber, else behind).
Add submetrics per neighbourhood group by hand (scorecard *Hierarchies* were removed in April 2026).
Repeat for `sc_platform_health` (K35–K38).

### 9.3 Org app (Extended)
*Workspace → + New item → Org app* `app_seattle_airbnb` → add the report, dashboard and scorecards → audiences
*Executives* (pages 1, 9) and *Analysts* (all) → publish.

### 9.4 Data agent (Stretch, paid F2+)
*+ New item → Data agent* `da_seattle_airbnb` → sources `sm_seattle_airbnb` + `lh_gold` → paste the agent
instructions and example questions from `docs/runbooks/data_agent.md` → test → publish.

### 9.5 Alerts with Activator (Extended)
On report page 10, right-click the *DQ Pass Rate* card → **Set alert** → condition < 99.5% → email/Teams →
save to `act_kpi_alerts`. Add a *Job events* rule: `pl_00_master` failed → Teams.

---

## Phase 10 · CI/CD, promotion and governance

### 10.1 Deployment pipeline (primary path)
*Workspaces → Deployment pipelines → + New pipeline* `dp_seattle_airbnb` → stages *Development / Test / Production* →
assign the three workspaces → **Deploy** Dev → Test.
* **Variable library**: in Test and Prod, set the active value set to `test` / `prod` (pipelines activate it per stage).
* **Semantic model**: add *parameter rules* for `WorkspaceId` / `LakehouseId`, or run `nb_90_semantic_model_bind_refresh` in each stage.
* **Notebooks**: auto-binding handles dependent items in the same workspace; add a default-lakehouse rule only if you change the design.
* After deploying: re-authorize the Teams and Outlook activities, re-point the dataflow reference, recreate the Activator trigger, and rebuild the dashboard or scorecard from the runbooks (or deploy the dashboard with the pipeline, preview).
* Deploy Test → Prod after the tests pass in Test.

### 10.2 GitHub Actions
* `ci.yml` (always): ruff, pytest (unit + integration on the fixture), `tools/validate_fabric_items.py`, the TMDL and PBIR validators.
* `cd-fabric.yml` (optional, manual dispatch): `fabric-cicd` deploys `/fabric` to Test or Prod with a service principal.
  Needs the GitHub environment secrets `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET` and a required-reviewer rule.

### 10.3 Security and governance
1. Workspace roles → Entra groups (see the architecture §8).
2. *lh_silver → Manage OneLake security* → role `pii_readers` (engineers only) on `silver.review` and `silver.host` (personal-data columns).
3. Sensitivity labels: Silver *Confidential*; Gold, the model and the report *General*.
4. Lineage view: confirm the chain landing → … → report. Purview hub: check the endorsement and label coverage.

---

## Phase 11 · Operate, verify and hand over

| Check | Where | Expected |
|---|---|---|
| End-to-end run time | Monitoring hub | Master pipeline succeeds; note the baseline duration |
| Capacity usage | Fabric Capacity Metrics app | No throttling; AI Functions CU visible when enabled |
| DQ trend | Report page 10 / MLV DQ report | 100% of critical rules pass |
| Data freshness | Scorecard `sc_platform_health` | ≤ 24 h |
| Reconciliation | `nb_91_semantic_model_tests` output | 0 mismatches |
| Docs | `README.md`, `docs/runbooks/*`, `docs/PROGRESS.md` | Complete, with no TODOs |

**Done** = every Core item is deployed in Prod and verified, the Extended items you chose are working,
all tests are green, and the runbooks are good enough that someone else could rebuild the dashboard and
scorecard from them.
