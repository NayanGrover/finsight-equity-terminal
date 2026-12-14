"""Create portable charts, a tear sheet, and an Excel analysis snapshot."""
from io import BytesIO
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

DISCLAIMER='Educational, not investment advice. Model outputs are not recommendations.'

def charts(c,r):
    h=c['hist']; fig,ax=plt.subplots(figsize=(10,4)); ax.plot(h,label='Adjusted close',lw=1.2); ax.plot(h.rolling(50).mean(),label='SMA 50'); ax.plot(h.rolling(200).mean(),label='SMA 200'); ax.set(title=c['name']+' | Historical adjusted prices',ylabel=c['currency']); ax.grid(alpha=.15); ax.legend(); fig.tight_layout()
    ff,b=plt.subplots(figsize=(9,3.4)); ranges=[('DCF sensitivity',r['sens'].min().min(),r['sens'].max().max()),('Peer medians',r['implied'].min(),r['implied'].max()),('DCF scenarios',r['scenarios'].min(),r['scenarios'].max())];
    for i,(name,lo,hi) in enumerate(ranges):
        if np.isfinite([lo,hi]).all(): b.barh(i,max(hi-lo,0),left=lo,height=.45); b.scatter([lo,hi],[i,i],s=15)
    b.set_yticks(range(len(ranges)),[x[0] for x in ranges]); b.axvline(c['price'],ls='--',color='black',label='Reference price'); b.set_xlabel(c['currency']+' per share'); b.legend(); ff.tight_layout(); return fig,ff

def tear_sheet(c,r,a):
    d=r['dcf']; im=r['implied']; lines=[f"# {c['name']} | Equity research summary",f"**Data mode:** {c['mode'].upper()} | Price date: {c['price_date']} | Financial period: {c['fiscal_date']} | Currency: {c['currency']}",f"- Reference price: {c['currency']} {c['price']:.2f}; model DCF: {c['currency']} {d['value_per_share']:.2f}; difference: {d['value_per_share']/c['price']-1:+.1%}.",f"- WACC: {r['wacc']:.2%}; terminal growth: {a.terminal:.2%}; PV of terminal value / EV: {d['tv_share_of_ev']:.1%}.",f"- Peer median method range: {c['currency']} {im.min():.2f}–{im.max():.2f} (unavailable multiples excluded)." if im.notna().any() else '- Peer valuation unavailable: fewer than two valid peers per method.',f"- Bear/base/bull DCF: "+' / '.join(f'{v:.2f}' for v in r['scenarios']),f"- Reverse DCF constant five-year growth: {r['reverse']:.2%}" if np.isfinite(r['reverse']) else '- Reverse DCF: no solution in search bounds.',f"- Base FCFF: {r['fcf0']:,.0f}; P/E: {r['ratios']['P/E']:.2f}; EV/EBITDA: {r['ratios']['EV/EBITDA']:.2f}; EBITDA margin: {r['ratios']['EBITDA margin']:.2%}.",f"- Data source: {c['source']}",f"- Assumptions: {a.source}", f"- Reporting currency: {c.get('reporting_currency',c['currency'])}; FX rate: {c.get('fx_rate') if c.get('fx_rate') is not None else 'Unavailable'}; FX date: {c.get('fx_date','N/A')}; source: {c.get('fx_source','N/A')}.", f"- Excluded peers: {c.get('peer_issues') or 'None'}",'- FCFF: EBIT after tax + D&A - capex + cash-flow working-capital contribution (proxy; review annual-report definitions and normalize one-offs).','- Amounts are in major listing-currency units. Peer multiples use each peer’s own currency; at least two valid multiples required.','- Peer choice, growth and market inputs require analyst verification.','- Terminal-value concentration and annual statement timing can materially affect results.','## Headlines (not independently verified)']+([f'- {n}' for n in c['news']] or ['- No headlines available.'])+[DISCLAIMER]
    return '\n\n'.join(lines)

