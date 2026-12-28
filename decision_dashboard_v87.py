"""Read-only V8.7.1 presentation; existing V8.7 report schema unchanged."""
from decision_archive_v87 import DATA, read
import math


def fmt(value, kind='points'):
    if value is None:
        return '—'
    try:
        v = float(value)
        if not math.isfinite(v):
            return '—'
    except (TypeError, ValueError):
        return '—'
    return {'points': lambda: f'{v:+.2f}', 'decimal': lambda: f'{v:.3f}',
            'percent': lambda: f'{v:.0%}', 'count': lambda: f'{v:,.0f}',
            'unsigned': lambda: f'{v:.2f}'}[kind]()


# Explicit labels preserve the report's units and comparison semantics.
FIELDS = {
    'strategy': ('Strategy', None), 'reference': ('Reference', None),
    'n': ('Samples', 'count'), 'avg_net': ('Average net points', 'unsigned'),
    'avg_gain': ('Average gain (pts)', 'points'), 'win_rate': ('Win rate', 'percent'),
    'cost': ('Hit cost (pts)', 'count'), 'avg_gross_gain': ('Gross gain (pts)', 'points'),
    'avg_net_gain': ('Net gain (pts)', 'points'), 'paid_off': ('Paid off', 'percent'),
    'action': ('Action', None), 'chip': ('Chip', None), 'horizon_weeks': ('Horizon (GWs)', 'count'),
    'gw': ('GW', 'count'), 'horizon': ('Gameweeks', None),
    'actual_auto': ('AI net points', 'unsigned'), 'actual_no_transfer': ('Baseline net points', 'unsigned'),
    'regret': ('Regret (pts)', 'unsigned'), 'status': ('Status', None),
    'bin': ('Probability band', None), 'mean_pred': ('Mean prediction', 'percent'),
    'file': ('File', None), 'reason': ('Reason', None),
}


def display_rows(rows):
    result = []
    for row in rows:
        out = {}
        for key, value in row.items():
            label, kind = FIELDS.get(key, (key.replace('_', ' ').capitalize(), None))
            out[label] = (fmt(value, kind) if kind else '—' if value is None else
                          ', '.join(map(str, value)) if isinstance(value, (list, tuple)) else str(value))
        result.append(out)
    return result


def metrics(st, specs):
    for col, (label, value, kind) in zip(st.columns(len(specs)), specs):
        col.metric(label, fmt(value, kind))


def table(st, pd, rows, empty='No evaluated samples yet.'):
    if rows:
        st.dataframe(pd.DataFrame(display_rows(rows)), hide_index=True, use_container_width=True)
    else:
        st.caption(empty)


