"""Live Yahoo Finance adapter; all monetary values are in major listing-currency units."""
from datetime import timedelta
import re
import logging
import numpy as np
import pandas as pd

PEER_FIELDS=['price','shares','debt','cash','ebitda','net_income','revenue']
META=['currency','quote_currency','reporting_currency','fx_rate','fx_date','fx_source','fiscal_date','price_date','source','quote_currency_source','reporting_currency_source','field_sources','data_warnings']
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

def norm(s): return re.sub(r'[^a-z0-9]','',str(s).lower())

def row(df,names,date):
    for n in names:
        for i,label in enumerate(df.index):
            if norm(label)!=norm(n): continue
            if date in df.columns:
                v=df.iloc[i][date]
                if np.isscalar(v) and number(v): return float(v)
    raise ValueError('Missing statement item: '+ ' / '.join(names))

def getrow(df,names,date):
    try: return row(df,names,date)
    except ValueError: return None

# Explicit Yahoo identifiers; do not replace total revenue with operating revenue.
FIELDS={
 'revenue':('inc',['TotalRevenue']), 'ebitda':('inc',['EBITDA']),
 'net_income':('inc',['NetIncomeCommonStockholders','NetIncome']),
 'ebit':('inc',['OperatingIncome']), 'ebitda_da':('inc',['ReconciledDepreciation']),
 'debt':('bs',['TotalDebt']), 'cash':('bs',['CashAndCashEquivalents','CashCashEquivalentsAndShortTermInvestments']),
 'equity':('bs',['StockholdersEquity','CommonStockEquity']), 'assets':('bs',['TotalAssets']),
 'current_debt':('bs',['CurrentDebtAndCapitalLeaseObligation']), 'long_debt':('bs',['LongTermDebtAndCapitalLeaseObligation']),
 'da':('cf',['DepreciationAndAmortization','DepreciationAmortizationDepletion']),
 'capex':('cf',['CapitalExpenditure']), 'wc_cash':('cf',['ChangeInWorkingCapital']),
 'cfo':('cf',['OperatingCashFlow']), 'cash_interest':('cf',['InterestPaidSupplementalData']),
}
V2={'TotalRevenue':'EQ2CG_12M'}

def frame(t,attr):
    df=optional(lambda:getattr(t,attr))
    if not isinstance(df,pd.DataFrame) or df.empty: return pd.DataFrame()
    df=df.copy(); df.columns=pd.to_datetime(df.columns,errors='coerce',utc=True).tz_convert(None).normalize()
    return df.loc[:,~df.columns.isna() & ~df.columns.duplicated()]

def annual_raw(t,ticker,keys,asof):
    # Bounded, targeted query. v2 uses restatedValue; legacy uses reportedValue.
    url=f'https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{ticker}'
    end=pd.Timestamp(asof,tz='UTC')+pd.Timedelta(days=2)
    start=end-pd.Timedelta(days=370*4)
    params={'symbol':ticker,'type':','.join(dict.fromkeys(keys)),'period1':int(start.timestamp()),'period2':int(end.timestamp())}
    payload=optional(lambda:t._data.get_raw_json(url,params=params,timeout=12),{}) or {}
    out={}
    for series in (payload.get('timeseries') or {}).get('result') or []:
        for key in keys:
            for item in series.get(key) or []:
                if not isinstance(item,dict): continue
                day=pd.to_datetime(item.get('asOfDate'),errors='coerce',utc=True)
                if not pd.isna(day): day=day.tz_convert(None)
                v=(item.get('restatedValue') or item.get('reportedValue') or {}).get('raw')
                if pd.isna(day) or day.date()>pd.Timestamp(asof).date() or not number(v): continue
                out[(key,day.normalize())]=(float(v),item.get('currencyCode'))
    return out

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

def filing_currency(t,ticker,date,codes,frames=None):
    day=str(pd.Timestamp(date).date())
    entry=_NSE_FILINGS.get((ticker,day))
    if entry is None: return None
    if codes and codes != {'INR'}:
        raise ValueError(f'{ticker}: Yahoo statement currency conflicts with audited NSE filing. No conversion made.')
    name,rev_lakh,assets_lakh,filing_id=entry
    # Both income and balance sheet must match the filing in major INR units.
    # Allow vendor classification/rounding differences up to 5%, not FX or unit mismatches.
    for actual,expected,label in [(row(frames['inc'] if frames is not None else t.income_stmt,['Total Revenue'],date),rev_lakh*100000,'revenue'),(row(frames['bs'] if frames is not None else t.balance_sheet,['Total Assets'],date),assets_lakh*100000,'total assets')]:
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

