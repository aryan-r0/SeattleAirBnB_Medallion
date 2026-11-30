# Seattle Airbnb: Medallion Architecture on Microsoft Fabric

An end-to-end, production-grade **Microsoft Fabric** project. Raw Inside Airbnb Seattle CSVs, uploaded
straight to a Lakehouse, flow through a **Bronze → Silver → Gold** medallion into a **Direct Lake
semantic model**, a **Power BI report**, a **dashboard**, **KPI metrics** (a Gold KPI table and a Power BI
scorecard) and a governed data model. Along the way it uses as many Fabric capabilities as make sense:
lakehouses with schemas, Spark notebooks, materialized lake views, pipelines, Dataflow Gen2, variable
libraries, a Warehouse, a SQL database, Activator, workspace monitoring, ML experiments, AI Functions,
Git integration and deployment pipelines.

> **Status:** planning and specification complete (this commit). The build itself is driven by the
> master prompt below.

## Deliverables in this repository

| # | Deliverable | File |
|---|---|---|
| 1 | Dataset quality assessment: **6.5 / 10** for this assignment, with missing-data inventory | [`docs/01_data_quality_assessment.md`](docs/01_data_quality_assessment.md) |
| 2 | Step-by-step project walkthrough (human runbook, Phases −1 … 11) | [`docs/02_project_walkthrough.md`](docs/02_project_walkthrough.md) |
| 3 | Data dictionary and Bronze → Silver → Gold mapping | [`docs/03_data_dictionary.md`](docs/03_data_dictionary.md) |
| 4 | KPI catalog: 38 KPIs, DAX, baselines, targets | [`docs/04_kpi_catalog.md`](docs/04_kpi_catalog.md) |
| 5 | Target architecture, component map and ADRs | [`docs/05_architecture_and_decisions.md`](docs/05_architecture_and_decisions.md) |
| 6 | References (Microsoft Learn, checked Nov 2026) | [`docs/06_references.md`](docs/06_references.md) |
| 7 | **Master prompt for Claude Code (CTO + lead developer + PM)** | [`prompts/CLAUDE_CODE_MASTER_PROMPT.md`](prompts/CLAUDE_CODE_MASTER_PROMPT.md) |
| 8 | Golden expectations (counts, checksums, anomalies, KPI baselines) | [`docs/assets/raw_data_profile.json`](docs/assets/raw_data_profile.json) |
| 9 | Reproducible profiler and test-fixture builder | [`tools/`](tools/) |
| 10 | 60-listing edge-case fixture for tests | [`data/sample/`](data/sample/) |
| 11 | **Synthetic companion data** (bookings, guests, ratings, history) and re-evaluation: **6.6 → 8.9** | [`docs/07_synthetic_data_and_reevaluation.md`](docs/07_synthetic_data_and_reevaluation.md), [`data/synthetic/`](data/synthetic/) |

## Dataset at a glance

Inside Airbnb, Seattle, scrape **2016-01-04**: **3,818** listings (92 columns), **1,393,570** calendar
rows (365 days forward per listing) and **84,849** reviews (2009–2016). Structural integrity is
excellent: unique keys, zero orphans, 100% cross-file consistency. It has realistic dirt (currency
strings, `N/A` literals, multi-line CSV fields, 7 spellings of "Seattle"), but **no bookings or
revenue** (occupancy is modelled), it is a **single snapshot**, and it is **10 years old**. Details are in
the assessment.

## Architecture (summary)

```mermaid
flowchart LR
  CSV[("Raw CSVs")] --> LND["lh_bronze: Files/landing"]
  LND -->|"OneLake event, Activator"| PL["pl_00_master"]
  PL --> B[("Bronze<br/>raw strings + audit")] --> S[("Silver<br/>typed, cleansed, DQ, AI-enriched")] --> G[("Gold<br/>star schema, MLVs, KPI tables")]
  G --> SM{{"Semantic model<br/>Direct Lake on OneLake"}} --> R["Report"] --> D["Dashboard"]
  R --> SC["Scorecard"]
  G --> WH[("Warehouse<br/>serving + KPI history")]
```

Full design: [`docs/05_architecture_and_decisions.md`](docs/05_architecture_and_decisions.md).

## How to use the master prompt

1. Install the Microsoft **Skills for Fabric** plug-ins in Claude Code (optional but strongly recommended).

   ```bash
   claude plugin marketplace add microsoft/skills-for-fabric
   ```
   ```bash
   claude plugin install fabric-skills@fabric-collection
   ```
   ```bash
   claude plugin install powerbi-authoring@fabric-collection
   ```

2. Place `SeattleAirBnB.zip` in `data/raw/` (git-ignored), or attach it to the session.
3. Start Claude Code at the repo root and send:

   > Read `prompts/CLAUDE_CODE_MASTER_PROMPT.md` in full and execute it, starting at Phase 0. Stop at every phase gate and report.

4. Do the Fabric-portal steps from [`docs/02_project_walkthrough.md`](docs/02_project_walkthrough.md) as each phase gate asks.

## Reproduce the profile

```bash
python tools/profile_raw_data.py --input data/raw/SeattleAirBnB.zip --output docs/assets/raw_data_profile.json
```

## Data source and licence

Data © [Inside Airbnb](http://insideairbnb.com/), licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Reviewer names are excluded from the Gold layer
and the semantic model by design.
