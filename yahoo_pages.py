"""Secondary Yahoo source: read public annual statement tables on demand.
No financial numbers or company-specific mappings are stored here.
Only explicit annual dates, currency and display units are accepted.
"""
import re
from urllib.parse import quote
from datetime import datetime
import pandas as pd
from bs4 import BeautifulSoup

PATHS={'inc':'financials','bs':'balance-sheet','cf':'cash-flow'}

def cell_value(s):
    s=s.strip().replace('−','-').replace(',','').replace('\u00a0','').replace(' ','')
    if s.startswith('(') and s.endswith(')'): s='-'+s[1:-1]
    if not re.fullmatch(r'-?\d+(?:\.\d+)?',s): return None
    return float(s)

def header_date(s):
    for fmt in ('%m/%d/%Y','%Y-%m-%d','%b %d, %Y','%B %d, %Y'):
        try: return pd.Timestamp(datetime.strptime(s.strip(),fmt))
        except ValueError: pass
    return None

def parse_statement(html):
    soup=BeautifulSoup(html,'html.parser')
    text=soup.get_text(' ',strip=True)
    m=re.search(r'\bCurrency in ([A-Z]{3})\s+All numbers in (thousands|millions|billions|units)\b',text,re.I)
    if not m: raise ValueError('Yahoo statement currency/display units missing')
    currency=m.group(1).upper(); scale={'thousands':1e3,'millions':1e6,'billions':1e9,'units':1}[m.group(2).lower()]
    # Yahoo has used native tables, ARIA rows, and div.row financial grids.
    # Match the entire annual header, then require equal cell counts.
    candidates=[]
    for r in soup.select('tr, [role="row"], div.row, div[data-test="fin-row"]'):
        cells=r.find_all(['td','th'],recursive=False) or r.select(':scope > [role="cell"], :scope > [role="columnheader"], :scope > [role="rowheader"]') or r.find_all('div',recursive=False)
        vals=[x.get_text(' ',strip=True) for x in cells]
        if len(vals)>=2: candidates.append(vals)
    # Some layouts use a separate div for the column header.
    for r in soup.select('div.tableHeader, div.table-header, div[data-test="fin-header"]'):
        vals=[x.get_text(' ',strip=True) for x in r.find_all('div',recursive=False)]
        if len(vals)>=2: candidates.insert(0,vals)
    for hdr in candidates:
        if hdr[0].strip().lower() not in ('breakdown','period ending','fiscal year end','fiscal year'): continue
        dates=[header_date(x) for x in hdr[1:]]
        annual=[d for d in dates if d is not None]
        if len(annual)<2 or any(not 300<abs((a-b).days)<430 for a,b in zip(annual,annual[1:])): continue
        records={}; conflicts=set()
        for row in candidates:
            if len(row)!=len(hdr) or row==hdr: continue
            label=row[0].strip()
            if not label or label.lower() in ('breakdown','period ending','fiscal year end','fiscal year'): continue
            for d,s in zip(dates,row[1:]):
                if d is None: continue
                v=cell_value(s)
                if v is None: continue
                key=(label,d)
                if key in records and records[key]!=v*scale: conflicts.add(key)
                records[key]=v*scale
        for key in conflicts: records.pop(key,None)
        if records:
            out=pd.DataFrame({d:{k:v for (k,dt),v in records.items() if dt==d} for d in annual})
            return out,currency
    raise ValueError('No unambiguous annual statement table in Yahoo response')

def fetch_statement(t,ticker,group):
    url=f'https://finance.yahoo.com/quote/{quote(ticker,safe="")}/{PATHS[group]}/'
    response=t._data.get(url,timeout=12)
    if response.status_code!=200: raise ValueError(f'Yahoo statement page HTTP {response.status_code}')
    frame,currency=parse_statement(response.text)
    return frame,currency,url
