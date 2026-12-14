"""Live Yahoo Finance adapter; all monetary values are in major listing-currency units."""
from datetime import timedelta
import re
import logging
import numpy as np
import pandas as pd

PEER_FIELDS=['price','shares','debt','cash','ebitda','net_income','revenue']
META=['currency','quote_currency','reporting_currency','fx_rate','fx_date','fx_source','fiscal_date','price_date','source','quote_currency_source','reporting_currency_source']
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

def optional(fn, default=None):
    try:
        return fn()
    except Exception as exc:
        logging.info('Optional Yahoo metadata unavailable: %s', type(exc).__name__)
        return default

def valid_currency(value):
    try: currency_unit(value); return True
    except (ValueError, TypeError): return False

def number(value):
    try: return np.isfinite(float(value))
    except (ValueError, TypeError): return False

def quote_currency(t,info,ticker):
    raw=info.get('currency')
    if valid_currency(raw): return raw,'Yahoo quote metadata'
    meta=optional(lambda: t.get_history_metadata(),{}) or {}
    raw=meta.get('currency')
    if valid_currency(raw): return raw,'Yahoo price-history metadata'
    raw=optional(lambda: t.fast_info['currency'])
    if valid_currency(raw): return raw,'Yahoo fast_info'
    raise ValueError(f'{ticker}: Yahoo did not return the listing currency in quote or price metadata. Retry later; no currency is assumed.')

# Audited consolidated FY26 NSE filings, amounts originally in INR lakhs.
# These are validation anchors only: never substitute them for Yahoo financial values.
# Keyed by exact primary listing and period; never infer reporting currency from suffix.
_NSE_FILINGS = {
    ('ASIANPAINT.NS','2026-03-31'): ('Asian Paints Limited',3558354,3453449,'174871_15072026203521'),
    ('BERGEPAINT.NS','2026-03-31'): ('Berger Paints India Limited',1188025,1005726,'156976_12052026183722'),
    ('INDIGOPNTS.NS','2026-03-31'): ('Indigo Paints Limited',140501.68,162895.15,'160368_22052026203414'),
    ('KANSAINER.NS','2026-03-31'): ('Kansai Nerolac Paints Limited',805191,871111,'155896_06052026203655'),
    ('MARUTI.NS','2026-03-31'): ('Maruti Suzuki India Limited',18331600,14888100,'153810_28042026194740'),
}

def filing_currency(t,ticker,date,codes):
    day=str(pd.Timestamp(date).date())
    entry=_NSE_FILINGS.get((ticker,day))
    if entry is None: return None
    if codes and codes != {'INR'}:
        raise ValueError(f'{ticker}: Yahoo statement currency conflicts with audited NSE filing. No conversion made.')
    name,rev_lakh,assets_lakh,filing_id=entry
    # Both income and balance sheet must match the filing in major INR units.
    # Allow vendor classification/rounding differences up to 5%, not FX or unit mismatches.
    for actual,expected,label in [(row(t.income_stmt,['Total Revenue'],date),rev_lakh*100000,'revenue'),(row(t.balance_sheet,['Total Assets'],date),assets_lakh*100000,'total assets')]:
        if not np.isclose(actual,expected,rtol=.05,atol=0):
            raise ValueError(f'{ticker}: Yahoo {label} does not reconcile within 5% to audited INR filing for {day}. Cannot confirm reporting currency or units.')
    url='https://nsearchives.nseindia.com/corporate/ixbrl/INTEGRATED_FILING_INDAS_'+filing_id+'_iXBRL_WEB.html'
    return 'INR',f'Audited NSE consolidated filing ({day}); Yahoo revenue and assets checked within 5%: {url}'

