from io import BytesIO
from types import SimpleNamespace
import pandas as pd
import pytest
from openpyxl import Workbook
import adaptive
from test_adaptive import company, RISK_HTML
from test_live_data import Ticker
from valuation import Assumptions, analyse
from data import live_bundle
import sys

@pytest.fixture(autouse=True)
def clear_caches():
    for f in (adaptive.risk_table,adaptive.imf_series,adaptive.us_yield,adaptive.wb_series): f.cache_clear()
    yield
    for f in (adaptive.risk_table,adaptive.imf_series,adaptive.us_yield,adaptive.wb_series): f.cache_clear()

def test_risk_workbook_alternative_header(monkeypatch):
    w=Workbook(); s=w.active; s.append(['Country','Rating-based Default Spread','Total Equity Risk Premium','Corporate Tax Rate']); s.append(['United States',.0023,.0459,.25]); s.append(['India',.0187,.0708,.2517]); b=BytesIO(); w.save(b)
    def get(url,**kw):
        if url==adaptive.RISK: raise RuntimeError('HTML blocked')
        return SimpleNamespace(content=b.getvalue())
    monkeypatch.setattr(adaptive,'get',get)
    r,src=adaptive.risk_table('2026-12-14'); assert r['IND']['erp']==pytest.approx(7.08); assert '.xlsx' in src

def test_datamapper_v1_after_v2_failure(monkeypatch):
    def get(url,**kw):
        if '/v2/' in url: raise RuntimeError('v2 unavailable')
        return SimpleNamespace(json=lambda:{'values':{'PCPIPCH':{'IND':{'2028':'4.2','2029':4.0,'2030':None,'2031':4.1}}}})
    monkeypatch.setattr(adaptive,'get',get)
    v,y,src=adaptive.imf_series('PCPIPCH','IND','2026-12-14'); assert v==pytest.approx(4.1) and '/v1' in src

def test_sdmx_alternative_host(monkeypatch):
    def get(url,**kw):
        if 'api.imf.org' not in url: raise RuntimeError('DataMapper blocked')
        return SimpleNamespace(text='COUNTRY,INDICATOR,TIME_PERIOD,OBS_VALUE\nIND,NGDP_RPCH,2028,6\nIND,NGDP_RPCH,2029,6.2\nIND,NGDP_RPCH,2030,6.1\n')
    monkeypatch.setattr(adaptive,'get',get)
    v,y,src=adaptive.imf_series('NGDP_RPCH','IND','2026-12-14'); assert v==pytest.approx(6.1) and 'api.imf.org' in src

def test_world_bank_fallback_restores_missing_four_and_dcf(monkeypatch):
    def get(url,**kw):
        if url==adaptive.RISK: return SimpleNamespace(text=RISK_HTML)
        if url==adaptive.FRED: return SimpleNamespace(text='observation_date,DGS10\n2026-12-11,4.25\n')
        if 'api.worldbank.org' in url:
            vals=([4,4.2,4.1,4.3,4.0] if 'IND/indicator/FP.' in url else [6,6.1,6.2,6,6.3] if 'IND/indicator/NY.' in url else [2.0,2.1,2.2,2.3,2.0]); return SimpleNamespace(json=lambda:[{},[{'date':str(y),'value':v} for y,v in zip(range(2021,2026),vals)]])
        raise RuntimeError('IMF unreachable')
    monkeypatch.setattr(adaptive,'get',get); monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Ticker))
    c,p=live_bundle('AAA.NS',[]); c.update(company(country=None,growth=6.47,interest=6.04),ticker='AAA.NS',price_date='2026-12-11')
    a=adaptive.derive(c,p,'2026-12-14'); v=a['values']; assert all(x is not None for x in v.values()); assert 'listing-market' in a['sources']['erp']; assert 'World Bank historical' in a['sources']['term']; assert 'World Bank historical' in a['sources']['rf']; assert v['tax']==23
    path=tuple((v['growth']-i*v['fade'])/100 for i in range(5)); r=analyse(c,p,Assumptions(v['rf']/100,v['erp']/100,v['tax']/100,v['kd']/100,path,v['term']/100)); assert r['dcf']['value_per_share']>0

def test_world_bank_rejects_stale_data(monkeypatch):
    monkeypatch.setattr(adaptive,'get',lambda *a,**k:SimpleNamespace(json=lambda:[{},[{'date':str(y),'value':4} for y in (2019,2020,2021)]]))
    with pytest.raises(ValueError): adaptive.wb_series('PCPIPCH','IND','2026-12-14')

def test_fred_text_fallback(monkeypatch):
    def get(url,**kw):
        if url==adaptive.FRED: raise RuntimeError('CSV blocked')
        return SimpleNamespace(text='DATE VALUE\n2026-12-11   4.25\n2026-12-15  4.20\n')
    monkeypatch.setattr(adaptive,'get',get); assert adaptive.us_yield('2026-12-14')==(4.25,'2026-12-11')
