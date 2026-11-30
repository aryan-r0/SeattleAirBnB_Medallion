# CLAUDE.md: standing context for this repository

**Project:** production-grade Microsoft Fabric medallion pipeline (Bronze → Silver → Gold) plus Power BI
(Direct Lake semantic model, PBIR report, dashboard, KPI scorecard) over the Inside Airbnb Seattle
dataset (scrape 2016-01-04).

**The work plan is `prompts/CLAUDE_CODE_MASTER_PROMPT.md`.** Read it before doing anything substantial.
Progress and resume state: `docs/PROGRESS.md` (create it in Phase 0 if missing).

## Authoritative inputs (don't contradict them; change them only through an ADR)
- `docs/05_architecture_and_decisions.md`: binding architecture, component map, naming, ADRs
- `docs/03_data_dictionary.md`: column rules and expected Gold row counts
- `docs/04_kpi_catalog.md`: KPI definitions and baselines
- `docs/assets/raw_data_profile.json`: golden counts, checksums and KPI baselines (re-generate with `tools/profile_raw_data.py`)

## Non-negotiables (short form; the full list is in the master prompt §5)
- No hard-coded workspace, lakehouse or connection GUIDs; resolve items by name plus the variable library `vl_seattle_airbnb`.
- Bronze CSV reader: `multiLine=true, quote='"', escape='"', inferSchema=false`, explicit all-string schema. Default options corrupt the row counts.
- pandas: always `dtype=str, keep_default_na=False` (real names "Nan"/"Na"; literal "N/A" tokens).
- Flag, don't delete. Personal data (`reviewer_name`, `comments`) stays in `lh_silver`.
- No secrets and no raw data in Git (`data/raw/` is ignored; `data/sample/` is the committed fixture).
- Never claim Fabric-side success you didn't observe; say "authored + statically validated" instead.

## Commands
```bash
python tools/profile_raw_data.py --input data/raw/SeattleAirBnB.zip --output docs/assets/raw_data_profile.json
python tools/make_sample_fixture.py --input data/raw/SeattleAirBnB.zip --output data/sample
```
Test, lint and validator commands are added in Phase 1 and must be recorded here.
