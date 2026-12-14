"""Dated, transparent valuation starting estimates. No company lookup table or fixed numeric defaults.
All rates returned to the browser are percentage points, not decimals.
"""
from datetime import date
from functools import lru_cache
from io import StringIO, BytesIO
import re, unicodedata, logging
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
import requests
import pycountry
from bs4 import BeautifulSoup

RISK='https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/ctryprem.html'
FRED='https://fred.stlouisfed.org/graph/fredgraph.csv'
IMF='https://www.imf.org/external/datamapper/api/v2'
IMF_V1=IMF.replace('/v2','/v1')
WB='https://api.worldbank.org/v2'
SDMX='https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.RES/WEO/+'
RISK_XLSX='https://www.stern.nyu.edu/~adamodar/pc/datasets/ctryprem.xlsx'
RISK_XLSX_ALT=RISK_XLSX.replace('www.stern','pages.stern')
# Currency area identifiers, not financial assumptions or ticker-specific entries.
AREAS={'USD':'USA','INR':'IND','GBP':'GBR','EUR':'EURO','JPY':'JPN','CAD':'CAN','AUD':'AUS','NZD':'NZL','CHF':'CHE','CNY':'CHN','HKD':'HKG','SGD':'SGP','KRW':'KOR','TWD':'TWN','BRL':'BRA','ZAR':'ZAF','MXN':'MEX','SEK':'SWE','NOK':'NOR','DKK':'DNK','PLN':'POL','IDR':'IDN','MYR':'MYS','THB':'THA','PHP':'PHL','VND':'VNM','ILS':'ISR','TRY':'TUR','SAR':'SAU','AED':'ARE','CLP':'CHL','COP':'COL','PEN':'PER','ARS':'ARG','EGP':'EGY','PKR':'PAK','BDT':'BGD','ISK':'ISL','CZK':'CZE','HUF':'HUN','RON':'ROU','KWD':'KWT','QAR':'QAT','BHD':'BHR','OMR':'OMN'}
KEYS=('rf','erp','kd','tax','term','growth','fade')

def normal(s):
    return re.sub('[^a-z0-9]','',unicodedata.normalize('NFKD',str(s)).encode('ascii','ignore').decode().lower())

def finite(v):
    return isinstance(v,(int,float,np.number)) and np.isfinite(v)

def safe(fn):
    try: return fn()
    except Exception as e:
        logging.warning('Assumption source unavailable: %s: %s',type(e).__name__,str(e)[:180]); return None

def get(url,**kwargs):
    r=requests.get(url,timeout=(3,8),headers={'User-Agent':'Mozilla/5.0 (compatible; FinSightResearch/4.7)', 'Accept':kwargs.pop('accept','*/*')},**kwargs); r.raise_for_status(); return r

def country_code(name):
    aliases={'South Korea':'KOR','Taiwan':'TWN','Hong Kong':'HKG','Russia':'RUS','Vietnam':'VNM','Turkey':'TUR','United States':'USA','United Kingdom':'GBR','Czech Republic':'CZE','Iran':'IRN','UAE':'ARE','Venezuela':'VEN'}
    if name in aliases: return aliases[name]
    found=safe(lambda:pycountry.countries.lookup(name)) if name else None
    return found.alpha_3 if found else None

def percentage(x):
    if finite(x): return float(x)*100  # Excel numeric percentage cells are fractional
    x=str(x).strip().replace('−','-')
    if not re.fullmatch(r'-?\d+(?:\.\d+)?\s*%',x): return None
    return float(x.rstrip('%').strip())

def risk_rows(records):
    rows={}; header=None
    for cells in records:
        n=[normal(x) for x in cells]
        def col(*names): return next((i for i,x in enumerate(n) if x in names),None)
        country=col('country','countryname'); erp=col('equityriskpremium','totalequityriskpremium')
        spread=col('adjdefaultspread','adjusteddefaultspread','defaultspread','ratingbaseddefaultspread')
        tax=col('corporatetaxrate','taxrate')
        if country is not None and erp is not None and spread is not None:
            header=(country,erp,spread,tax); continue
        if not header or len(cells)<=max(i for i in header if i is not None): continue
        ci,ei,si,ti=header; code=country_code(str(cells[ci]).strip().split(' (updated')[0])
        if not code: continue
        e,sp=percentage(cells[ei]),percentage(cells[si]); t=percentage(cells[ti]) if ti is not None else None
        if e is None or sp is None or not 0<=e<=100 or not 0<=sp<=100: continue
        rows[code]={'erp':e,'spread':sp,'tax':t if t is not None and 0<=t<=100 else None}
    return rows

