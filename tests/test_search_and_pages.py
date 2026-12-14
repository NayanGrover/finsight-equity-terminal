import sys
from types import SimpleNamespace
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from test_live_data import Ticker,DATE
import server, company_search, data
from yahoo_pages import parse_statement

def setup_search(monkeypatch):
    calls=[]
    def search(q,**kwargs):
        calls.append(q)
        return SimpleNamespace(quotes=[{'symbol':'ASIANPAINT.NS','longname':'Asian Paints Limited','exchDisp':'NSE','quoteType':'EQUITY'},{'symbol':'ASIANPAINT.BO','shortname':'Asian Paints','exchDisp':'BSE','quoteType':'EQUITY'},{'symbol':'ASIANPAINT.NS','quoteType':'EQUITY'},{'symbol':'^NSEI','quoteType':'INDEX'}])
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Search=search))
    company_search._cache.clear()
    return calls

def test_name_search(monkeypatch):
    calls=setup_search(monkeypatch); c=TestClient(server.app)
    r=c.get('/api/search',params={'q':'Asian Paints'}); assert r.status_code==200
    assert [x['symbol'] for x in r.json()['results']]==['ASIANPAINT.NS','ASIANPAINT.BO']
    assert c.get('/api/search',params={'q':' asian  paints '}).status_code==200 and calls==['Asian Paints']
    assert c.get('/api/search',params={'q':'a'}).status_code==422

def test_search_failure(monkeypatch):
    def fail(*a,**k): raise RuntimeError('network')
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Search=fail)); company_search._cache.clear()
    assert TestClient(server.app).get('/api/search?q=Apple').status_code==502

def html(values,currency='INR',unit='thousands',dates=('3/31/2025','3/31/2024'),div=False):
    rows=[['Breakdown','TTM',*dates]]+[[k,'9999',str(v),'1'] for k,v in values.items()]
    if div:
        table=''.join('<div class="row">'+''.join(f'<div>{c}</div>' for c in row)+'</div>' for row in rows)
    else:
        table='<table>'+''.join('<tr>'+''.join(f'<td>{c}</td>' for c in row)+'</tr>' for row in rows)+'</table>'
    return f'<div>Currency in {currency}</div><div>All numbers in {unit}</div>'+table

@pytest.mark.parametrize('div',[False,True])
def test_parse_statement_units_annual_only(div):
    df,c=parse_statement(html({'Total Revenue':'1,234','Capital Expenditure':'(12)','Missing':'--'},div=div)); assert c=='INR'; assert df.loc['Total Revenue',DATE]==1234000; assert df.loc['Capital Expenditure',DATE]==-12000; assert pd.isna(df.loc['Missing',DATE]); assert len(df.columns)==2

def test_reject_unverified_units_and_quarterly():
    with pytest.raises(ValueError): parse_statement(html({'Total Revenue':123},unit='unknown'))
    with pytest.raises(ValueError): parse_statement(html({'Total Revenue':123},dates=('3/31/2025','12/31/2024')))

class MissingAll(Ticker):
    def __init__(self,symbol):
        super().__init__(symbol); self.info.pop('financialCurrency'); self.income_stmt=self.balance_sheet=self.cashflow=pd.DataFrame()
        self._data=SimpleNamespace(get=self.get,get_raw_json=lambda *a,**k:{})
    def get(self,url,timeout):
        group=url.split('/')[-2]; rows={'financials':{'Total Revenue':100,'EBITDA':30,'Operating Income':25,'Net Income':18},'balance-sheet':{'Total Debt':20,'Cash And Cash Equivalents':5,'Stockholders Equity':50},'cash-flow':{'Depreciation And Amortization':5,'Capital Expenditure':-4,'Change In Working Capital':-2}}[group]
        return SimpleNamespace(status_code=200,text=html(rows))

def test_generic_on_demand_fallback(monkeypatch):
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=MissingAll)); c=data.fetch_live('AAA.NS'); assert c['revenue']==100000 and c['debt']==20000 and c['wc_cash']==-2000 and c['reporting_currency']=='INR'; assert 'statement page' in c['field_sources']

def test_only_verified_group_survives(monkeypatch):
    class Partial(MissingAll):
        def get(self,url,timeout):
            if '/financials/' not in url: raise RuntimeError('Unavailable')
            return super().get(url,timeout)
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Partial)); c=data.fetch_live('AAA.NS',allow_partial=True); assert c['revenue']==100000 and c['debt'] is None and c['capex'] is None and c['data_warnings']

def test_conflicting_page_currencies(monkeypatch):
    class Mixed(MissingAll):
        def get(self,url,timeout):
            r=super().get(url,timeout)
            if '/cash-flow/' in url: r.text=r.text.replace('Currency in INR','Currency in USD')
            return r
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Mixed)); c=data.fetch_live('AAA.NS',allow_partial=True); assert c['revenue'] is None and 'conflicting currencies' in c['data_warnings']
