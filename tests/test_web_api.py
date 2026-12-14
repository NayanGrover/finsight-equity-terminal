import sys,json,subprocess,shutil
from pathlib import Path
from io import BytesIO
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from test_live_data import Ticker
from types import SimpleNamespace
from valuation import analyse,Assumptions
from data import live_bundle
import server

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setitem(sys.modules,'yfinance',SimpleNamespace(Ticker=Ticker))
    server.cache.clear()
    return TestClient(server.app)

def test_root(client):
    r=client.get('/'); assert r.status_code==200 and 'Load company' in r.text and 'SYNTH' not in r.text
    assert client.get('/engine.js').status_code==200
    assert client.get('/api/health').json()['status']=='ok'

def test_research_and_report(client):
    r=client.post('/api/research',json={'ticker':'AAA.NS','peers':['BBB','CCC.L']}); assert r.status_code==200,r.text
    c=r.json(); assert c['currency']=='INR' and c['price']==100 and c['peers'][1]['currency']=='GBP'
    assert client.post('/api/research',json={'ticker':'AAA.NS','peers':['BBB','CCC.L']}).json()['snapshot']==c['snapshot']
    a=dict(snapshot=c['snapshot'],rf=4.3,erp=5,kd=5.5,tax=21,term=2.5,growth=8,fade=1)
    r=client.post('/api/report',json=a); assert r.status_code==200,r.text
    w=load_workbook(BytesIO(r.content),data_only=True); assert ('Currency','INR') in list(w['DCF'].values)
    server.cache.clear(); assert client.post('/api/report',json=a).status_code==410

def test_no_fake_data(client):
    assert client.post('/api/research',json={'ticker':'BAD'}).status_code==422
    assert client.post('/api/research',json={'ticker':'AAA.NS','peers':['AAA.NS']}).status_code==422

def test_cors(client):
    r=client.options('/api/research',headers={'Origin':'https://nayangrover.github.io','Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'content-type'})
    assert r.headers['access-control-allow-origin']=='https://nayangrover.github.io'

@pytest.mark.skipif(not shutil.which('node'),reason='Node.js not installed')
def test_browser_python_parity(client):
    c=client.post('/api/research',json={'ticker':'AAA.NS','peers':['BBB','CCC.L']}).json()
    p=Path(__file__).resolve().parents[1]/'docs'/'engine.js'
    code=f"const e=require({json.dumps(str(p))});const c=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(e.analyse(c,e.defaults)))"
    b=json.loads(subprocess.check_output(['node','-e',code],input=json.dumps(c).encode()))
    target,peers=live_bundle('AAA.NS',['BBB','CCC.L']); r=analyse(target,peers,Assumptions())
    assert b['base']['price']==pytest.approx(r['dcf']['value_per_share']); assert b['w']==pytest.approx(r['wacc']); assert b['reverse']==pytest.approx(r['reverse']); assert b['implied']['P/E']==pytest.approx(r['implied']['P/E']); assert b['fcf0']==pytest.approx(r['fcf0'])
