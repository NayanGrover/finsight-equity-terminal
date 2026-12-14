"""Live Yahoo Finance adapter; all monetary values are in major listing-currency units."""
from datetime import timedelta
import re
import numpy as np
import pandas as pd

PEER_FIELDS=['price','shares','debt','cash','ebitda','net_income','revenue']
META=['currency','quote_currency','reporting_currency','fx_rate','fx_date','fx_source','fiscal_date','price_date','source']
PRESETS={
 'Indian paints':('ASIANPAINT.NS','BERGEPAINT.NS,INDIGOPNTS.NS,KANSAINER.NS,AKZOINDIA.NS'),
 'Indian automobiles':('MARUTI.NS','M&M.NS,HYUNDAI.NS,TATAMOTORS.NS,BAJAJ-AUTO.NS'),
 'US retail':('WMT','COST,TGT,KR,BJ'),
 'US technology':('AAPL','MSFT,GOOGL,DELL,HPQ'),
 'Custom universe':('',''),
}
# Known minor-denomination codes must be matched before uppercasing.
MINOR={'GBp':('GBP',.01),'GBX':('GBP',.01),'ZAc':('ZAR',.01),'ZAC':('ZAR',.01),'ILA':('ILS',.01),'ILa':('ILS',.01)}
def currency_unit(raw):
    if raw in MINOR: return MINOR[raw]
    if not isinstance(raw,str) or not re.fullmatch('[A-Z]{3}',raw):
        raise ValueError(f'Unknown or missing currency: {raw!r}')
    return raw,1.0

def ticker_symbol(value):
    value=value.strip().upper()
    if not re.fullmatch(r'[A-Z0-9.\-^=&]{1,30}',value): raise ValueError(f'Invalid Yahoo ticker: {value!r}')
    return value

def row(df,names,date):
    for n in names:
        if n in df.index and date in df.columns:
            v=df.loc[n,date]
            if np.isscalar(v) and pd.notna(v) and np.isfinite(float(v)): return float(v)
    raise ValueError('Missing statement item: '+ ' / '.join(names))

def fx_rate(yf,source,target,asof):
    if source==target: return 1.,str(asof),'Same currency; no FX conversion'
    asof=pd.Timestamp(asof).date()
    for symbol,inverse in [(source+target+'=X',False),(target+source+'=X',True)]:
        try:
            h=yf.Ticker(symbol).history(start=str(asof-timedelta(days=10)),end=str(asof+timedelta(days=1)),auto_adjust=False)
            s=h['Close'].dropna(); s=s[(pd.to_datetime(s.index).date<=asof)&(pd.to_datetime(s.index).date>=asof-timedelta(days=10))]; s=s.sort_index()
            v=float(s.iloc[-1]); dt=str(s.index[-1].date())
            if np.isfinite(v) and v>0: return (1/v if inverse else v),dt,symbol+(' (inverse)' if inverse else '')
        except Exception: continue
    raise ValueError(f'No recent Yahoo FX quote for {source}/{target}; cannot safely combine currencies.')

