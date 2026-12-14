"""Yahoo adapter. Missing data fails explicitly; no live/synthetic mixing."""
import numpy as np
import pandas as pd

PEER_FIELDS=['price','shares','debt','cash','ebitda','net_income','revenue']
def synthetic_company(seed=7):
    rng=np.random.default_rng(seed); idx=pd.bdate_range(end='2026-12-04',periods=1260)
    h=pd.Series(100*np.exp(np.cumsum(rng.normal(.0004,.014,len(idx)))),index=idx,name='Adjusted close')
    return dict(ticker='SYNTH',name='SynthCo (fictional)',mode='synthetic',currency='USD',price=float(h.iloc[-1]),price_date=str(idx[-1].date()),fiscal_date='Fictional',shares=500e6,beta=1.1,debt=4e9,cash=3e9,revenue=20e9,ebitda=5e9,net_income=2.6e9,equity=14e9,fcf0=2.4e9,hist=h,news=[],source='Invented data from PDF guide; not real securities')

def synthetic_peers():
    return pd.DataFrame(dict(price=[80,120,60,95],shares=[400e6,300e6,700e6,350e6],debt=[3e9,2e9,6e9,1e9],cash=[2e9,1e9,2e9,2e9],ebitda=[4e9,3.5e9,7e9,3e9],net_income=[2.1e9,1.9e9,3e9,1.7e9],revenue=[16e9,12e9,30e9,11e9]),index=['PEER1','PEER2','PEER3','PEER4'])

def row(df,names,date):
    for n in names:
        if n in df.index and date in df.columns:
            v=df.loc[n,date]
            if np.isfinite(v): return float(v)
    raise ValueError('Missing statement item: '+ ' / '.join(names))

def fetch_live(ticker,full=True):
    import yfinance as yf
    t=yf.Ticker(ticker); info=t.info; inc=t.income_stmt; bs=t.balance_sheet
    dates=inc.columns.intersection(bs.columns)
    if full:
        cf=t.cashflow; dates=dates.intersection(cf.columns)
    if len(dates)==0: raise ValueError(f'{ticker}: no common annual statement date')
    date=max(dates); currency=info.get('currency'); reporting=info.get('financialCurrency')
    if not currency or currency!=reporting: raise ValueError(f'{ticker}: trading/reporting currency missing or mismatched ({currency}/{reporting})')
    h=t.history(period='5y' if full else '1mo',auto_adjust=False)
    if h.empty or 'Close' not in h: raise ValueError(f'{ticker}: price history unavailable')
    price=h.Close.dropna(); adjusted=h['Adj Close'].dropna() if 'Adj Close' in h else price
    if price.empty or adjusted.empty: raise ValueError(f'{ticker}: missing prices')
    shares=info.get('sharesOutstanding')
    if shares is None or not np.isfinite(shares) or shares<=0: raise ValueError(f'{ticker}: shares outstanding unavailable')
    c=dict(ticker=ticker,name=info.get('shortName',ticker),mode='live',currency=currency,price=float(price.iloc[-1]),price_date=str(price.index[-1].date()),fiscal_date=str(pd.Timestamp(date).date()),shares=float(shares),debt=row(bs,['Total Debt'],date),cash=row(bs,['Cash And Cash Equivalents'],date),revenue=row(inc,['Total Revenue'],date),ebitda=row(inc,['EBITDA','Normalized EBITDA'],date),net_income=row(inc,['Net Income'],date),source=f'https://finance.yahoo.com/quote/{ticker}/')
    if c['price']<=0 or c['debt']<0 or c['cash']<0 or c['revenue']<=0: raise ValueError(f'{ticker}: invalid fundamental or price input')
    if full:
        if currency!='USD' or info.get('country')!='United States': raise ValueError('Live target limited to US companies in USD: verify US GAAP interest classification before use.')
        if info.get('sector') in ('Financial Services','Financials'): raise ValueError('Financial companies require a different valuation model.')
        beta=info.get('beta');
        if beta is None or not np.isfinite(beta): raise ValueError('Beta unavailable; no default substituted')
        c.update(beta=float(beta),equity=row(bs,['Stockholders Equity','Common Stock Equity'],date),cfo=row(cf,['Operating Cash Flow','Cash Flow From Continuing Operating Activities'],date),capex=abs(row(cf,['Capital Expenditure'],date)),interest=abs(row(inc,['Interest Expense','Interest Expense Non Operating'],date)),hist=adjusted.rename('Adjusted close'),news=[])
        try:
            c['news']=[n.get('content',n).get('title','') for n in (t.news or [])[:5] if n.get('content',n).get('title')]
        except Exception: pass
    return c

def live_bundle(ticker,tickers):
    ticker=ticker.strip().upper(); tickers=[x.strip().upper() for x in tickers if x.strip()]
    if not 4<=len(tickers)<=6 or len(set(tickers))!=len(tickers) or ticker in tickers: raise ValueError('Supply 4–6 distinct peers, excluding the target.')
    c=fetch_live(ticker); records=[]
    for p in tickers:
        x=fetch_live(p,False)
        if x['currency']!=c['currency']: raise ValueError(f'{p}: currency mismatch')
        records.append(x)
    return c,pd.DataFrame(records).set_index('ticker')[PEER_FIELDS+['fiscal_date','price_date','source']]
