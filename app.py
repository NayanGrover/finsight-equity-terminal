import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from data import live_bundle, PRESETS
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
    st.caption('LIVE SOURCE / YAHOO FINANCE')
    preset=st.selectbox('Research universe',list(PRESETS))
    default_ticker,default_peers=PRESETS[preset]
    with st.form('universe'):
        ticker=st.text_input('Yahoo Finance ticker',default_ticker,key='ticker_'+preset,placeholder='e.g. ASIANPAINT.NS').strip().upper()
        ps=st.text_input('Peer tickers (up to 6, optional)',default_peers,key='peers_'+preset)
        load=st.form_submit_button('Load research universe',use_container_width=True)
    st.divider(); st.header('Valuation assumptions')
    st.caption('Illustrative assumptions only; edit for the listing currency and company.')
    india=preset.startswith('Indian')
    rf=st.number_input('Risk-free rate (%)',0.,20.,6.5 if india else 4.3,.1,key='rf_'+preset)/100
    erp=st.number_input('Equity risk premium (%)',0.,20.,5.,.1)/100
    kd=st.number_input('Pre-tax cost of debt (%)',0.,30.,8.0 if india else 5.5,.1,key='kd_'+preset)/100
    tax=st.number_input('Tax rate (%)',0.,60.,25.0 if india else 21.,.5,key='tax_'+preset)/100
    term=st.number_input('Terminal growth (%)',-5.,10.,4.0 if india else 2.5,.25,key='term_'+preset)/100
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
            bundle=get_live(ticker,tuple(ps.split(',')))
        st.session_state['research']=(preset,bundle)
    except Exception as exc: st.error(f'Unable to load data: {exc}. Check ticker, financial rows, and network. No substitute data used.'); st.stop()
if 'research' not in st.session_state or st.session_state['research'][0]!=preset:
    st.markdown('### Global equity research, powered by actual market data')
    st.write('Select a listed company and load the research universe. FinSight retrieves historical prices and annual financial statements directly through Yahoo Finance. No invented company data are displayed.')
    cols=st.columns(3)
    for col, title, desc in zip(cols,['01 / Market intelligence','02 / Intrinsic valuation','03 / Relative valuation'],['Five-year prices and financial ratios','DCF, scenarios and sensitivity','Peer multiples and Excel research export']):
        with col: st.subheader(title); st.write(desc)
    st.info('Choose a preset or enter a Yahoo ticker in the sidebar, then select Load research universe.'); st.stop()
c,p=st.session_state['research'][1]
a=Assumptions(rf,erp,tax,kd,tuple(g1-fade*i for i in range(5)),term,sources)
try: r=analyse(c,p,a)
except Exception as exc: st.error(str(exc)); st.stop()
d=r['dcf']; st.subheader(c['name']); st.caption(f"{c['ticker']} | {c['currency']} | Price date {c['price_date']} | Financials {c['fiscal_date']}")
st.caption(f"Yahoo Finance | Trading currency: {c['quote_currency']} · Reporting currency: {c['reporting_currency']} · Model currency: {c['currency']}")
if c['reporting_currency']!=c['currency']: st.info(f"Financial statements translated using Yahoo FX {c['fx_rate']:.6g} ({c['fx_date']}; {c['fx_source']}). Translation uses valuation-date spot, not historical average rates.")
if c.get('peer_issues'): st.warning('Unavailable peers excluded: '+c['peer_issues'])
if len(p)<2: st.warning('Fewer than two peers loaded. Comparable valuation may be unavailable.')
st.caption('Data cached for up to one hour. Latest available daily close, not a streaming quote. Annual financial inputs and analyst assumptions should be checked against company filings.')
if d['tv_share_of_ev']>.75: st.warning('Terminal value exceeds 75% of enterprise value; results are highly assumption-sensitive.')
symbol={'INR':'₹','USD':'$','GBP':'£','EUR':'€','JPY':'¥','CNY':'CN¥','HKD':'HK$','CAD':'C$','AUD':'A$'}.get(c['currency'],c['currency']+' ')
metrics=st.columns(5)
for col,(label,value) in zip(metrics,[('Reference price',f"{symbol}{c['price']:,.2f}"),('DCF value',f"{symbol}{d['value_per_share']:,.2f}"),('DCF price difference',f"{d['value_per_share']/c['price']-1:+.1%}"),('WACC',f"{r['wacc']:.2%}"),('Terminal value / EV',f"{d['tv_share_of_ev']:.1%}")]): col.metric(label,value)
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
    st.pyplot(fig); st.pyplot(ff); st.subheader('Key ratios | monetary values in '+c['currency']); st.dataframe(r['ratios'].to_frame('Value').style.format('{:,.4g}'),use_container_width=True)
with valuation:
    st.subheader('Five-year FCFF forecast | '+c['currency']); st.dataframe(r['forecasts'].style.format({'FCFF growth':'{:.2%}','FCFF':'{:,.0f}','PV of FCFF':'{:,.0f}','Discount factor':'{:.4f}'}),use_container_width=True)
    s=r['sens'].copy(); s.index=[f'{x:.2%}' for x in s.index]; s.columns=[f'{x:.2%}' for x in s.columns]
    st.subheader('Sensitivity | WACC × terminal growth · '+c['currency']+' / share'); st.dataframe(s.style.format('{:,.2f}',na_rep='Invalid').background_gradient(cmap='RdYlGn',axis=None),use_container_width=True)
    st.subheader('Scenarios | '+c['currency']+' / share'); st.bar_chart(r['scenarios']); st.metric('Reverse DCF | constant five-year FCFF growth',f"{r['reverse']:.2%}" if np.isfinite(r['reverse']) else 'No bounded solution')
    st.caption('Reverse DCF holds WACC and terminal growth constant; not a growth forecast.')
with relative:
    st.dataframe(r['comps'].join(p[['currency']]).style.format({k:'{:,.2f}' for k in r['comps'].columns},na_rep='NM'),use_container_width=True); st.dataframe(r['implied'].to_frame('Implied value / share ('+c['currency']+')').style.format('{:,.2f}',na_rep='NM'),use_container_width=True); st.caption('Median of at least two valid positive-denominator multiples. Peer market caps and EVs are in each peer’s own currency; multiples are dimensionless. Peer selection and fiscal dates require review.'); st.dataframe(p,use_container_width=True)
with inputs:
    st.markdown(tear_sheet(c,r,a)); st.download_button('Download Excel research report',excel(c,p,r,a),file_name=f"{c['ticker']}_research.xlsx",mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'); st.download_button('Download research tear sheet',tear_sheet(c,r,a),file_name=f"{c['ticker']}_summary.md")
plt.close(fig); plt.close(ff)
