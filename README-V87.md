# AJK Bola Wawei AI V8.7 — Decision Backtesting

Baseline: uploaded repository ZIP commit `83c417167c5c601bf2a1d7be138b247bc593e91a` (V8.6). This is an offline research/evaluation layer. No paid AI API, credentials or writes to the FPL website. `app.py` and all manual UI controls are unchanged. The only UI change is a read-only section in the existing AI Diagnostics. The two engine edits add optional audit exports (`decision_audit=False` by default), not new prediction or ranking formulas. V8.1 remains shadow-only.

## Installation (Windows PowerShell)

1. Stop Streamlit (`Ctrl+C`). Extract the patch outside the repository, in Downloads. In your existing repository terminal run:

   ```powershell
   py -3.11 "$env:USERPROFILE\Downloads\AJK_Bola_Wawei_AI_V8.7_Decision_Backtesting_Patch\install_v87.py" .
   ```

   If the filename is nested, locate it using `Get-ChildItem "$env:USERPROFILE\Downloads" -Filter install_v87.py -Recurse -File`. Use the actual path. Installer verifies the patch payload and normalized source hashes from the uploaded commit, checks prior modules and test files, creates a sibling backup and rolls back on copy errors. It does not copy or overwrite historical data, reports, ML artifacts, theme or user configuration. If `BASELINE MISMATCH` appears, do not force the upgrade. Use a fresh copy of the exact uploaded baseline or reconcile the differences first. Keep the backup until local and GitHub tests pass.

2. Existing dependencies suffice. If necessary: `py -3.11 -m pip install -r requirements.txt -r requirements-v81.txt -r requirements-v82.txt`.
3. Run the new suite:

   ```powershell
   py -3.11 -m unittest -v test_decision_v87
   ```

   Expected: 14 tests, OK.
4. Full regression:

   ```powershell
   py -3.11 -m unittest -v test_decision_v87 test_chip_strategy_v86 test_decision_v85 test_monte_carlo_v84 test_ui_v835 test_ui_v834 test_ui_v833 test_ui_v832 test_ui_v831 test_decision_v83 test_milp_v82 test_fast_greedy_v821 test_engine test_learning_v8 test_ml_v81
   py -3.11 benchmark_v87.py
   ```

   Expected: 101 tests; with PuLP/HiGHS installed, no skips. Benchmark is synthetic and is not an FPL accuracy measurement.
5. Replay the local V8 archive without network access:

   ```powershell
   py -3.11 run_decisions_v87.py replay
   py -3.11 -m streamlit run app.py
   ```

   In the sidebar open AI diagnostics, then AI Decision Performance — V8.7. Select Historical forecast replay. The supplied baseline contains GW12 pre-deadline forecasts and only GW1–11 final outcomes; the replay is expected to be pending until GW12 actuals are collected. Empty metric values are intentional. Select Live pre-deadline to view the independent prospective experiment. Normal Overview, Transfers, Chips are unchanged.
6. Other commands (run separately, stop Streamlit if desired):

   ```powershell
   py -3.11 run_decisions_v87.py evaluate
   py -3.11 run_decisions_v87.py weekly --window-hours 24 --horizon 3
   ```

   `evaluate` only reads archives; `weekly` requires network access to public FPL API, collects checked outcomes, captures an upcoming GW only within its deadline window, and replays previously uncaptured archived forecasts. `capture` is the same without replay. `--horizon` supports 1–6 consecutive future GWs, capped at the current chip half. `--root` and `--v8-root` allow separate archive folders. The archive writer never overwrites a frozen decision. Do not use different horizon/config for an existing archive to claim a new independent experiment.

## GitHub deployment

Upload these 9 files to the corresponding locations **in one commit**:

- `fpl_engine.py` (replace)
- `chip_strategy_v86.py` (replace)
- `learning_dashboard.py` (replace)
- `decision_archive_v87.py`, `run_decisions_v87.py`, `decision_dashboard_v87.py` (new)
- `test_decision_v87.py`, `benchmark_v87.py`, `README-V87.md` (new)

Also upload BOTH workflows in `.github/workflows/`:

- `decision-v87-tests.yml`
- `ai-decision-v87.yml`

Total: 11 repository files. No need to upload the safe installer or evidence folder. Do not remove older tests or dependencies. Run **Decision Backtesting V8.7 Tests**. It requires production HiGHS tests (no skip). Then run **AI Decision Learning V8.7** manually. Its schedule is every 6 hours at minute 32 UTC; it shares the V8 writer concurrency group, checks the actual FPL deadline, and commits newly generated research records and refreshed diagnostics to `main`. A schedule is not guaranteed to execute at the exact minute; missed capture windows remain missing. Enable Actions and ensure the workflow can write to the repository (branch protections may require changes by the owner). Free-tier runner and hosting quotas apply. No workflow deploy or API capture was executed by the patch author. The workflow is configured to run, not already activated on your account.

