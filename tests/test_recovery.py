"""Regression coverage for schema migration and independently unavailable metrics."""
import sys, json, subprocess, shutil
from types import SimpleNamespace
from pathlib import Path
from io import BytesIO
import pandas as pd
import numpy as np
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from test_live_data import Ticker, FilingTicker, DATE
from data import fetch_live
from valuation import analyse, Assumptions
import server

class V2Revenue(FilingTicker):
    def __init__(self,symbol):
        super().__init__(symbol)
        self.rev=self.income_stmt.loc['Total Revenue'].iloc[0]
        self.income_stmt=self.income_stmt.drop('Total Revenue')
        self.income_stmt.loc['OperatingRevenue']=self.rev*.9
    def raw(self,url,params,timeout):
        assert 'EQ2CG_12M' in params['type']
        return {'timeseries':{'result':[{'meta':{'type':['EQ2CG_12M']},'EQ2CG_12M':[{'asOfDate':'2026-03-31','dataIdV2':'EQ2CG','restatedValue':{'raw':self.rev}}]}]}}

def setup(monkeypatch,cls):
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=cls)); server.cache.clear()
    return TestClient(server.app)

def test_asian_paints_v2_and_filing(monkeypatch):
    client=setup(monkeypatch,V2Revenue)
    r=client.post('/api/research',json={'ticker':'ASIANPAINT.NS'}); assert r.status_code==200,r.text
    c=r.json(); assert c['revenue']==3558354*100000 and c['currency']=='INR' and c['reporting_currency']=='INR'; assert 'EQ2CG_12M' in c['field_sources'] and not c['data_warnings']

@pytest.mark.parametrize('attr,key,field',[
 ('income_stmt','Total Revenue','revenue'),('income_stmt','EBITDA','ebitda'),('income_stmt','Net Income','net_income'),('income_stmt','Operating Income','ebit'),('balance_sheet','Total Debt','debt'),('balance_sheet','Cash And Cash Equivalents','cash'),('balance_sheet','Stockholders Equity','equity'),('cashflow','Depreciation And Amortization','da'),('cashflow','Capital Expenditure','capex'),('cashflow','Change In Working Capital','wc_cash')])
def test_every_missing_statement_item(monkeypatch,attr,key,field):
    class Missing(Ticker):
        def __init__(self,symbol):
            super().__init__(symbol)
            if symbol=='AAA.NS': setattr(self,attr,getattr(self,attr).drop(key))
    client=setup(monkeypatch,Missing)
    r=client.post('/api/research',json={'ticker':'AAA.NS','peers':['BBB','CCC.L']}); assert r.status_code==200,r.text
    c=r.json(); assert c[field] is None and c['history'] and field in c['data_warnings']
    report=client.post('/api/report',json=dict(snapshot=c['snapshot'],rf=4.3,erp=5,kd=5.5,tax=21,term=2.5,growth=8,fade=1)); assert report.status_code==200,report.text
    w=load_workbook(BytesIO(report.content),data_only=True); rows=dict(w['DCF'].values); assert rows['DCF availability']!='Available' if field in ('debt','cash','ebit','da','capex','wc_cash') else rows['DCF availability']=='Available'
    if field in ('debt','cash','ebit','da','capex','wc_cash'): assert rows['value_per_share'] is None
    if field=='revenue': assert rows['value_per_share']>0
    if shutil.which('node'):
        p=Path(__file__).resolve().parents[1]/'docs'/'engine.js'
        code=f"const e=require({json.dumps(str(p))});const c=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(e.analyse(c,e.defaults)))"
        js=json.loads(subprocess.check_output(['node','-e',code],input=json.dumps(c).encode())); assert (js['base'] is None)==(rows['value_per_share'] is None)

def test_raw_legacy_fallback_and_camelcase(monkeypatch):
    class Raw(Ticker):
        def __init__(self,symbol):
            super().__init__(symbol); self.income_stmt.index=[x.replace(' ','') for x in self.income_stmt.index]; self.cashflow=self.cashflow.drop('Capital Expenditure'); self._data=SimpleNamespace(get_raw_json=self.raw)
        def raw(self,url,params,timeout): return {'timeseries':{'result':[{'annualCapitalExpenditure':[{'asOfDate':'2025-03-31','currencyCode':'INR','reportedValue':{'raw':-400}}]}]}}
    setup(monkeypatch,Raw); c=fetch_live('AAA.NS'); assert c['capex']==400 and c['revenue']==10000 and 'annualCapitalExpenditure' in c['field_sources']

def test_missing_entire_statements(monkeypatch):
    class Missing(Ticker):
        def __init__(self,symbol):
            super().__init__(symbol); self.income_stmt=self.balance_sheet=self.cashflow=pd.DataFrame()
    c=setup(monkeypatch,Missing).post('/api/research',json={'ticker':'AAA.NS'}).json(); assert c['history'] and c['revenue'] is None and 'statements unavailable' in c['data_warnings']

@pytest.mark.parametrize('field',['sharesOutstanding','beta','financialCurrency'])
def test_missing_metadata(monkeypatch,field):
    class Missing(Ticker):
        def __init__(self,symbol): super().__init__(symbol); self.info.pop(field)
    client=setup(monkeypatch,Missing); r=client.post('/api/research',json={'ticker':'AAA.NS'}); assert r.status_code==200,r.text
    c=r.json(); assert c['price']>0 and c['data_warnings']
    if field=='financialCurrency': assert c['reporting_currency'] is None and c['revenue'] is None

def test_latest_period_no_mixing(monkeypatch):
    class Staggered(Ticker):
        def __init__(self,symbol):
            super().__init__(symbol); self.cashflow.columns=[DATE-pd.DateOffset(years=1)]
    c=setup(monkeypatch,Staggered).post('/api/research',json={'ticker':'AAA.NS'}).json(); assert c['fiscal_date']=='2025-03-31' and c['capex'] is None

def test_negative_fcff_keeps_data(monkeypatch):
    class Negative(Ticker):
        def __init__(self,symbol): super().__init__(symbol); self.cashflow.loc['Capital Expenditure']=-9000
    setup(monkeypatch,Negative); from data import live_bundle
    c,p=live_bundle('AAA.NS',['BBB','CCC.L']); r=analyse(c,p,Assumptions()); assert np.isnan(r['dcf']['value_per_share']) and r['implied'].notna().all()