def fetch_live(ticker,full=True,allow_partial=False):
    import yfinance as yf
    ticker=ticker_symbol(ticker); t=yf.Ticker(ticker); info=optional(lambda:t.info,{}) or {}
    if info.get('quoteType') not in (None,'EQUITY'): raise ValueError(f'{ticker}: only listed common equities are supported.')
    h=t.history(period='5y' if full else '1mo',auto_adjust=False)
    if h.empty or 'Close' not in h: raise ValueError(f'{ticker}: price history unavailable.')
    quote,qsource=quote_currency(t,info,ticker); currency,scale=currency_unit(quote)
    price=pd.to_numeric(h.Close,errors='coerce').dropna().sort_index()*scale; price=price[np.isfinite(price)&(price>0)]
    if price.empty: raise ValueError(f'{ticker}: no valid closing prices.')
    adjusted=pd.to_numeric(h['Adj Close'],errors='coerce').dropna().sort_index()*scale if 'Adj Close' in h else price
    adjusted=adjusted[np.isfinite(adjusted)&(adjusted>0)]; adjusted=adjusted if not adjusted.empty else price
    price_date=str(price.index[-1].date()); warnings=[]; provenance={}
    c=dict(ticker=ticker,name=info.get('longName') or info.get('shortName') or ticker,mode='live',currency=currency,quote_currency=quote,quote_currency_source=qsource,reporting_currency=None,reporting_currency_source=None,fx_rate=None,fx_date=None,fx_source=None,fiscal_date=None,price=float(price.iloc[-1]),price_date=price_date,source=f'https://finance.yahoo.com/quote/{ticker}/',shares=None,shares_source=None,beta=None,beta_source=None,hist=adjusted.rename('Adjusted close'),news=[])
    for k in FIELDS: c[k]=None
    def issue(exc):
        if not allow_partial: raise exc
        warnings.append(str(exc))
    try: c['shares'],c['shares_source']=latest_shares(t,info,price_date)
    except ValueError as exc: issue(exc)
    if full:
        try: c['beta'],c['beta_source']=estimate_beta(yf,ticker,info,adjusted)
        except ValueError as exc: issue(exc)
    unsupported=info.get('sector') in ('Financial Services','Financials') or any(x in str(info.get('longName','')).upper() for x in ('ADR','DEPOSITARY'))
    if unsupported:
        issue(ValueError(f'{ticker}: financial companies and depositary receipts require a different valuation method; market data only.'))
        c['shares']=None
        c['data_warnings']=' | '.join(warnings); c['field_sources']=''; return c
    frames={k:frame(t,v) for k,v in [('inc','income_stmt'),('bs','balance_sheet'),('cf','cashflow')] if full or k!='cf'}
    fields={k:(g,n) for k,(g,n) in FIELDS.items() if g in frames}
    dates=sorted({d for f in frames.values() for d in f.columns if d.date()<=pd.Timestamp(price_date).date()},reverse=True)
    latest=dates[0] if dates else None
    # Fetch all absent required line items in one bounded request, including Yahoo's new revenue code.
    optional_fields={'assets','current_debt','long_debt','ebitda_da','cfo','cash_interest'}
    needed={k for k in fields if k not in optional_fields}
    if latest is None or getrow(frames['bs'],['TotalDebt'],latest) is None: needed.update(('current_debt','long_debt'))
    if latest is None or getrow(frames['inc'],['EBITDA'],latest) is None: needed.add('ebitda_da')
    keys=['annual'+n for k,(g,ns) in fields.items() if k in needed and (latest is None or getrow(frames[g],ns,latest) is None) for n in ns]
    if latest is None or getrow(frames['inc'],['TotalRevenue'],latest) is None: keys.append(V2['TotalRevenue'])
    # Currency evidence for each statement; do not infer it from listing currency.
    if not valid_currency(info.get('financialCurrency')):
        keys=['annualTotalRevenue','annualTotalAssets','annualCapitalExpenditure'][:3 if full else 2]+keys
        keys.append(V2['TotalRevenue'])
    raw=annual_raw(t,ticker,keys,price_date) if keys else {}
    # Ignore code-only newer dates if existing annual period known, avoiding mismatched fiscal years.
    if latest is None and raw: latest=max(d for _,d in raw)
    if latest is None:
        issue(ValueError(f'{ticker}: annual financial statements unavailable.'))
        c['data_warnings']=' | '.join(warnings); c['field_sources']=''; return c
    c['fiscal_date']=str(latest.date())
    vals={}; codes=set(); groups=set()
    for k,(g,names) in fields.items():
        v=getrow(frames[g],names,latest)
        if v is not None: provenance[k]='Yahoo annual '+next(n for n in names if getrow(frames[g],[n],latest) is not None)
        for n in names:
            for key in ['annual'+n,V2.get(n)]:
                if not key or (key,latest) not in raw: continue
                rv,code=raw[(key,latest)]
                if valid_currency(code): codes.add(code); groups.add(g)
                if v is None:
                    v=rv; provenance[k]='Yahoo annual '+key
        vals[k]=v
    # Derive only from explicit, compatible financial line items. Never assume zero debt or working capital.
    if vals.get('debt') is None and all(vals.get(k) is not None for k in ('current_debt','long_debt')):
        vals['debt']=vals['current_debt']+vals['long_debt']; provenance['debt']='Current + long-term debt including capital leases'
    if vals.get('ebitda') is None and all(vals.get(k) is not None for k in ('ebit','ebitda_da')):
        vals['ebitda']=vals['ebit']+vals['ebitda_da']; provenance['ebitda']='Operating income + reconciled depreciation (operating EBITDA proxy)'
    try:
        raw_currency=info.get('financialCurrency')
        if len(codes)>1: raise ValueError(f'{ticker}: Yahoo annual statements report conflicting currencies.')
        if valid_currency(raw_currency):
            if codes and codes!={raw_currency}: raise ValueError(f'{ticker}: Yahoo annual statements report conflicting currencies.')
            reporting,rsource=raw_currency,'Yahoo financialCurrency metadata'
        elif codes and groups==set(frames): reporting,rsource=next(iter(codes)),'Yahoo annual statement currencyCode (income, balance sheet'+(', cash flow' if full else '')+')'
        else:
            # Use recovered revenue in the filing check; check both anchors, not ticker suffix.
            anchors={'inc':pd.DataFrame({latest:{'Total Revenue':vals.get('revenue')}}),'bs':pd.DataFrame({latest:{'Total Assets':vals.get('assets')}})}
            verified=filing_currency(t,ticker,latest,codes,anchors)
            if not verified: raise ValueError(f'{ticker}: Yahoo financial reporting currency unavailable for {latest.date()}; no verified filing fallback.')
            reporting,rsource=verified
        report_currency,report_scale=currency_unit(reporting); fx,fxdate,fxsource=fx_rate(yf,report_currency,currency,price_date)
        c.update(reporting_currency=reporting,reporting_currency_source=rsource,fx_rate=fx,fx_date=fxdate,fx_source=fxsource)
        for k,v in vals.items():
            if v is not None: c[k]=v*fx*report_scale
        if c['capex'] is not None: c['capex']=abs(c['capex'])
        for k in ('debt','cash','da'):
            if c[k] is not None and c[k]<0: c[k]=None; warnings.append(f'Invalid negative {k}; excluded.')
        if c['revenue'] is not None and c['revenue']<=0: c['revenue']=None; warnings.append('Nonpositive revenue; excluded.')
    except ValueError as exc: issue(exc)
    required=['revenue','ebitda','net_income','debt','cash']+(['equity','ebit','da','capex','wc_cash'] if full else [])
    missing=[k for k in required if c[k] is None]
    if missing: issue(ValueError('Unavailable annual inputs: '+', '.join(missing)+'. Related calculations are disabled.'))
    c['data_warnings']=' | '.join(warnings); c['field_sources']=' | '.join(f'{k}: {v}' for k,v in provenance.items() if c.get(k) is not None)
    return c

def live_bundle(ticker,tickers):
    ticker=ticker_symbol(ticker); tickers=[ticker_symbol(x) for x in tickers if x.strip()]
    if len(tickers)>6 or len(set(tickers))!=len(tickers) or ticker in tickers: raise ValueError('Supply up to six distinct peers, excluding the target.')
    c=fetch_live(ticker,allow_partial=True); records=[]; issues=[]
    for p in tickers:
        try:
            peer=fetch_live(p,False,allow_partial=True); records.append(peer)
            if peer['data_warnings']: issues.append(f"{p}: {peer['data_warnings']}")
        except Exception as exc: issues.append(f'{p}: {exc}')
    # Multiples are dimensionless: each peer's market cap and fundamentals use its own currency.
    c['peer_issues']=' | '.join(issues)
    peers=pd.DataFrame(records).set_index('ticker')[PEER_FIELDS+META] if records else pd.DataFrame({k:pd.Series(dtype=float if k in PEER_FIELDS else object) for k in PEER_FIELDS+META},index=pd.Index([],name='ticker'))
    for k in PEER_FIELDS: peers[k]=pd.to_numeric(peers[k],errors='coerce')
    return c,peers