## Evidence model

- **Live**: one independent hypothetical reference squad per upcoming GW, £100m budget, 1 FT, all four chips hypothetically unused for that experiment (not an account's actual chip inventory). Prior finalized points available by capture start select the reference squad; future projections do not select that initial squad. Freeze public price, xP, minutes, appearance and availability, fixture counts and strategy settings. Store hashes and exact frozen legal lineups, ordered bench, captain, vice, transfers and hits. Only publish if calculation finishes before deadline. Not a copy of a personal user's app recommendation. No manager ID is recorded.
- **Replay**: reconstruct from existing V8.0 forecast rows captured before deadline. Use historical prices, xP and minutes with reconstructed appearance; no future player outcomes are inputs. Prior finalized player points require `observed_utc <= cutoff`. The existing archive has only one forecast GW at a time and omits blank players, so replay is single-GW and cannot reproduce the original live context or all old policy versions. Label as retrospective, never pool with live.
- Compare Auto AI, Safe, Balanced, Aggressive, no transfers, net-xP-only within retained beam, no Monte Carlo/timing ablation, no timing ablation, highest-xP captain with the Auto squad, V8.6 ordinary and chip policies. The ablations are **not** exact V8.3/V8.4 replays; no-risk selection still shares V8.5 discovery/utility. Strategy rows use matched per-case references but sample counts can differ; not an independent head-to-head season league table. Each record is one independent reference-squad case, future paths frozen rather than re-optimized weekly. Overlapping horizons must not be summed as season performance.
- Bounded research settings: beam 4, candidate count 5, max 2 transfers per GW, hits allowed, static prices, MILP seeds off, bounded Fast Greedy for chip squads. This is intentionally less expensive than interactive production search. Live user settings and MILP defaults are not changed. Research settings are stored in each record.
- Outcome scoring uses V8 final player-GW totals (collector requires finished and data_checked), respects formation, bench priority, goalkeeper substitution, captain/vice fallback, Bench Boost, Triple Captain and hits. Missing player outcomes make paths pending. Ordinary paths also independently check transfer membership, initial budget, FT and hit consistency. Chip rebuild/restoration comes from V8.6 frozen paths; formation and hit rules validated. Auto-sub uses a maximum legal substitution subset with bench-order tie-break, not verified against every official substitution edge case.
- Net gain uses already deducted points hits. Hit evaluation compares with best projected no-hit path among recorded alternatives, not hindsight. Roll/transfer agreement includes ties, displayed separately. Regret is only versus recorded first-action alternatives; captain regret compares against other frozen XI players. Chip evaluations compare matching chip and ordinary paths (horizon length displayed for chip counterfactuals); not global optimization of a season chip inventory.
- Monte Carlo uses original paired scenario statistics from V8.4/V8.6 (10,000 samples when active); probability of strict positive gain, Brier score, mean gain bias and 10th–90th percentile coverage. Walk-forward reliability uses only previously observed outcomes in the same mode, earlier cutoff and same probability bin; minimum 10 prior observations per bin. Calibration is diagnostic, not fed back to live decisions. Current probability model remains experimental. More data is required; no performance improvement claim.
- Archives: `data/learning_v87/<season>/live/gwNN.json`, `.../replay/gwNN.json`, `data/learning_v87/report.json`. Records include content hashes, timestamps, engine file hashes and forecast/API provenance. Hashes detect accidental changes, not malicious forgery by someone able to edit the entire archive. Missing or invalid records are excluded/pending. Actual outcomes come from existing `data/learning_v8` and are never guessed. Do not replace earlier archives with reconstructed versions.
- A full source ZIP is provided separately for inspection or a fresh folder; the patch is preferred for your existing repository. It includes the original baseline data/models plus the GW12 retrospective record and pending report generated from the supplied archive. The patch evidence directory is not installed.

## Rollback

The installer reports a sibling backup directory containing the original replaced files. Stop Streamlit and copy the three original files back (`fpl_engine.py`, `chip_strategy_v86.py`, `learning_dashboard.py`). Remove the newly added V8.7 modules and workflow files if reverting completely; keep any `data/learning_v87` research archives separately. To revert GitHub, revert the upgrade commit rather than deleting historical data. Never overwrite the data directory when applying the patch.
