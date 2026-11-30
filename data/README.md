# data/

| Path | In Git? | Contents |
|---|---|---|
| `raw/` | **No** (git-ignored) | Put the original `SeattleAirBnB.zip` (or its 3 CSVs) here for local profiling and full-data tests |
| `synthetic/` | Yes (16.7 MB zip) | **SYNTHETIC** companion tables (`data_origin = synthetic_v1`): bookings, guests, per-review ratings, 2015 calendar history, 2016 booked/blocked status, quarterly snapshots, KPI targets. See `docs/07_synthetic_data_and_reevaluation.md`. Regenerate with `tools/synthesize/generate_synthetic.py` |
| `sample/` | Yes (≈1.3 MB) | Deterministic 60-listing fixture with every known defect, plus `manifest.json` (counts and the edge-case → listing_id map) |

## Expected raw files (verify before use)

| File | Logical records | SHA-256 |
|---|---:|---|
| `listings.csv` | 3,818 | `7960e038e927eb8d6a82095e31bb19e2be4d2e77b322c0e3831b6cdad0f752dc` |
| `calendar.csv` | 1,393,570 | `4da5e74ad30525295bb9e67a0108960f1ab0ddc372606abda8cd6380e9e242b3` |
| `reviews.csv` | 84,849 | `54e3590a86919410e37af95a1fa415a3348ddef8f7dffb3460cbb6492630e7bf` |

Check them with:
```bash
python tools/profile_raw_data.py --input data/raw/SeattleAirBnB.zip --output /tmp/profile.json
```

## Source and licence
Inside Airbnb, Seattle WA, scrape 2016-01-04 (also mirrored on Kaggle as "Seattle Airbnb Open Data").
Inside Airbnb data is published under **Creative Commons Attribution 4.0 (CC BY 4.0)**, so the report's
*About the data* page and the README credit the source. Reviews contain reviewer first names. They are
kept out of the Gold layer and the semantic model by design.

In Fabric, the raw files are uploaded to `lh_bronze` → `Files/landing/seattle_airbnb/` (see
`docs/02_project_walkthrough.md`, Phase 3).