def parse_risk(html):
    soup=BeautifulSoup(html,'html.parser'); stamp='Publication date not supplied'
    m=re.search(r'Last updated\s*:\s*([A-Za-z]+\s+\d{1,2},\s+\d{4})',soup.get_text(' ',strip=True),re.I)
    if m: stamp=m.group(1)
    for table in soup.find_all('table'):
        rows=risk_rows([[x.get_text(' ',strip=True) for x in tr.find_all(['td','th'],recursive=False)] for tr in table.find_all('tr')])
        if 'USA' in rows: return rows,stamp
    raise ValueError('Country risk table schema changed or US row missing')

def parse_risk_xlsx(content):
    from openpyxl import load_workbook
    wb=load_workbook(BytesIO(content),read_only=True,data_only=True)
    try:
        candidates=[]
        for sh in wb:
            cells=list(sh.values)
            rows=risk_rows(cells)
            if 'USA' in rows: candidates.append(rows)
        if not candidates: raise ValueError('Country risk spreadsheet schema changed')
        return max(candidates,key=len),'Workbook publication date unverified; retrieved on request'
    finally: wb.close()

@lru_cache(maxsize=4)
def risk_table(day):
    for url in (RISK,RISK_XLSX,RISK_XLSX_ALT):
        try:
            response=get(url)
            rows,stamp=parse_risk_xlsx(response.content) if url.endswith('.xlsx') else parse_risk(response.text)
            return rows,stamp+'; '+url
        except Exception as exc: logging.warning('Risk source %s failed: %s',url,str(exc)[:150])
    raise ValueError('All country risk sources failed')

@lru_cache(maxsize=4)
def us_yield(day):
    start=str(pd.Timestamp(day)-pd.Timedelta(days=14))[:10]
    def parse(text,csv=True):
        if csv:
            data=pd.read_csv(StringIO(text)); dates=pd.to_datetime(data.iloc[:,0],errors='coerce'); vals=pd.to_numeric(data['DGS10'],errors='coerce')
        else:
            # FRED plain-text data table includes ISO date/value rows.
            pairs=re.findall(r'(?m)^\s*(\d{4}-\d{2}-\d{2})\s+([0-9.]+)\s*$',text)
            dates=pd.to_datetime([x[0] for x in pairs],errors='coerce'); vals=pd.to_numeric([x[1] for x in pairs],errors='coerce')
        series=pd.Series(np.asarray(vals),index=dates).dropna().sort_index(); series=series[(series.index<=pd.Timestamp(day))&(series.index>=pd.Timestamp(start))]
        if series.empty: raise ValueError('No recent Treasury yield')
        return float(series.iloc[-1]),str(series.index[-1].date())
    try: return parse(get(FRED,params={'id':'DGS10','cosd':start,'coed':day}).text)
    except Exception: return parse(get('https://fred.stlouisfed.org/data/DGS10.txt').text,False)

@lru_cache(maxsize=64)
def imf_series(indicator,code,day):
    yr=int(day[:4]); years=','.join(str(y) for y in range(yr+2,yr+6))
    for base in (IMF,IMF_V1):
        try:
            raw=get(f'{base}/{indicator}/{code}',params={'periods':years}).json()['values'][indicator][code]
            out={int(k):float(v) for k,v in raw.items() if str(k).isdigit() and yr+2<=int(k)<=yr+5 and v is not None and finite(float(v))}
            if len(out)<2: raise ValueError('Not enough medium-term IMF projections')
            return float(np.median(list(out.values()))),','.join(map(str,sorted(out))),base
        except Exception as exc: logging.warning('IMF %s %s/%s failed: %s',base,indicator,code,str(exc)[:120])
    try:
        url=f'{SDMX}/{code}.{indicator}.A'
        text=get(url,accept='application/vnd.sdmx.data+csv;version=2.0.0').text
        df=pd.read_csv(StringIO(text)); df.columns=df.columns.str.strip()
        if 'COUNTRY' in df: df=df[df.COUNTRY==code]
        if 'INDICATOR' in df: df=df[df.INDICATOR==indicator]
        y=pd.to_numeric(df['TIME_PERIOD'],errors='coerce'); v=pd.to_numeric(df['OBS_VALUE'],errors='coerce'); sub=pd.DataFrame({'y':y,'v':v}).dropna(); sub=sub[sub.y.between(yr+2,yr+5) & np.isfinite(sub.v)]
        if len(sub)<2 or sub.y.duplicated().any(): raise ValueError('Insufficient or ambiguous IMF WEO observations')
        return float(sub.v.median()),','.join(str(int(x)) for x in sorted(sub.y)),url
    except Exception as exc: logging.warning('IMF SDMX %s/%s failed: %s',indicator,code,str(exc)[:120])
    raise ValueError('IMF projections unavailable from DataMapper and SDMX')

