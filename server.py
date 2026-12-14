"""FinSight API and same-origin web host; no Streamlit. Yahoo requests run server-side."""
import json, logging, threading, time, uuid
from pathlib import Path
from collections import OrderedDict
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from data import live_bundle, ticker_symbol
from valuation import Assumptions, analyse
from reports import excel
from company_search import lookup
from adaptive import derive, KEYS

app = FastAPI(title='FinSight Equity API', version='4.6')
app.add_middleware(CORSMiddleware, allow_origins=['https://nayangrover.github.io'], allow_methods=['GET','POST'], allow_headers=['Content-Type'])
TTL=900
MAX_CACHE=24
cache=OrderedDict()
lock=threading.Lock()
# Limit concurrent upstream requests on a small free server.
upstream=threading.BoundedSemaphore(2)

class ResearchRequest(BaseModel):
    ticker: str=Field(min_length=1,max_length=30)
    peers: list[str]=Field(default_factory=list,max_length=6)

class ReportRequest(BaseModel):
    snapshot: str=Field(min_length=32,max_length=32)
    rf: float|None=Field(default=None,ge=0,le=30)
    erp: float|None=Field(default=None,ge=0,le=30)
    kd: float|None=Field(default=None,ge=0,le=40)
    tax: float|None=Field(default=None,ge=0,le=70)
    term: float|None=Field(default=None,ge=-10,le=15)
    growth: float|None=Field(default=None,ge=-50,le=100)
    fade: float|None=Field(default=None,ge=-30,le=30)

@app.get('/api/health')
def health(): return {'status':'ok','version':'4.6','provider':'Yahoo Finance via yfinance'}

@app.get('/api/search')
def search(q: str=Query(min_length=2,max_length=100)):
    try: return {'results':lookup(q)}
    except ValueError as exc: raise HTTPException(422,str(exc)) from exc
    except Exception as exc:
        logging.warning('Yahoo search failed: %s',type(exc).__name__)
        raise HTTPException(502,'Yahoo company search is temporarily unavailable. Retry or enter the ticker directly.') from exc

def clean_cache():
    for k in list(cache):
        if time.monotonic()-cache[k][0]>TTL: cache.pop(k)

def serialize(c,p,snapshot):
    result={k:v for k,v in c.items() if k!='hist'}
    result['history']=[{'date':str(d.date()),'price':float(v)} for d,v in c['hist'].items()]
    result['peers']=json.loads(p.reset_index().to_json(orient='records'))
    result['snapshot']=snapshot
    return result

@app.post('/api/research')
def research(req: ResearchRequest):
    try:
        ticker=ticker_symbol(req.ticker); peers=tuple(ticker_symbol(x) for x in req.peers)
        if ticker in peers or len(set(peers))!=len(peers): raise ValueError('Peers must be distinct and exclude the target.')
    except ValueError as e: raise HTTPException(422,str(e)) from e
    key=(ticker,peers)
    with lock:
        clean_cache()
        for snapshot,(_,k,c,p) in cache.items():
            if k==key: return serialize(c,p,snapshot)
    if not upstream.acquire(blocking=False): raise HTTPException(503,'The research server is busy. Please retry shortly.')
    try:
        c,p=live_bundle(ticker,peers)
        try: c['adaptive']=derive(c,p)
        except Exception:
            logging.exception('Adaptive assumptions could not be derived for %s',ticker)
            c['adaptive']={'values':dict.fromkeys(KEYS),'sources':dict.fromkeys(KEYS,'Automatic source unavailable; analyst input required.'),'context':{},'warnings':['Automatic estimation unavailable. Market data and ratios remain available.']}
    except ValueError as e: raise HTTPException(422,str(e)) from e
    except Exception as e:
        logging.exception('Yahoo request failed for %s',ticker)
        raise HTTPException(502,'Yahoo Finance could not supply the requested data. Check the ticker or retry; no substitute data is used.') from e
    finally: upstream.release()
    snapshot=uuid.uuid4().hex
    with lock:
        clean_cache(); cache[snapshot]=(time.monotonic(),key,c,p)
        while len(cache)>MAX_CACHE: cache.popitem(last=False)
    return serialize(c,p,snapshot)

@app.post('/api/report')
def report(req: ReportRequest):
    with lock:
        clean_cache(); item=cache.get(req.snapshot)
    if item is None: raise HTTPException(410,'Research snapshot expired. Load the company again before exporting.')
    _,_,c,p=item
    auto=c.get('adaptive',{}); defaults=auto.get('values',{}); sources=auto.get('sources',{}); used={k:getattr(req,k) for k in KEYS}
    labels={k:('Unavailable' if v is None else sources.get(k,'Automatic estimate') if defaults.get(k) is not None and abs(v-defaults[k])<1e-7 else 'Analyst override') for k,v in used.items()}
    to_rate=lambda x: x/100 if x is not None else float('nan')
    path=tuple(to_rate(req.growth)-i*to_rate(req.fade) for i in range(5))
    a=Assumptions(to_rate(req.rf),to_rate(req.erp),to_rate(req.tax),to_rate(req.kd),path,to_rate(req.term),'; '.join(f'{k}: {v}' for k,v in labels.items()))
    try: body=excel(c,p,analyse(c,p,a,allow_missing=True),a)
    except ValueError as e: raise HTTPException(422,str(e)) from e
    return Response(body,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':f'attachment; filename="{c["ticker"]}_research.xlsx"'})

app.mount('/',StaticFiles(directory=Path(__file__).parent/'docs',html=True),name='dashboard')
