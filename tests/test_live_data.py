"""Network-free tests of the Yahoo adapter, using in-memory API responses only."""
import sys
from types import SimpleNamespace
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
import pytest
from data import fetch_live,live_bundle,currency_unit,fx_rate
from valuation import analyse,Assumptions
from reports import tear_sheet

DATE=pd.Timestamp('2025-03-31')
def frame(values): return pd.DataFrame({DATE:values})
class Ticker:
    def __init__(self,symbol):
        self.symbol=symbol
        currency, reporting, price= {'AAA.NS':('INR','INR',100),'BBB':('USD','USD',20),'CCC.L':('GBp','GBP',2000),'DDD.L':('GBp','USD',2000)}.get(symbol,('EUR','EUR',20))
        self.info=dict(currency=currency,financialCurrency=reporting,quoteType='EQUITY',sharesOutstanding=100,beta=1.1,longName=symbol)
        self.price=price
        self.income_stmt=frame({'Total Revenue':10000,'EBITDA':3000,'Operating Income':2500,'Net Income':1800})
        self.balance_sheet=frame({'Total Debt':2000,'Cash And Cash Equivalents':500,'Stockholders Equity':5000})
        self.cashflow=frame({'Depreciation And Amortization':500,'Capital Expenditure':-400,'Change In Working Capital':-200})
        self.news=[]
    def history(self,**kwargs):
        if self.symbol=='BAD': raise ValueError('Data unavailable')
        p=.8 if self.symbol=='USDGBP=X' else self.price
        return pd.DataFrame({'Close':[p,p],'Adj Close':[p,p]},index=pd.to_datetime(['2025-12-01','2025-12-02']))
@pytest.fixture(autouse=True)
def yahoo(monkeypatch): monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Ticker))
@pytest.mark.parametrize('ticker,currency,expected',[('AAA.NS','INR',100),('BBB','USD',20),('CCC.L','GBP',20)])
def test_listing_currency(ticker,currency,expected):
    c=fetch_live(ticker); assert c['currency']==currency; assert c['price']==expected; assert c['hist'].iloc[-1]==expected; assert c['fx_rate']==1

def test_fx_translation():
    c=fetch_live('DDD.L'); assert c['currency']=='GBP'; assert c['reporting_currency']=='USD'; assert c['price']==20; assert c['revenue']==8000; assert c['debt']==1600; assert c['fx_rate']==.8

def test_currency_validation():
    with pytest.raises(ValueError): currency_unit(None)

def test_cross_market_peers_and_missing_peer():
    c,p=live_bundle('AAA.NS',['BBB','CCC.L','BAD']); assert list(p.currency)==['USD','GBP']; assert 'BAD' in c['peer_issues']; r=analyse(c,p,Assumptions()); assert r['fcf0']==pytest.approx(2500*.79+500-400-200); assert r['implied'].notna().all(); assert 'INR' in tear_sheet(c,r,Assumptions())

def test_no_peer_no_fabrication():
    c,p=live_bundle('AAA.NS',[]); r=analyse(c,p,Assumptions()); assert p.empty; assert r['implied'].isna().all()

def test_no_target_fallback():
    with pytest.raises(ValueError): live_bundle('BAD',[])

def test_live_report_currency():
    from reports import excel
    from openpyxl import load_workbook
    from io import BytesIO
    c,p=live_bundle('AAA.NS',['BBB','CCC.L']); a=Assumptions(); r=analyse(c,p,a)
    wb=load_workbook(BytesIO(excel(c,p,r,a)),data_only=True)
    assert ('Currency','INR') in list(wb['DCF'].values)
    assert 'INR' in wb['Implied prices']['B1'].value
    assert 'currency' in [cell.value for cell in wb['Peer multiples'][1]]