@lru_cache(maxsize=64)
def wb_series(indicator,code,day):
    # Historical proxy only; do not label past observations as forecasts.
    metric={'PCPIPCH':'FP.CPI.TOTL.ZG','NGDP_RPCH':'NY.GDP.MKTP.KD.ZG'}[indicator]
    code='EMU' if code=='EURO' else code
    yr=int(day[:4]); data=get(f'{WB}/country/{code}/indicator/{metric}',params={'format':'json','date':f'{yr-8}:{yr-1}','per_page':20}).json()
    obs=sorted([(int(r['date']),float(r['value'])) for r in data[1] if r.get('value') is not None and finite(float(r['value'])) and yr-8<=int(r['date'])<yr],reverse=True)[:5]
    if len(obs)<3 or obs[0][0]<yr-3: raise ValueError('Insufficient recent World Bank observations')
    return float(np.median([v for _,v in obs])),','.join(str(y) for y,_ in sorted(obs))

def macro_pair(indicator,area,day):
    a=safe(lambda:imf_series(indicator,area,day))
    if a: return (a[0],a[1],'IMF medium-term projections',a[2] if len(a)>2 else IMF)
    b=safe(lambda:wb_series(indicator,area,day))
    if b: return (*b,'World Bank historical median proxy',WB)
    return None