def statement_currency(t,info,ticker,date,full):
    raw=info.get('financialCurrency')
    if valid_currency(raw): return raw,'Yahoo financialCurrency metadata'
    # Read the currency on the actual annual records, not the exchange suffix.
    # yfinance's formatted statements discard currencyCode from the raw payload.
    keys=['annualTotalRevenue','annualTotalAssets'] + (['annualCapitalExpenditure'] if full else [])
    day=pd.Timestamp(date).date(); start=pd.Timestamp(day,tz='UTC')-pd.Timedelta(days=7); end=pd.Timestamp(day,tz='UTC')+pd.Timedelta(days=7)
    url=f'https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{ticker}'
    params={'symbol':ticker,'type':','.join(keys),'period1':int(start.timestamp()),'period2':int(end.timestamp())}
    payload=optional(lambda: t._data.get_raw_json(url,params=params,timeout=15),{}) or {}
    results=(payload.get('timeseries') or {}).get('result') or []
    found={k:set() for k in keys}
    for series in results:
        for key in keys:
            for item in (series.get(key) or []):
                if not isinstance(item,dict) or item.get('asOfDate')!=str(day): continue
                code=item.get('currencyCode')
                if valid_currency(code) and number((item.get('reportedValue') or {}).get('raw')): found[key].add(code)
    codes=set().union(*found.values())
    if len(codes)>1: raise ValueError(f'{ticker}: Yahoo annual statements report conflicting currencies. Cannot combine them safely.')
    if len(codes)==1 and all(found.values()): return codes.pop(),'Yahoo annual statement currencyCode (income, balance sheet'+(', cash flow' if full else '')+')'
    verified=filing_currency(t,ticker,date,codes)
    if verified: return verified
    raise ValueError(f'{ticker}: Yahoo financial reporting currency unavailable for {day}; no verified filing fallback for this ticker and period. No currency assumed.')

def latest_shares(t,info,price_date):
    shares=info.get('sharesOutstanding')
    if number(shares) and float(shares)>0: return float(shares),'Yahoo sharesOutstanding'
    series=optional(lambda: t.get_shares_full(start=str(pd.Timestamp(price_date)-pd.Timedelta(days=365))[:10],end=str(pd.Timestamp(price_date)+pd.Timedelta(days=1))[:10]))
    if isinstance(series,pd.Series):
        series=series.dropna().sort_index(); series=series[pd.to_datetime(series.index).date<=pd.Timestamp(price_date).date()]
        if not series.empty and number(series.iloc[-1]) and float(series.iloc[-1])>0:
            return float(series.iloc[-1]),f'Yahoo historical shares ({series.index[-1].date()})'
    shares=optional(lambda: t.fast_info['shares'])
    if number(shares) and float(shares)>0: return float(shares),'Yahoo fast_info shares'
    raise ValueError('Yahoo shares outstanding unavailable; retry later.')

def estimate_beta(yf,ticker,info,adjusted):
    """Fallback only for supported local benchmarks; weekly returns over up to 5 years."""
    beta=info.get('beta')
    if number(beta): return float(beta),'Yahoo reported beta'
    benchmarks={'.NS':'^NSEI','.BO':'^BSESN','.L':'^FTSE','.DE':'^GDAXI','.T':'^N225','.HK':'^HSI','.AX':'^AXJO','.TO':'^GSPTSE','.PA':'^FCHI'}
    benchmark=next((v for k,v in benchmarks.items() if ticker.endswith(k)),None)
    if not benchmark and info.get('exchange') in ('NMS','NYQ','NGM','NCM','ASE','BTS'): benchmark='^GSPC'
    if not benchmark: raise ValueError(f'{ticker}: Yahoo beta unavailable and no supported market benchmark identified.')
    h=optional(lambda: yf.Ticker(benchmark).history(period='5y',auto_adjust=True))
    if not isinstance(h,pd.DataFrame) or h.empty or 'Close' not in h: raise ValueError(f'{ticker}: Yahoo beta and benchmark data unavailable.')
    def weekly(series):
        series=series.dropna().sort_index().copy(); series.index=pd.DatetimeIndex(series.index).tz_localize(None)
        return series.resample('W-FRI').last().pct_change(fill_method=None)
    joined=pd.concat([weekly(adjusted),weekly(h['Close'])],axis=1).dropna(); joined=joined[np.isfinite(joined).all(axis=1)]
    if len(joined)<52 or joined.iloc[:,1].var()<=0: raise ValueError(f'{ticker}: not enough benchmark history to calculate beta (52 weekly observations required).')
    beta=float(joined.iloc[:,0].cov(joined.iloc[:,1])/joined.iloc[:,1].var())
    if not number(beta): raise ValueError(f'{ticker}: calculated beta is not finite.')
    return beta,f'Calculated weekly beta vs {benchmark}; {len(joined)} paired returns (up to 5 years)'