def render_decision_dashboard():
    import streamlit as st
    import pandas as pd
    st.subheader('AI Decision Performance — V8.7.1')
    st.caption('Reference-squad research only. Live and retrospective replay are never pooled. No changes to your draft.')
    st.caption('These results are from an independently generated hypothetical squad, not your personal FPL team or the exact recommendations in the live planner. Historical replay also reconstructs appearance inputs from saved player forecasts.')
    path = DATA / 'report.json'
    if not path.exists():
        st.info('Collecting data · Run AI Decision Learning V8.7 in GitHub Actions or python run_decisions_v87.py replay.')
        return
    doc = read(path)
    seasons = doc.get('seasons', {})
    if not seasons:
        st.info('Collecting data · No frozen decisions yet.')
        return
    season = st.selectbox('Decision season', sorted(seasons, reverse=True), key='v87_season')
    mode = st.radio('Decision evidence', ['live', 'replay'], horizontal=True, key='v87_mode',
                    format_func=lambda x: 'Live pre-deadline' if x == 'live' else 'Historical forecast replay')
    r = seasons[season][mode]
    t, c = r['transfer'], r['captain']
    metrics(st, [('Captured decisions', r['captured'], 'count'), ('Evaluated decisions', r['evaluated'], 'count'), ('Pending', r['pending'], 'count')])
    metrics(st, [('Average net gain vs no transfers', r['average_gain'], 'points'), ('Average decision regret', r['average_regret'], 'unsigned'), ('Roll / transfer agreement', t['correct_rate'], 'percent')])
    st.caption(f"Agreement includes ties ({t['tie_n']}); n={t['n']}. Regret is among archived alternatives, not a hindsight optimal squad. Overlapping horizons are not a season points total.")
    if not r['captured']:
        st.info('Collecting data · No decisions captured for this evidence type yet.')
    elif r['pending']:
        st.info('Pending evaluation · Unresolved horizons or missing player results remain pending; missing results are never zero-filled.')
    if r['evaluated']:
        st.caption(f"Evaluated · {r['evaluated']} completed decision record(s).")
    if r['strategies']:
        st.markdown('**Strategy comparison**')
        st.caption('Each strategy is compared with its listed reference; samples and references can differ.')
        table(st, pd, r['strategies'])
        # Chart only common-reference groups; no implied identical sample.
        for ref in sorted({x['reference'] for x in r['strategies']}):
            rows = [x for x in r['strategies'] if x['reference'] == ref and x['avg_gain'] is not None]
            if rows:
                st.caption(f'Average gain (pts) vs {ref} · sample counts in table')
                st.bar_chart(pd.DataFrame(rows).set_index('strategy')[['avg_gain']].rename(columns={'avg_gain': 'Average gain (pts)'}))
    with st.expander('Transfer, captain and chip evaluation'):
        st.markdown('**Transfer comparison**')
        metrics(st, [('Decision agreement', t['correct_rate'], 'percent'), ('Average chosen gain (pts)', t['average_chosen_gain'], 'points'), ('Evaluated comparisons', t['n'], 'count')])
        metrics(st, [('Roll decisions', t['roll_n'], 'count'), ('Transfer decisions', t['transfer_n'], 'count'), ('Tied outcomes', t['tie_n'], 'count')])
        if not t['n']:
            st.caption('Awaiting evaluated transfer comparisons.')
        st.divider()
        st.markdown('**Captain evaluation**')
        metrics(st, [('Average captain bonus (pts)', c['average_bonus'], 'points'), ('Average captain regret (pts)', c['average_regret'], 'unsigned'), ('Evaluated captain weeks', c['n'], 'count')])
        if not c['n']:
            st.caption('Awaiting evaluated captain weeks.')
        for label, key in [('Hit outcomes', 'hits'), ('Chip policy vs ordinary', 'chips'), ('Individual chip counterfactuals', 'chip_counterfactuals')]:
            st.markdown('**' + label + '**')
            table(st, pd, r.get(key, []))
        st.markdown('**Decision archive**')
        rows = [dict(row, status='Evaluated' if row['actual_auto'] is not None and row['actual_no_transfer'] is not None else 'Pending') for row in r['decisions']]
        table(st, pd, rows, 'No captured decisions yet.')
    with st.expander('Monte Carlo calibration (experimental)'):
        st.caption('Brier score: lower is better. Interval coverage refers to simulated 10th–90th percentiles. Walk-forward bins use only previously resolved outcomes; at least 10 prior observations per bin. Correlated samples are not independent.')
        for row in r['calibration']:
            st.markdown('**' + str(row['family']) + '**')
            metrics(st, [('Risk pairs', row['n'], 'count'), ('Raw Brier score', row['raw_brier'], 'decimal'), ('Interval coverage', row['interval_coverage'], 'percent')])
            metrics(st, [('Gain bias (pts)', row['gain_bias'], 'points'), ('Walk-forward samples', row['walk_forward_n'], 'count')])
            metrics(st, [('Walk-forward raw Brier', row['walk_forward_raw_brier'], 'decimal'), ('Walk-forward calibrated Brier', row['walk_forward_calibrated_brier'], 'decimal')])
            table(st, pd, row['bins'], 'No reliability bins yet.')
            if row['bins']:
                st.caption('Reliability by probability band (0–1 scale)')
                st.bar_chart(pd.DataFrame(row['bins']).set_index('bin')[['mean_pred', 'win_rate']].rename(columns={'mean_pred': 'Predicted probability', 'win_rate': 'Observed win rate'}))
        if not r['calibration']:
            st.caption('Awaiting resolved risk pairs.')
    if r['rejected']:
        st.warning('Some records failed archive validation.')
        table(st, pd, r['rejected'])
    st.download_button('Download V8.7 report', path.read_bytes(), 'decision-report-v87.json', 'application/json', key='v87_report')
