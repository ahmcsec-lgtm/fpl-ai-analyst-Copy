"""Read-only diagnostics; no backtesting computation on Streamlit rerun."""
from decision_archive_v87 import DATA, read


def render_decision_dashboard():
    import streamlit as st
    import pandas as pd
    st.subheader('AI Decision Performance — V8.7')
    st.caption('Reference-squad research only. Live and retrospective replay are never pooled. No changes to your draft.')
    path=DATA/'report.json'
    if not path.exists():
        st.info('No report yet. Run AI Decision Learning V8.7 in GitHub Actions or python run_decisions_v87.py replay.'); return
    doc=read(path); seasons=doc.get('seasons',{})
    if not seasons: st.info('No frozen decisions yet.'); return
    season=st.selectbox('Decision season',sorted(seasons,reverse=True),key='v87_season')
    mode=st.radio('Decision evidence',['live','replay'],horizontal=True,key='v87_mode',format_func=lambda x:'Live pre-deadline' if x=='live' else 'Historical forecast replay')
    r=seasons[season][mode]; a,b,c=st.columns(3)
    a.metric('Captured decisions',r['captured']); b.metric('Evaluated decisions',r['evaluated']); c.metric('Pending',r['pending'])
    def fmt(v): return '—' if v is None else f'{v:+.2f}'
    a,b,c=st.columns(3); a.metric('Average net gain vs no transfers',fmt(r['average_gain'])); b.metric('Average decision regret',fmt(r['average_regret'])); t=r['transfer']; c.metric('Roll / transfer agreement', '—' if t['correct_rate'] is None else f"{t['correct_rate']:.0%}")
    st.caption(f"Agreement includes ties ({t['tie_n']}); n={t['n']}. Regret is among archived alternatives, not a hindsight optimal squad. Overlapping horizons are not a season points total.")
    if r['pending']: st.info('Unresolved horizons or missing player results remain pending; missing results are never zero-filled.')
    if r['strategies']: st.dataframe(pd.DataFrame(r['strategies']),hide_index=True,use_container_width=True)
    with st.expander('Transfer, captain and chip evaluation'):
        st.write('Transfer comparison',t); st.write('Captain evaluation',r['captain'])
        for label,key in [('Hit outcomes','hits'),('Chip policy vs ordinary','chips'),('Individual chip counterfactuals','chip_counterfactuals'),('Decision archive','decisions')]:
            st.markdown('**'+label+'**')
            if r.get(key): st.dataframe(pd.DataFrame(r[key]),hide_index=True,use_container_width=True)
            else: st.caption('No resolved sample.')
    with st.expander('Monte Carlo calibration (experimental)'):
        st.caption('Brier score: lower is better. Interval coverage refers to the simulated 10th–90th percentiles. Walk-forward bins use only previously resolved outcomes; at least 10 prior observations per bin. Correlated samples are not independent.')
        for row in r['calibration']:
            st.write({k:v for k,v in row.items() if k!='bins'})
            if row['bins']: st.dataframe(pd.DataFrame(row['bins']),hide_index=True,use_container_width=True)
        if not r['calibration']: st.caption('No resolved risk pairs.')
    if r['rejected']: st.warning('Some records failed archive validation.'); st.dataframe(pd.DataFrame(r['rejected']),hide_index=True,use_container_width=True)
    st.download_button('Download V8.7 report',path.read_bytes(),'decision-report-v87.json','application/json',key='v87_report')
