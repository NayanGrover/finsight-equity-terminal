"""Dated, transparent valuation starting estimates. No company lookup table or fixed numeric defaults.
All rates returned to the browser are percentage points, not decimals.
"""
from datetime import date
from functools import lru_cache
from io import StringIO
import re, unicodedata, logging
import numpy as np
import pandas as pd
import requests
import pycountry
from bs4 import BeautifulSoup

RISK='https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/ctryprem.html'
FRED='https://fred.stlouisfed.org/graph/fredgraph.csv'
IMF='https://www.imf.org/external/datamapper/api/v1'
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
        logging.info('Assumption source unavailable: %s',type(e).__name__); return None

def get(url,**kwargs):
    r=requests.get(url,timeout=(3,6),headers={'User-Agent':'FinSight research portfolio/4.6'},**kwargs); r.raise_for_status(); return r

def country_code(name):
    aliases={'South Korea':'KOR','Taiwan':'TWN','Hong Kong':'HKG','Russia':'RUS','Vietnam':'VNM','Turkey':'TUR','United States':'USA','United Kingdom':'GBR','Czech Republic':'CZE','Iran':'IRN','UAE':'ARE','Venezuela':'VEN'}
    if name in aliases: return aliases[name]
    found=safe(lambda:pycountry.countries.lookup(name)) if name else None
    return found.alpha_3 if found else None

def percentage(x):
    x=str(x).strip()
    if not re.fullmatch(r'-?\d+(?:\.\d+)?\s*%',x): return None
    return float(x.rstrip('%').strip())

def parse_risk(html):
    soup=BeautifulSoup(html,'html.parser'); rows={}; stamp='Publication date not supplied'
    m=re.search(r'Last updated\s*:\s*([A-Za-z]+\s+\d{1,2},\s+\d{4})',soup.get_text(' ',strip=True),re.I)
    if m: stamp=m.group(1)
    for table in soup.find_all('table'):
        header=None
        for tr in table.find_all('tr'):
            cells=[x.get_text(' ',strip=True) for x in tr.find_all(['td','th'],recursive=False)]
            if not cells: continue
            n=[normal(x) for x in cells]
            if 'country' in n and 'equityriskpremium' in n and 'corporatetaxrate' in n:
                spread=next((i for i,x in enumerate(n) if x in ('adjdefaultspread','defaultspread','ratingbaseddefaultspread')),None)
                if spread is not None: header=(n.index('country'),n.index('equityriskpremium'),n.index('corporatetaxrate'),spread)
                continue
            if header and len(cells)>max(header):
                name=cells[header[0]].split(' (updated')[0]; code=country_code(name)
                if code: rows[code]={'erp':percentage(cells[header[1]]),'tax':percentage(cells[header[2]]),'spread':percentage(cells[header[3]])}
    if not rows: raise ValueError('Country risk table schema changed')
    return rows,stamp

@lru_cache(maxsize=4)
def risk_table(day): return parse_risk(get(RISK).text)

@lru_cache(maxsize=4)
def us_yield(day):
    start=str(pd.Timestamp(day)-pd.Timedelta(days=14))[:10]
    data=pd.read_csv(StringIO(get(FRED,params={'id':'DGS10','cosd':start,'coed':day}).text))
    dates=pd.to_datetime(data.iloc[:,0],errors='coerce'); vals=pd.to_numeric(data['DGS10'],errors='coerce'); series=pd.Series(vals.values,index=dates).dropna().sort_index(); series=series[(series.index<=pd.Timestamp(day))&(series.index>=pd.Timestamp(start))]
    if series.empty: raise ValueError('No recent Treasury yield')
    return float(series.iloc[-1]),str(series.index[-1].date())

@lru_cache(maxsize=32)
def imf_series(indicator,code,day):
    raw=get(f'{IMF}/{indicator}/{code}').json()['values'][indicator][code]
    yr=int(day[:4]); out={int(k):float(v) for k,v in raw.items() if str(k).isdigit() and yr+2<=int(k)<=yr+5 and finite(v)}
    if len(out)<2: raise ValueError('Not enough medium-term IMF projections')
    return float(np.median(list(out.values()))),','.join(map(str,sorted(out)))

def derive(c,p,day=None):
    day=day or date.today().isoformat(); asof=c.get('price_date') or day
    country=country_code(c.get('country')); area=AREAS.get(c.get('currency')); industry=c.get('industry')
    values={k:None for k in KEYS}; sources={k:'Unavailable; analyst input required.' for k in KEYS}; context={'company_country':c.get('country') or 'Unverified','industry':industry or 'Unverified','currency_area':area or 'Unsupported','retrieved':day}; warnings=[]
    def put(k,v,s):
        if finite(v): values[k]=round(float(v),4); sources[k]=s
    # No network lookup without verified company country and currency area.
    risk=safe(lambda:risk_table(day)) if country or area else None
    if risk:
        rows,stamp=risk; local=rows.get(country,{})
        # Published table date is retained even if the latest edition is months old.
        put('erp',local.get('erp'),f'Damodaran country ERP ({country}; {stamp}); headquarters-country proxy, not geographic revenue weights. {RISK}')
        put('tax',local.get('tax'),f'Damodaran country corporate tax rate ({country}; {stamp}); statutory marginal-rate proxy. {RISK}')
        us=rows.get('USA',{}).get('spread')
        y=safe(lambda:us_yield(asof)) if area and finite(us) else None
    else: us=None; y=None
    inflation=safe(lambda:imf_series('PCPIPCH',area,day)) if area else None
    real=safe(lambda:imf_series('NGDP_RPCH',area,day)) if area else None
    if inflation: context['inflation_pct']=inflation[0]; context['inflation_years']=inflation[1]
    if real: context['real_gdp_growth_pct']=real[0]; context['real_gdp_years']=real[1]
    if y and finite(us):
        base=y[0]-us
        if area=='USA': put('rf',base,f'FRED DGS10 {y[0]:.2f}% ({y[1]}) minus US sovereign spread {us:.2f}% ({stamp}). https://fred.stlouisfed.org/series/DGS10')
        else:
            us_inf=safe(lambda:imf_series('PCPIPCH','USA',day))
            if inflation and us_inf:
                put('rf',100*((1+base/100)*(1+inflation[0]/100)/(1+us_inf[0]/100)-1),f'USD default-adjusted Treasury ({y[1]}) translated using IMF medium-term CPI ({area}: {inflation[0]:.2f}%, US: {us_inf[0]:.2f}%; forecast years {inflation[1]} / {us_inf[1]}). Nominal currency proxy, not observed local bond yield. {IMF}')
    if inflation and real:
        # Conservative policy: perpetual real growth at half projected medium-term real GDP, not full GDP.
        g=100*((1+inflation[0]/100)*(1+0.5*real[0]/100)-1)
        put('term',g,f'IMF {area} median CPI {inflation[0]:.2f}% and 50% of median real GDP growth {real[0]:.2f}% (years {inflation[1]} / {real[1]}). Model policy: mature firm grows at half economy real growth. {IMF}')
    if finite(c.get('effective_tax_pct')): context['company_effective_tax_pct']=c['effective_tax_pct']; context['company_effective_tax_source']=c.get('effective_tax_source','')
    if values['tax'] is None and finite(c.get('effective_tax_pct')):
        put('tax',c['effective_tax_pct'],c.get('effective_tax_source','Yahoo effective tax')+'; effective-rate fallback, not statutory marginal tax.')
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
    warnings+=['Estimates are starting points, not verified forecasts. Headquarters risk and selected peers may not reflect multinational exposures.']
    return {'values':values,'sources':sources,'context':context,'warnings':warnings}
