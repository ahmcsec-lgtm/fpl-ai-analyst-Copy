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

The app uses Python, Streamlit, pandas, requests, GitHub Actions and public FPL endpoints. No paid AI API is needed for the core features. Streamlit Community Cloud and GitHub free-tier limits apply. Scheduled GitHub Actions can be delayed or disabled by GitHub, and the public FPL API is undocumented and may change. The app is protected by an owner password in Streamlit Secrets. Exact Wildcard / Free Hit budgets additionally require an authenticated FPL access token stored in Streamlit Secrets; a legacy session-cookie fallback is also supported. The app does not perform FPL account writes.

The xP formula is a transparent heuristic based on public season data (xG/xA or xGI, minutes, appearance, clean-sheet history, form and fixture difficulty). It is not a trained machine-learning model, official FPL projection or guarantee. The squad optimiser is a greedy constrained heuristic, not a globally optimal mathematical solver. Transfer advice cannot fully infer private selling-price rules, free transfers or all chip/transfer state. Always verify decisions in the official FPL site.

## Deploy / update on Streamlit Community Cloud

1. Extract the ZIP.
2. In your existing GitHub repository, upload and replace the application files as directed by the project release instructions.
3. Commit the changes. Streamlit Community Cloud should rebuild the app automatically.
4. In GitHub, open Settings → Actions → General and ensure workflow permissions allow read and write access to repository contents if the weekly report workflow is used.
5. Open Actions → Weekly FPL report → Run workflow to test the first report, if that workflow is configured.

Set `APP_PASSWORD` in Streamlit Secrets to protect the app. To enable exact personal selling prices, set `FPL_ACCESS_TOKEN` to the raw OAuth access-token value from your authenticated FPL browser session. The app sends it as a Bearer token. If no access token is configured, the app can fall back to `FPL_SESSION_COOKIE` for legacy sessions. Never put either secret in GitHub or share it in chat. Access tokens and session cookies expire and may need refreshing.
