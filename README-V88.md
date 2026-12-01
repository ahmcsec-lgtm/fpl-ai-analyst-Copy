# AJK Bola Wawei AI V8.8 — Adaptive Machine Learning (shadow research)

Baseline: uploaded GitHub ZIP commit `779d9f4826bc94a22686ef8e16af4d2d71bb57b3`.
This patch adds a working adaptive research trainer, registry, validation, automatic
research promotion and rollback, diagnostics and scheduled GitHub workflow. It does
NOT change production recommendations. Production activation of learned weights
requires separate end-to-end validation and integration; no live adaptive switch
is included. All previous planning, manual controls, V8.1 model files, historical
archives and UI pages are unchanged. No new third-party dependencies or paid APIs.

## Install (Windows PowerShell)

1. Stop Streamlit with Ctrl+C. Extract `AJK_Bola_Wawei_AI_V8.8_Adaptive_Patch.zip`
   to Downloads. In your current repository folder run:

   ```powershell
   py -3.11 "$env:USERPROFILE\Downloads\AJK_Bola_Wawei_AI_V8.8_Adaptive_Patch\install_v88.py" .
   ```

   The hash-guarded installer accepts the exact uploaded baseline or already
   installed patch bytes (CRLF/LF normalized), backs up changed files in a sibling
   folder, and restores attempted changes on copy error. If BASELINE MISMATCH,
   do not force installation. Compare local files with the uploaded commit first.
   Existing historical archives are not overwritten.

2. Run `py -3.11 -m unittest -v test_adaptive_v88`, then
   `py -3.11 -m unittest discover -v` (118 tests expected).
3. Run `py -3.11 benchmark_v88.py`.
4. Run `py -3.11 adaptive_v88.py` to create `data/learning_v88/report.json`
   from local archived data. No network needed.
5. Run `py -3.11 -m streamlit run app.py`, open AI Diagnostics and scroll to
   Adaptive Machine Learning — V8.8. All previous diagnostics remain.
6. Upload the seven program/workflow files below and README to GitHub main.
   **Do not overwrite existing learning data with the full-source ZIP.**
   Run Decision Backtesting V8.7 Tests first, then AI Adaptive Learning V8.8.
   The adaptive workflow is scheduled every six hours and shares the existing
   archive writer concurrency group. It needs permission to commit to main.
   Existing V8.0/V8.1/V8.7 workflows must remain enabled; this workflow consumes
   their archives rather than downloading new FPL data itself.

## Files to commit
- `adaptive_v88.py` (new)
- `adaptive_dashboard_v88.py` (new)
- `test_adaptive_v88.py` (new)
- `benchmark_v88.py` (new)
- `learning_dashboard.py` (replace, append-only wrapper)
- `.github/workflows/decision-v87-tests.yml` (replace)
- `.github/workflows/ai-adaptive-v88.yml` (new)
- `README-V88.md` (new, optional documentation)

The installer does not copy evidence logs or sample report into the live archive.
The workflow or CLI generates the report. To reverse manually, stop Streamlit,
restore the files in the printed backup and remove the newly installed program
files/workflow. Do not delete existing V8 learning data.

## Models and gates

- xP / minutes: choose bounded convex blend of V8 base and pre-deadline V8.1 ML
  prediction. Single-fixture players with matching base values and timestamps only;
  no missing ML value is imputed. Minimize MAE grouped by GW. Minutes clipped 0–90.
- Risk: bounded additive correction to strict-win Monte Carlo probability for
  live best-transfer vs legacy risk-reference pairs only. Minimize Brier loss.
  Ties count as non-wins. Does not change risk penalties or chip engine.
- Threshold: learn a nonnegative extra xP floor (0–2 points) for vetoing a
  champion TRANSFER in favor of the archived best ROLL. Zero preserves champion
  action exactly. Not a full adaptive beam search, no promotion of extra hits.
- All four use fixed small grids, current-season-only fitting, chronological
  group splits, and train only with labels resolved strictly before each cutoff.
  Replay records are excluded from decision/risk training. Current season
  archives are assumed trustworthy; historical base-model training provenance is
  inherited from V8.1. This is not a full historical model retraining service.
- Minimum 1,000 player observations each for points/minutes; 12 matched live
  comparisons each for risk/threshold. 8 distinct training GWs, at least 4 eligible
  walk-forward validation GWs, >=3% mean weekly loss improvement, strict wins in
  >=75% of validation groups. Earlier planning suggested 100 risk pairs/30
  transfer comparisons, but only one target pair per GW is collected here, so
  those minima would make risk promotion impossible in a single season. This
  smaller gate is for research only, not sufficient for production approval.
- Challenger parameters are frozen when walk-forward gates pass. Only forecasts
  whose cutoffs occur AFTER candidate freeze and whose results are resolved can
  contribute to the next stage. Require >=4 prospective GW groups, >=3% loss
  improvement and >=75% group wins to promote the research champion. Roll back
  to its predecessor if mean loss over the latest four later resolved GWs exceeds
  predecessor by >5% (with tiny numerical tolerance). Season changes reset registry.
  Rejection/rollback will require changed evidence before another challenge.
- Research registry/report is written atomically, not a pickle/executable model.
  Its promotion does not activate the production planner. No user Team ID is stored.
- Overlapping multi-GW decision paths are correlated, not independent trials.
  GW grouping prevents a large player count from masquerading as many weeks,
  but does not eliminate correlation across weeks. No claims of statistical
  significance, true season-long profit, or guaranteed FPL gain.
- UI displays the V8.7.1 production model, research validation metrics and status.
  The actual engine remains bit-for-bit unchanged; prospective end-to-end planner
  validation and a guarded activation hook are future work, explicitly not delivered.

## Results from baseline ZIP

479 eligible xP forecast pairs and 479 expected-minute pairs, both GW12 only.
No completed eligible live transfer risk or threshold comparison. All models
COLLECTING; no fitted challenger is eligible, no promotion. GW13 outcomes or
future data not included in supplied archive are not inferred or backfilled.
Synthetic benchmark measures CPU time, not real predictive performance.

## Verification limits

The source ZIP was inspected and its embedded commit ID verified. Direct remote
GitHub access failed DNS, so the current remote head is not independently verified.
The complete regression suite was run in Python 3.13.5; two production solver tests
were skipped because PuLP/HiGHS are unavailable locally. Existing GitHub workflow
requires HiGHS and uses Python 3.11. Streamlit browser and GitHub execution need
verification on the user's machine/repository. No data source files were modified.
