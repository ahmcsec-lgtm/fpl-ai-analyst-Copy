# FPL AI Analyst — upgraded free core

A Streamlit app for FPL manager, with a public Team ID analyzer.

## Included features

- Statistical captain and vice-captain shortlist
- Transparent one-Gameweek expected-points (xP) estimates
- Same-position transfer comparisons using public picks selling-price fields when available
- Wildcard / Free Hit 15-player squad builder with position quotas and max-three-per-club constraint (requires authenticated private selling prices for exact budget calculations)
- Differential finder filtered by ownership, price and minutes
- Fixture difficulty matrix and squad rotation view
- Weekly Markdown report generator and GitHub Actions schedule
- Public team profile/history analyzer

## Cost and limitations

The app uses Python, Streamlit, pandas, requests, GitHub Actions and public FPL endpoints. No paid AI API is needed for the core features. Streamlit Community Cloud and GitHub free-tier limits apply. Scheduled GitHub Actions can be delayed or disabled by GitHub, and the public FPL API is undocumented and may change. The app is protected by an owner password in Streamlit Secrets. Exact Wildcard / Free Hit budgets additionally require an FPL session cookie stored in Streamlit Secrets; the app does not perform FPL account writes.

The xP formula is a transparent heuristic based on public season data (xG/xA or xGI, minutes, appearance, clean-sheet history, form and fixture difficulty). It is not a trained machine-learning model, official FPL projection or guarantee. The squad optimiser is a greedy constrained heuristic, not a globally optimal mathematical solver. Transfer advice cannot fully infer private selling-price rules, free transfers or all chip/transfer state. Always verify decisions in the official FPL site.

## Deploy / update on Streamlit Community Cloud

1. Extract the ZIP.
2. In your existing GitHub repository `fpl-ai-analyst`, upload and replace `app.py`, `requirements.txt`, and `README.md`.
3. Upload the new `fpl_engine.py` and `weekly_report.py` to the repository root.
4. Upload `.github/workflows/weekly-report.yml` preserving its folder path.
5. Keep the `reports` folder; GitHub does not track empty folders, so it may be omitted until the first report is generated.
6. Commit the changes. Streamlit Community Cloud should rebuild the app automatically.
7. In GitHub, open Settings → Actions → General and ensure workflow permissions allow read and write access to repository contents. Save if you change it.
8. Open Actions → Weekly FPL report → Run workflow to test the first report. The workflow is also scheduled for Mondays at 01:00 UTC (09:00 Malaysia time).

Set `APP_PASSWORD` in Streamlit Secrets to protect the app. To enable exact personal selling prices, also set `FPL_SESSION_COOKIE` to the complete `Cookie` header value copied from a successful request to the FPL website (include `pl_profile` and any `sessionid` cookie present). Never put either secret in GitHub or share it in chat. The FPL session cookie expires and may need refreshing.
