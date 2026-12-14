import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from data import synthetic_company,synthetic_peers,live_bundle
from valuation import Assumptions,analyse
from reports import charts,excel,tear_sheet,DISCLAIMER

st.set_page_config(page_title='FinSight | Equity Terminal',page_icon='📈',layout='wide')
st.markdown("""<style>
.block-container{max-width:1500px;padding-top:2rem;padding-bottom:3rem}
[data-testid="stMetric"]{background:#111e30;border:1px solid #25354a;border-radius:10px;padding:16px}
[data-testid="stMetricLabel"]{color:#9baec3}
[data-testid="stSidebar"]{border-right:1px solid #25354a}
.stTabs [data-baseweb="tab-list"]{gap:14px;border-bottom:1px solid #25354a}
.finsight-kicker{color:#5ee0c1;font-size:12px;letter-spacing:2px;font-weight:700}
</style><div class="finsight-kicker">FINSIGHT ANALYTICS / RESEARCH WORKSPACE 01</div>""",unsafe_allow_html=True)
st.title('Equity Terminal')
st.caption('Fundamental valuation · Market context · Research workflow | '+DISCLAIMER)
with st.sidebar:
    st.markdown('### FinSight Analytics')
    st.caption('01 / EQUITY RESEARCH')
    st.header('Research inputs')
    mode=st.radio('Data mode',['Offline demonstration','Live Yahoo Finance'])
    with st.form('universe'):
        ticker=st.text_input('US target ticker','WMT').strip().upper()
        ps=st.text_input('4–6 peer tickers (comma separated)','COST,TGT,KR,BJ')
        load=st.form_submit_button('Load research universe',use_container_width=True)
    st.divider(); st.header('Valuation assumptions')
    rf=st.number_input('Risk-free rate (%)',0.,20.,4.3,.1)/100
    erp=st.number_input('Equity risk premium (%)',0.,20.,5.,.1)/100
    kd=st.number_input('Pre-tax cost of debt (%)',0.,30.,5.5,.1)/100
    tax=st.number_input('Tax rate (%)',0.,60.,21.,.5)/100
    term=st.number_input('Terminal growth (%)',-5.,10.,2.5,.25)/100
    g1=st.number_input('Year 1 FCFF growth (%)',-50.,100.,8.,.5)/100
    fade=st.number_input('Growth fade (percentage points/year)',0.,20.,1.,.5)/100
    sources=st.text_area('Assumption sources and dates','Illustrative assumptions — replace before using real data.')
    st.caption('Bear/bull paths shift each annual FCFF growth rate by −/+ 3 percentage points.')

@st.cache_data(ttl=3600,show_spinner=False)
def get_live(t,peers): return live_bundle(t,peers)
if load:
    st.session_state.pop('research',None)
    try:
        with st.spinner('Loading data…'):
            bundle=(synthetic_company(),synthetic_peers()) if mode.startswith('Offline') else get_live(ticker,tuple(ps.split(',')))
        st.session_state['research']=(mode,bundle)
    except Exception as exc: st.error(f'Unable to load data: {exc}. Check ticker, financial rows, and network. No synthetic substitution.'); st.stop()
if 'research' not in st.session_state and mode.startswith('Offline'):
    st.session_state['research']=(mode,(synthetic_company(),synthetic_peers()))
if 'research' not in st.session_state or st.session_state['research'][0]!=mode:
    st.info('Load the selected universe to begin.'); st.stop()
c,p=st.session_state['research'][1]
a=Assumptions(rf,erp,tax,kd,tuple(g1-fade*i for i in range(5)),term,sources)
try: r=analyse(c,p,a)
except Exception as exc: st.error(str(exc)); st.stop()
d=r['dcf']; st.subheader(c['name']); st.caption(f"{c['ticker']} | {c['currency']} | Price date {c['price_date']} | Financials {c['fiscal_date']}")
if c['mode']=='synthetic': st.warning('DEMONSTRATION ONLY — all company and peer figures are fictional.')
else: st.warning('Live inputs are unverified. Confirm annual statements, peer suitability, price dates and assumption sources. FCFF is a US-GAAP proxy.')
if d['tv_share_of_ev']>.75: st.warning('Terminal value exceeds 75% of enterprise value; results are highly assumption-sensitive.')
metrics=st.columns(5)
for col,(label,value) in zip(metrics,[('Reference price',f"{c['price']:,.2f}"),('DCF value',f"{d['value_per_share']:,.2f}"),('DCF price difference',f"{d['value_per_share']/c['price']-1:+.1%}"),('WACC',f"{r['wacc']:.2%}"),('Terminal value / EV',f"{d['tv_share_of_ev']:.1%}")]): col.metric(label,value)
with plt.style.context('dark_background'):
    fig,ff=charts(c,r)
    for f in (fig,ff):
        f.set_facecolor('#111e30')
        for ax in f.axes:
            ax.set_facecolor('#111e30')
            for spine in ax.spines.values(): spine.set_color('#25354a')
    for line in ff.axes[0].lines:
        if line.get_label() == 'Reference price': line.set_color('#D4B37A')
summary,valuation,relative,inputs=st.tabs(['Market overview','DCF & sensitivity','Peer valuation','Inputs & export'])
with summary:
    st.pyplot(fig); st.pyplot(ff); st.subheader('Key ratios'); st.dataframe(r['ratios'].to_frame('Value').style.format('{:,.4g}'),use_container_width=True)
with valuation:
    st.subheader('Five-year FCFF forecast'); st.dataframe(r['forecasts'].style.format({'FCFF growth':'{:.2%}','FCFF':'{:,.0f}','PV of FCFF':'{:,.0f}','Discount factor':'{:.4f}'}),use_container_width=True)
    s=r['sens'].copy(); s.index=[f'{x:.2%}' for x in s.index]; s.columns=[f'{x:.2%}' for x in s.columns]
    st.subheader('Sensitivity | WACC × terminal growth'); st.dataframe(s.style.format('{:,.2f}',na_rep='Invalid').background_gradient(cmap='RdYlGn',axis=None),use_container_width=True)
    st.subheader('Scenarios'); st.bar_chart(r['scenarios']); st.metric('Reverse DCF | constant five-year FCFF growth',f"{r['reverse']:.2%}" if np.isfinite(r['reverse']) else 'No bounded solution')
    st.caption('Reverse DCF holds WACC and terminal growth constant; not a growth forecast.')
with relative:
    st.dataframe(r['comps'].style.format('{:,.2f}',na_rep='NM'),use_container_width=True); st.dataframe(r['implied'].to_frame('Implied value / share').style.format('{:,.2f}',na_rep='NM'),use_container_width=True); st.caption('Median of valid positive-denominator multiples; peers may use different fiscal year ends.'); st.dataframe(p,use_container_width=True)
with inputs:
    st.markdown(tear_sheet(c,r,a)); st.download_button('Download Excel research report',excel(c,p,r,a),file_name=f"{c['ticker']}_research.xlsx",mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'); st.download_button('Download research tear sheet',tear_sheet(c,r,a),file_name=f"{c['ticker']}_summary.md")
plt.close(fig); plt.close(ff)