def excel(c,peers,r,a):
    buf=BytesIO(); meta={k:(json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v) for k,v in c.items() if k not in ('hist','news','adaptive')}; meta.update({'risk_free':a.rf,'equity_risk_premium':a.erp,'tax':a.tax,'cost_of_debt':a.kd,'terminal_growth':a.terminal,'assumption_sources':a.source,'Disclaimer':DISCLAIMER,'FCFF method':'EBIT*(1-tax) + D&A - capex + cash-flow working-capital contribution','Reverse DCF constant growth':r['reverse'],'WACC':r['wacc'],'Cost of equity':r['ke']}); summary={k:v for k,v in r['dcf'].items() if np.isscalar(v)}; summary['DCF availability']=r.get('dcf_issue') or 'Available'; summary['Currency']=c['currency']; summary['Reference price']=c['price']; summary['Base FCFF']=r['fcf0']; summary['DCF price difference']=summary['value_per_share']/c['price']-1
    sens=r['sens'].copy(); sens.index=[f'{x:.2%}' for x in sens.index]; sens.columns=[f'{x:.2%}' for x in sens.columns]
    hist=c['hist'].copy(); hist.index=pd.to_datetime(hist.index).tz_localize(None); hist=pd.DataFrame({'Adjusted close':hist,'SMA 50':hist.rolling(50).mean(),'SMA 200':hist.rolling(200).mean()})
    auto=c.get('adaptive',{}); automatic=auto.get('values',{}); source=auto.get('sources',{}); actual={'rf':a.rf*100,'erp':a.erp*100,'kd':a.kd*100,'tax':a.tax*100,'term':a.terminal*100,'growth':a.growth[0]*100,'fade':(a.growth[0]-a.growth[1])*100};
    audit=pd.DataFrame([{'Assumption':k,'Automatic estimate (%)':automatic.get(k),'Applied (%)':v,'Mode':'Unavailable' if not np.isfinite(v) else 'Automatic' if automatic.get(k) is not None and abs(v-automatic[k])<1e-6 else 'Analyst override','Automatic basis':source.get(k,'Not available')} for k,v in actual.items()]).set_index('Assumption')
    with pd.ExcelWriter(buf,engine='openpyxl') as wr:
        for name,df in [('Inputs',pd.Series(meta,name='Value').to_frame()),('Assumption audit',audit),('Macro context',pd.Series(auto.get('context',{}),name='Value',dtype=object).to_frame()),('DCF',pd.Series(summary,name='Value').to_frame()),('Forecast',r['forecasts']),('Sensitivity',sens),('Peer inputs',peers),('Peer multiples',r['comps'].join(peers[['currency']]) if 'currency' in peers else r['comps']),('Implied prices',r['implied'].to_frame('Value per share ('+c['currency']+')')),('Scenarios',r['scenarios'].to_frame('Value per share ('+c['currency']+')')),('Ratios',r['ratios'].to_frame('Value')),('History',hist)]:
            df.to_excel(wr,sheet_name=name)
            ws=wr.sheets[name]; ws.freeze_panes='B2'; ws.auto_filter.ref=ws.dimensions
            for cell in ws[1]: cell.font=Font(color='FFFFFF',bold=True); cell.fill=PatternFill('solid',fgColor='17364D')
            for col in ws.columns:
                width=min(55,max(15,max(len(str(x.value or '')) for x in col)+2)); ws.column_dimensions[get_column_letter(col[0].column)].width=width
                for cell in col[1:]:
                    if isinstance(cell.value,(int,float)): cell.number_format='#,##0.00;[Red](#,##0.00);–'
                    if isinstance(cell.value,str): cell.alignment=Alignment(wrap_text=True,vertical='top')
            if name=='Inputs':
                for rr in range(2,ws.max_row+1):
                    if ws.cell(rr,1).value in ('risk_free','equity_risk_premium','tax','cost_of_debt','terminal_growth','Reverse DCF constant growth','WACC','Cost of equity'): ws.cell(rr,2).number_format='0.00%'
                    if isinstance(ws.cell(rr,2).value,str) and len(ws.cell(rr,2).value)>50: ws.row_dimensions[rr].height=45
            if name=='Forecast':
                for cell in ws['B'][1:]: cell.number_format='0.00%'
                for cell in ws['D'][1:]: cell.number_format='0.0000'
            if name in ('DCF','Ratios'):
                for rr in range(2,ws.max_row+1):
                    if ws.cell(rr,1).value in ('tv_share_of_ev','DCF price difference','EBITDA margin','Net margin','ROE (ending equity)'): ws.cell(rr,2).number_format='0.00%'
    return buf.getvalue()