def fetch_live(ticker,full=True):
    import yfinance as yf
    ticker=ticker_symbol(ticker); t=yf.Ticker(ticker); info=optional(lambda: t.info,{}) or {}
    if info.get('quoteType') not in (None,'EQUITY'): raise ValueError(f'{ticker}: only listed common equities are supported.')
    if info.get('sector') in ('Financial Services','Financials'): raise ValueError(f'{ticker}: banks and financial companies need a different valuation method.')
    inc=t.income_stmt; bs=t.balance_sheet; dates=inc.columns.intersection(bs.columns)
    if full:
        cf=t.cashflow; dates=dates.intersection(cf.columns)
    if len(dates)==0: raise ValueError(f'{ticker}: no common annual statement date.')
    date=max(dates)
    h=t.history(period='5y' if full else '1mo',auto_adjust=False)
    if h.empty or 'Close' not in h: raise ValueError(f'{ticker}: price history unavailable.')
    quote,qsource=quote_currency(t,info,ticker); reporting,rsource=statement_currency(t,info,ticker,date,full)
    currency,scale=currency_unit(quote); report_currency,report_scale=currency_unit(reporting)
    price=h.Close.dropna().sort_index()*scale; adjusted=(h['Adj Close'].dropna().sort_index()*scale if 'Adj Close' in h else price)
    if price.empty or adjusted.empty: raise ValueError(f'{ticker}: missing prices.')
    price_date=str(price.index[-1].date())
    if pd.Timestamp(date).date()>pd.Timestamp(price_date).date(): raise ValueError(f'{ticker}: financial period is later than available price.')
    fx,fxdate,fxsource=fx_rate(yf,report_currency,currency,price_date); factor=fx*report_scale
    shares,shares_source=latest_shares(t,info,price_date)
    # Cross-listed depositary receipts can have a different share basis; block known ADRs.
    if 'ADR' in str(info.get('longName','')).upper() or 'DEPOSITARY' in str(info.get('longName','')).upper(): raise ValueError(f'{ticker}: depositary receipt share conversion not supported; use the primary listing.')
    def money(df,names): return row(df,names,date)*factor
    c=dict(ticker=ticker,name=info.get('longName') or info.get('shortName') or _NSE_FILINGS.get((ticker,str(pd.Timestamp(date).date())),(ticker,))[0],mode='live',currency=currency,quote_currency=quote,reporting_currency=reporting,quote_currency_source=qsource,reporting_currency_source=rsource,shares_source=shares_source,fx_rate=fx,fx_date=fxdate,fx_source=fxsource,price=float(price.iloc[-1]),price_date=price_date,fiscal_date=str(pd.Timestamp(date).date()),shares=float(shares),debt=money(bs,['Total Debt']),cash=money(bs,['Cash And Cash Equivalents','Cash Cash Equivalents And Short Term Investments']),revenue=money(inc,['Total Revenue']),ebitda=money(inc,['EBITDA','Normalized EBITDA']),net_income=money(inc,['Net Income Common Stockholders','Net Income']),source=f'https://finance.yahoo.com/quote/{ticker}/')
    if c['price']<=0 or c['debt']<0 or c['cash']<0 or c['revenue']<=0: raise ValueError(f'{ticker}: invalid fundamental or price input.')
    if full:
        beta,beta_source=estimate_beta(yf,ticker,info,adjusted)
        # Cash-flow working-capital contribution has the opposite sign to investment in NWC.
        # EBIT approach avoids cross-country interest-paid cash-flow classification differences.
        c.update(beta=float(beta),beta_source=beta_source,equity=money(bs,['Stockholders Equity','Common Stock Equity']),ebit=money(inc,['Operating Income','EBIT']),da=money(cf,['Depreciation And Amortization','Depreciation Amortization Depletion']),capex=abs(money(cf,['Capital Expenditure'])),wc_cash=money(cf,['Change In Working Capital']),hist=adjusted.rename('Adjusted close'),news=[])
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