def derive(c,p,day=None):
    day=day or date.today().isoformat(); asof=c.get('price_date') or day
    country=country_code(c.get('country')); area=AREAS.get(c.get('currency')); industry=c.get('industry')
    # Listing-market proxy is explicitly identified; never infer corporate domicile from currency alone.
    market_suffix={'IND':('.NS','.BO'),'GBR':('.L',),'JPN':('.T',),'CAN':('.TO','.V'),'AUS':('.AX',),'CHE':('.SW',),'HKG':('.HK',),'SGP':('.SI',),'KOR':('.KS','.KQ'),'BRA':('.SA',),'ZAF':('.JO',),'NZL':('.NZ',)}
    country_basis='headquarters-country proxy'
    if not country and area in market_suffix and str(c.get('ticker','')).endswith(market_suffix[area]):
        country=area; country_basis='listing-market risk proxy; headquarters not verified'
    values={k:None for k in KEYS}; sources={k:'Unavailable; analyst input required.' for k in KEYS}; context={'company_country':c.get('country') or 'Unverified','industry':industry or 'Unverified','currency_area':area or 'Unsupported','retrieved':day,'risk_country':country or 'Unverified','risk_country_basis':country_basis}; warnings=[]
    def put(k,v,s):
        if finite(v): values[k]=round(float(v),4); sources[k]=s
    # No network lookup without verified company country and currency area.
    with ThreadPoolExecutor(max_workers=4) as pool:
        risk_f=pool.submit(lambda:safe(lambda:risk_table(day)) if country or area else None)
        inf_f=pool.submit(lambda:macro_pair('PCPIPCH',area,day) if area else None)
        real_f=pool.submit(lambda:macro_pair('NGDP_RPCH',area,day) if area else None)
        us_f=pool.submit(lambda:macro_pair('PCPIPCH','USA',day) if area and area!='USA' else None)
        risk=risk_f.result(); inflation=inf_f.result(); real=real_f.result(); us_inf=us_f.result()
    if risk:
        rows,stamp=risk; local=rows.get(country,{})
        # Published table date is retained even if the latest edition is months old.
        put('erp',local.get('erp'),f'Damodaran country ERP ({country}; {stamp}); {country_basis}, not geographic revenue weights. {RISK}')
        if country_basis=='headquarters-country proxy': put('tax',local.get('tax'),f'Damodaran country corporate tax rate ({country}; {stamp}); statutory marginal-rate proxy. {RISK}')
        us=rows.get('USA',{}).get('spread')
        y=safe(lambda:us_yield(asof)) if area and finite(us) else None
    else: us=None; y=None
    if inflation: context['inflation_pct']=inflation[0]; context['inflation_years']=inflation[1]; context['inflation_source']=inflation[2]
    if real: context['real_gdp_growth_pct']=real[0]; context['real_gdp_years']=real[1]; context['real_gdp_source']=real[2]
    if y and finite(us):
        base=y[0]-us
        if area=='USA': put('rf',base,f'FRED DGS10 {y[0]:.2f}% ({y[1]}) minus US sovereign spread {us:.2f}% ({stamp}). https://fred.stlouisfed.org/series/DGS10')
        else:
            if inflation and us_inf and inflation[2]!=us_inf[2]:
                # Use a common inflation basis on both sides of the conversion.
                local_hist=safe(lambda:wb_series('PCPIPCH',area,day)); us_hist=safe(lambda:wb_series('PCPIPCH','USA',day))
                if local_hist and us_hist: inflation_rf=(*local_hist,'World Bank historical median proxy',WB); us_inf=(*us_hist,'World Bank historical median proxy',WB)
                else: inflation_rf=None
            else: inflation_rf=inflation
            if inflation_rf and us_inf:
                put('rf',100*((1+base/100)*(1+inflation_rf[0]/100)/(1+us_inf[0]/100)-1),f'USD default-adjusted Treasury ({y[1]}) translated using {inflation_rf[2]} CPI ({area}: {inflation_rf[0]:.2f}%, US: {us_inf[0]:.2f}%; years {inflation_rf[1]} / {us_inf[1]}). Nominal currency proxy, not observed local bond yield. {inflation_rf[3]}; US source: {us_inf[3]}')
    if inflation and real:
        # Conservative policy: perpetual real growth at half projected medium-term real GDP, not full GDP.
        g=100*((1+inflation[0]/100)*(1+0.5*real[0]/100)-1)
        put('term',g,f'{area} median CPI {inflation[0]:.2f}% ({inflation[2]}, {inflation[1]}; {inflation[3]}) and 50% of median real GDP growth {real[0]:.2f}% ({real[2]}, {real[1]}; {real[3]}). Model policy: mature firm grows at half economy real growth.')
    if finite(c.get('effective_tax_pct')): context['company_effective_tax_pct']=c['effective_tax_pct']; context['company_effective_tax_source']=c.get('effective_tax_source','')
    if values['tax'] is None and finite(c.get('effective_tax_pct')):
        put('tax',c['effective_tax_pct'],(c.get('effective_tax_source') or 'Yahoo effective tax')+'; effective-rate fallback, not statutory marginal tax.')
    if c.get('debt')==0: put('kd',0,'Reported zero debt: debt cost has no WACC weight; not a borrowing-rate quote.')
    elif finite(c.get('interest_cost_pct')): put('kd',c['interest_cost_pct'],c.get('interest_cost_source','Yahoo interest expense / average debt')+'; historical borrowing-cost proxy, not a market yield.')
    # Comparable growth only for same industry, currency and fiscal period vicinity.
    own=c.get('revenue_growth_pct'); peer=[]
    if industry:
        for ticker,r in p.iterrows():
            if r.get('industry')==industry and r.get('reporting_currency')==c.get('reporting_currency') and r.get('reporting_currency')==c.get('currency') and finite(r.get('revenue_growth_pct')):
                try:
                    if abs((pd.Timestamp(c['fiscal_date'])-pd.Timestamp(r['fiscal_date'])).days)<=370: peer.append((ticker,float(r['revenue_growth_pct'])))
                except Exception: pass
    if c.get('reporting_currency')!=c.get('currency'): own=None; warnings.append('Historical revenue growth in another currency is excluded from automatic listing-currency growth; enter a forecast manually.')
    pm=float(np.median([v for _,v in peer])) if len(peer)>=2 else None
    context['company_revenue_growth_pct']=own if finite(own) else None; context['matched_peer_growth_pct']=pm; context['matched_peers']=', '.join(t for t,_ in peer)
    if finite(own) and pm is not None: put('growth',.7*own+.3*pm,f'70% company annual revenue growth ({own:.2f}%; {c.get("revenue_growth_source")}) + 30% same-industry selected peer median ({pm:.2f}%; {context["matched_peers"]}); constant FCFF/revenue proxy.')
    elif finite(own): put('growth',own,f'Company annual revenue growth ({c.get("revenue_growth_source")}); FCFF growth proxy. Fewer than two matched peers; no industry blend.')
    elif pm is not None: put('growth',pm,f'Same-industry selected peer median revenue growth ({context["matched_peers"]}); company history unavailable; FCFF growth proxy.')
    if values['term'] is not None and values['growth'] is not None:
        put('fade',(values['growth']-values['term'])/4,'Linear convergence from year 1 to terminal growth by year 5; negative fade means recovery.')
    limits={'rf':(0,30),'erp':(0,30),'kd':(0,40),'tax':(0,70),'term':(-10,15),'growth':(-50,100),'fade':(-30,30)}
    for k,(lo,hi) in limits.items():
        if values[k] is not None and not lo<=values[k]<=hi: warnings.append(f'{k}: derived estimate outside model bounds; manual review needed.'); values[k]=None
    if values['growth'] is None or values['term'] is None: values['fade']=None
    # No forced WACC > g: show invalidity and let analyst review rather than manipulate inputs.
    if not risk: warnings.append('Country risk source unavailable: ERP and default-adjusted risk-free rate require review.')
    if not inflation or not real: warnings.append('Neither IMF forecasts nor sufficient World Bank historical observations were available for all macro growth inputs.')
    if any(x and 'historical' in x[2] for x in (inflation,real)): warnings.append('Historical macro proxy used instead of unavailable IMF forecasts; review before relying on valuation.')
    warnings+=['Estimates are starting points, not verified forecasts. Headquarters risk and selected peers may not reflect multinational exposures.']
    return {'values':values,'sources':sources,'context':context,'warnings':warnings}
