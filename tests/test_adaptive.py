import json,sys,subprocess,shutil
from pathlib import Path
from io import BytesIO
from types import SimpleNamespace
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
import adaptive,server,data
from test_live_data import Ticker,DATE

RISK_HTML='''<p>Last updated: January 5, 2026</p><table><tr><td>Country</td><td>Moody's rating</td><td>Adj. Default Spread</td><td>Country Risk Premium</td><td>Equity Risk Premium</td><td>Corporate Tax Rate</td></tr><tr><td>United States</td><td>Aa1</td><td>0.23%</td><td>0.36%</td><td>4.59%</td><td>25.00%</td></tr><tr><td>India</td><td>Baa3</td><td>1.87%</td><td>2.85%</td><td>7.08%</td><td>25.17%</td></tr><tr><td>United Kingdom</td><td>Aa3</td><td>0.51%</td><td>0.78%</td><td>5.01%</td><td>25.00%</td></tr></table>'''

def setup_macro(monkeypatch):
    monkeypatch.setattr(adaptive,'risk_table',lambda d:adaptive.parse_risk(RISK_HTML))
    monkeypatch.setattr(adaptive,'us_yield',lambda d:(4.25,'2025-12-02'))
    def macro(ind,code,day):
        return ({'PCPIPCH':{'USA':2.2,'IND':4.1,'GBR':2.0},'NGDP_RPCH':{'USA':1.9,'IND':6.1,'GBR':1.4}}[ind][code],'2028,2029,2030')
    monkeypatch.setattr(adaptive,'imf_series',macro)

def company(country='India',currency='INR',industry='Specialty Chemicals',growth=10,interest=6):
    return {'country':country,'currency':currency,'reporting_currency':currency,'industry':industry,'price_date':'2025-12-02','fiscal_date':'2025-03-31','revenue_growth_pct':growth,'revenue_growth_source':'Annual revenue 2022–2025','interest_cost_pct':interest,'interest_cost_source':'Reported interest / avg debt','debt':1000,'effective_tax_pct':23}

def test_country_table():
    t,d=adaptive.parse_risk(RISK_HTML); assert t['IND']['erp']==7.08 and t['USA']['spread']==.23 and d=='January 5, 2026'

def test_economy_company_peer_inputs(monkeypatch):
    setup_macro(monkeypatch); c=company(); peers=pd.DataFrame([dict(c,revenue_growth_pct=6),dict(c,revenue_growth_pct=14),dict(c,industry='Automobiles',revenue_growth_pct=40)],index=['P1','P2','P3']); a=adaptive.derive(c,peers,'2026-12-14'); v=a['values']; assert v['growth']==10 and v['kd']==6 and v['erp']==7.08; assert a['context']['matched_peers']=='P1, P2'; assert v['rf']>4.02; assert v['term']==pytest.approx((1.041*1.0305-1)*100,abs=.0001); assert v['growth']-4*v['fade']==pytest.approx(v['term'],abs=.0003)
    b=adaptive.derive(company('United Kingdom','GBP','Oil & Gas',4,8),pd.DataFrame(),'2026-12-14')['values']; assert b['erp']!=v['erp'] and b['rf']!=v['rf'] and b['term']!=v['term'] and b['growth']==4 and b['kd']==8

def test_no_made_up_fallback(monkeypatch):
    monkeypatch.setattr(adaptive,'risk_table',lambda *a:None); monkeypatch.setattr(adaptive,'imf_series',lambda *a:None)
    a=adaptive.derive({},pd.DataFrame(),'2026-12-14'); assert all(v is None for v in a['values'].values())

def test_negative_fade_and_cross_currency(monkeypatch):
    setup_macro(monkeypatch); a=adaptive.derive(company(growth=-2),pd.DataFrame(),'2026-12-14'); assert a['values']['fade']<0
    b=adaptive.derive(dict(company(),reporting_currency='USD'),pd.DataFrame(),'2026-12-14'); assert b['values']['growth'] is None and b['values']['fade'] is None

def test_historical_statement_extraction(monkeypatch):
    class Extended(Ticker):
        def __init__(self,symbol):
            super().__init__(symbol); self.info.update(country='India',industry='Specialty Chemicals'); prev=DATE-pd.DateOffset(years=1); self.income_stmt.loc['Interest Expense']=120; self.income_stmt.loc['Pretax Income']=2400; self.income_stmt.loc['Tax Provision']=600; self.income_stmt[prev]=self.income_stmt[DATE]; self.income_stmt.loc['Total Revenue',prev]=8000; self.balance_sheet[prev]=self.balance_sheet[DATE]; self.balance_sheet.loc['Total Debt',prev]=1000
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Extended)); c=data.fetch_live('AAA.NS'); assert c['revenue_growth_pct']==pytest.approx(25); assert c['effective_tax_pct']==25; assert c['interest_cost_pct']==8; assert c['country']=='India'

def test_partial_export_and_browser(monkeypatch):
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Ticker)); server.cache.clear(); cl=TestClient(server.app)
    r=cl.post('/api/research',json={'ticker':'AAA.NS'}); assert r.status_code==200,r.text; c=r.json(); assert c['adaptive']['values']['rf'] is None
    r=cl.post('/api/report',json={'snapshot':c['snapshot'],**c['adaptive']['values']}); assert r.status_code==200,r.text; wb=load_workbook(BytesIO(r.content),data_only=True); assert 'Assumption audit' in wb.sheetnames; assert dict(wb['DCF'].values)['value_per_share'] is None; assert dict(wb['Ratios'].values)['P/E']>0
    if shutil.which('node'):
        p=Path(__file__).resolve().parents[1]/'docs'/'engine.js'; js=f"const e=require({json.dumps(str(p))});const c=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(e.analyse(c,c.adaptive.values)))"; b=json.loads(subprocess.check_output(['node','-e',js],input=json.dumps(c).encode())); assert b['base'] is None and b['ratios']['P/E']>0

def test_automatic_peer_discovery(monkeypatch):
    class Extended(Ticker):
        def __init__(self,symbol):
            super().__init__(symbol); self.info.update(country='India',industry='Specialty Chemicals',industryKey='specialty-chemicals',currency='INR',financialCurrency='INR'); prev=DATE-pd.DateOffset(years=1); self.income_stmt[prev]=self.income_stmt[DATE]; self.income_stmt.loc['Total Revenue',prev]=8000
    def industry(key,region):
        assert key=='specialty-chemicals' and region=='IN'
        return SimpleNamespace(top_companies=pd.DataFrame(index=['AAA.NS','BBB.NS','CCC.NS','OTHER.L']))
    # A nonempty table requires at least one data column.
    def industry(key,region):
        assert key=='specialty-chemicals' and region=='IN'
        return SimpleNamespace(top_companies=pd.DataFrame({'name':['A','B','C','D']},index=['AAA.NS','BBB.NS','CCC.NS','OTHER.L']))
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Extended,Industry=industry)); c,p=data.live_bundle('AAA.NS',[]); assert list(p.index)==['BBB.NS','CCC.NS']; assert 'Yahoo industry suggestions' in c['peer_selection']; assert p.revenue_growth_pct.notna().all()
