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

class MissingCurrencyTicker(Ticker):
    def __init__(self,symbol):
        super().__init__(symbol)
        self.quote=self.info.pop('currency'); self.reporting=self.info.pop('financialCurrency')
        self._data=SimpleNamespace(get_raw_json=self.raw)
    def get_history_metadata(self): return {'currency':self.quote}
    def raw(self,url,params,timeout):
        return {'timeseries':{'result':[{k:[{'asOfDate':str(DATE.date()),'currencyCode':self.reporting,'reportedValue':{'raw':123}}]} for k in params['type'].split(',')]}}

@pytest.mark.parametrize('ticker,currency,reporting,price',[('AAA.NS','INR','INR',100),('BBB','USD','USD',20),('DDD.L','GBP','USD',20)])
def test_missing_both_currency_fields(monkeypatch,ticker,currency,reporting,price):
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=MissingCurrencyTicker))
    c=fetch_live(ticker); assert c['currency']==currency and c['reporting_currency']==reporting and c['price']==price
    assert 'price-history' in c['quote_currency_source'] and 'currencyCode' in c['reporting_currency_source']
    if ticker=='DDD.L': assert c['revenue']==8000

def test_missing_reporting_still_fails_closed(monkeypatch):
    class Missing(MissingCurrencyTicker):
        def raw(self,*args,**kwargs): return {}
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Missing))
    with pytest.raises(ValueError,match='financial reporting currency unavailable'): fetch_live('AAA.NS')

def test_conflicting_reporting_currency(monkeypatch):
    class Mixed(MissingCurrencyTicker):
        def raw(self,*args,**kwargs):
            result=super().raw(*args,**kwargs); result['timeseries']['result'][0]['annualTotalRevenue'][0]['currencyCode']='USD'; return result
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Mixed))
    with pytest.raises(ValueError,match='conflicting currencies'): fetch_live('AAA.NS')

def test_fast_info_fallback(monkeypatch):
    class Fast(MissingCurrencyTicker):
        def get_history_metadata(self): raise RuntimeError('Unavailable')
        @property
        def fast_info(self): return {'currency':self.quote}
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Fast))
    assert fetch_live('AAA.NS')['quote_currency_source']=='Yahoo fast_info'

def test_historical_shares_fallback(monkeypatch):
    class Shares(MissingCurrencyTicker):
        def __init__(self,symbol): super().__init__(symbol); self.info.pop('sharesOutstanding')
        def get_shares_full(self,**kwargs): return pd.Series([90,100,999],index=pd.to_datetime(['2025-11-01','2025-12-01','2025-12-03']))
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Shares))
    c=fetch_live('AAA.NS'); assert c['shares']==100 and 'historical shares' in c['shares_source']

def test_calculated_beta_fallback(monkeypatch):
    import numpy as np
    class MissingBeta(MissingCurrencyTicker):
        def __init__(self,symbol): super().__init__(symbol); self.info.pop('beta',None)
        def history(self,**kwargs):
            dates=pd.date_range('2023-01-06',periods=145,freq='W-FRI'); r=np.sin(np.arange(len(dates)))*.02+.001
            p=100*np.cumprod(1+r*(1 if self.symbol=='^NSEI' else 1.5)); return pd.DataFrame({'Close':p,'Adj Close':p},index=dates)
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=MissingBeta))
    c=fetch_live('AAA.NS'); assert c['beta']==pytest.approx(1.5); assert '^NSEI' in c['beta_source']

class FilingTicker(MissingCurrencyTicker):
    def __init__(self,symbol):
        super().__init__(symbol)
        from data import _NSE_FILINGS
        self.quote='INR'
        _,revenue,assets,_=_NSE_FILINGS[(symbol,'2026-03-31')]
        date=pd.Timestamp('2026-03-31')
        self.income_stmt.columns=[date]; self.balance_sheet.columns=[date]; self.cashflow.columns=[date]
        self.income_stmt.loc['Total Revenue',date]=revenue*100000
        self.balance_sheet.loc['Total Assets',date]=assets*100000
    def raw(self,*args,**kwargs): return {}
    def history(self,**kwargs):
        return pd.DataFrame({'Close':[2500,2510],'Adj Close':[2500,2510]},index=pd.to_datetime(['2026-12-01','2026-12-02']))

@pytest.mark.parametrize('ticker',['ASIANPAINT.NS','BERGEPAINT.NS','INDIGOPNTS.NS','KANSAINER.NS','MARUTI.NS'])
def test_audited_filing_currency_fallback(monkeypatch,ticker):
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=FilingTicker))
    c=fetch_live(ticker); assert c['currency']==c['reporting_currency']=='INR'
    assert c['fx_rate']==1 and 'nsearchives.nseindia.com' in c['reporting_currency_source']
    assert c['revenue']==FilingTicker(ticker).income_stmt.loc['Total Revenue'].iloc[0]

@pytest.mark.parametrize('field,scale',[('revenue',.01),('assets',100000)])
def test_filing_mismatch_rejected(monkeypatch,field,scale):
    class Mismatch(FilingTicker):
        def __init__(self,symbol):
            super().__init__(symbol)
            df,key=(self.income_stmt,'Total Revenue') if field=='revenue' else (self.balance_sheet,'Total Assets')
            df.loc[key]*=scale
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Mismatch))
    with pytest.raises(ValueError,match='does not reconcile'): fetch_live('ASIANPAINT.NS')

def test_filing_fallback_not_applied_to_other_period(monkeypatch):
    class OtherPeriod(FilingTicker):
        def __init__(self,symbol):
            super().__init__(symbol)
            for df in (self.income_stmt,self.balance_sheet,self.cashflow): df.columns=[pd.Timestamp('2025-03-31')]
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=OtherPeriod))
    with pytest.raises(ValueError,match='financial reporting currency unavailable'): fetch_live('ASIANPAINT.NS')

def test_filing_partial_yahoo_conflict(monkeypatch):
    class Conflict(FilingTicker):
        def raw(self,*args,**kwargs): return {'timeseries':{'result':[{'annualTotalRevenue':[{'asOfDate':'2026-03-31','currencyCode':'USD','reportedValue':{'raw':123}}]}]}}
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Conflict))
    with pytest.raises(ValueError,match='conflicts with audited NSE filing'): fetch_live('ASIANPAINT.NS')

def test_fast_info_shares(monkeypatch):
    class FastShares(Ticker):
        def __init__(self,symbol): super().__init__(symbol); self.info.pop('sharesOutstanding')
        @property
        def fast_info(self): return {'shares':100}
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=FastShares))
    assert fetch_live('AAA.NS')['shares_source']=='Yahoo fast_info shares'