def fetch_live(ticker,full=True):
    import yfinance as yf
    ticker=ticker_symbol(ticker); t=yf.Ticker(ticker); info=t.info
    if info.get('quoteType') not in (None,'EQUITY'): raise ValueError(f'{ticker}: only listed common equities are supported.')
    if info.get('sector') in ('Financial Services','Financials'): raise ValueError(f'{ticker}: banks and financial companies need a different valuation method.')
    inc=t.income_stmt; bs=t.balance_sheet; dates=inc.columns.intersection(bs.columns)
    if full:
        cf=t.cashflow; dates=dates.intersection(cf.columns)
    if len(dates)==0: raise ValueError(f'{ticker}: no common annual statement date.')
    date=max(dates); quote=info.get('currency'); reporting=info.get('financialCurrency')
    currency,scale=currency_unit(quote); report_currency,report_scale=currency_unit(reporting)
    h=t.history(period='5y' if full else '1mo',auto_adjust=False)
    if h.empty or 'Close' not in h: raise ValueError(f'{ticker}: price history unavailable.')
    price=h.Close.dropna().sort_index()*scale; adjusted=(h['Adj Close'].dropna().sort_index()*scale if 'Adj Close' in h else price)
    if price.empty or adjusted.empty: raise ValueError(f'{ticker}: missing prices.')
    price_date=str(price.index[-1].date())
    if pd.Timestamp(date).date()>pd.Timestamp(price_date).date(): raise ValueError(f'{ticker}: financial period is later than available price.')
    fx,fxdate,fxsource=fx_rate(yf,report_currency,currency,price_date); factor=fx*report_scale
    shares=info.get('sharesOutstanding')
    if shares is None or not np.isfinite(shares) or shares<=0: raise ValueError(f'{ticker}: shares outstanding unavailable.')
    # Cross-listed depositary receipts can have a different share basis; block known ADRs.
    if 'ADR' in str(info.get('longName','')).upper() or 'DEPOSITARY' in str(info.get('longName','')).upper(): raise ValueError(f'{ticker}: depositary receipt share conversion not supported; use the primary listing.')
    def money(df,names): return row(df,names,date)*factor
    c=dict(ticker=ticker,name=info.get('longName') or info.get('shortName') or ticker,mode='live',currency=currency,quote_currency=quote,reporting_currency=reporting,fx_rate=fx,fx_date=fxdate,fx_source=fxsource,price=float(price.iloc[-1]),price_date=price_date,fiscal_date=str(pd.Timestamp(date).date()),shares=float(shares),debt=money(bs,['Total Debt']),cash=money(bs,['Cash And Cash Equivalents','Cash Cash Equivalents And Short Term Investments']),revenue=money(inc,['Total Revenue']),ebitda=money(inc,['EBITDA','Normalized EBITDA']),net_income=money(inc,['Net Income Common Stockholders','Net Income']),source=f'https://finance.yahoo.com/quote/{ticker}/')
    if c['price']<=0 or c['debt']<0 or c['cash']<0 or c['revenue']<=0: raise ValueError(f'{ticker}: invalid fundamental or price input.')
    if full:
        beta=info.get('beta')
        if beta is None or not np.isfinite(beta): raise ValueError(f'{ticker}: beta unavailable; no default substituted.')
        # Cash-flow working-capital contribution has the opposite sign to investment in NWC.
        # EBIT approach avoids cross-country interest-paid cash-flow classification differences.
        c.update(beta=float(beta),equity=money(bs,['Stockholders Equity','Common Stock Equity']),ebit=money(inc,['Operating Income','EBIT']),da=money(cf,['Depreciation And Amortization','Depreciation Amortization Depletion']),capex=abs(money(cf,['Capital Expenditure'])),wc_cash=money(cf,['Change In Working Capital']),hist=adjusted.rename('Adjusted close'),news=[])
        if c['da']<0: raise ValueError(f'{ticker}: negative D&A, verify source statements.')
        try:
            c['news']=[n.get('content',n).get('title','') for n in (t.news or [])[:5] if n.get('content',n).get('title')]
        except Exception: pass
    return c

def live_bundle(ticker,tickers):
    ticker=ticker_symbol(ticker); tickers=[ticker_symbol(x) for x in tickers if x.strip()]
    if len(tickers)>6 or len(set(tickers))!=len(tickers) or ticker in tickers: raise ValueError('Supply up to six distinct peers, excluding the target.')
    c=fetch_live(ticker); records=[]; issues=[]
    for p in tickers:
        try: records.append(fetch_live(p,False))
        except Exception as exc: issues.append(f'{p}: {exc}')
    # Multiples are dimensionless: each peer's market cap and fundamentals use its own currency.
    c['peer_issues']=' | '.join(issues)
    peers=pd.DataFrame(records).set_index('ticker')[PEER_FIELDS+META] if records else pd.DataFrame({k:pd.Series(dtype=float if k in PEER_FIELDS else object) for k in PEER_FIELDS+META},index=pd.Index([],name='ticker'))
    return c,peers
