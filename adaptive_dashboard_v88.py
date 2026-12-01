"""Read-only professional adaptive diagnostics."""
from adaptive_v88 import DATA, SPECS, MIN_TRAIN_GWS, MIN_TEST_GWS, MIN_PROSPECTIVE_GWS, load
from decision_dashboard_v87 import fmt


def render_adaptive_dashboard():
    import streamlit as st
    import pandas as pd
    st.subheader('Adaptive Machine Learning — V8.8')
    st.caption('Research shadow mode • Production planner remains V8.7.1 • No paid AI API')
    p=DATA/'report.json'
    if not p.exists():
        st.info('Collecting evidence. Run AI Adaptive Learning V8.8 in GitHub Actions or python adaptive_v88.py.'); return
    report=load(p)
    st.caption('Last research update: '+report['generated_utc'])
    names={'xp':'Adaptive xP weighting','minutes':'Expected minutes','risk':'Monte Carlo probability','threshold':'Transfer threshold'}
    rows=[]
    for key,m in report['models'].items():
        s=m['registry']; rows.append({'Model':names[key],'Samples':m['rows'],'Minimum training samples':SPECS[key]['min_rows'],'Gameweeks':m['gws'],'Walk-forward GWs':m['validation_gws'],'Research status':s['status'].replace('_',' ').title()})
    cols=st.columns(3)
    cols[0].metric('Production model','V8.7.1')
    cols[1].metric('Research promotions',sum(m['registry']['status']=='RESEARCH_PROMOTED' for m in report['models'].values()))
    cols[2].metric('Validation gates passed',sum(m['validation_pass'] for m in report['models'].values()))
    st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
    st.caption(f'Minimum {MIN_TRAIN_GWS} training GWs, {MIN_TEST_GWS} walk-forward GWs and {MIN_PROSPECTIVE_GWS} future validation GWs. Training thresholds apply per model. Correlated player samples are grouped by GW.')
    for key,m in report['models'].items():
        with st.expander(names[key]):
            s=m['registry']; cols=st.columns(3)
            cols[0].metric('Baseline loss',fmt(m['champion_loss'],'decimal'))
            cols[1].metric('Challenger loss',fmt(m['challenger_loss'],'decimal'))
            cols[2].metric('Relative improvement',fmt(m['relative_improvement'],'percent'))
            st.caption(f"Research champion parameter: {s['champion']:.3f} · Candidate: {fmt(s.get('candidate'),'decimal')} · Loss: {SPECS[key]['loss']}")
            if m['folds']:
                df=pd.DataFrame(m['folds']); st.line_chart(df.set_index('gw')[['champion_loss','challenger_loss']]); st.dataframe(df,hide_index=True,use_container_width=True)
            else: st.info('Collecting evidence · No eligible walk-forward folds yet.')
    if report['rejected']: st.warning(f"{len(report['rejected'])} source records rejected; see research report for provenance details.")
    st.caption('Research promotion and rollback do not change the live planner. Transfer challenger is a veto policy on frozen alternatives, not a full search replay.')
