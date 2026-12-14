"""Run once after deploying. Checks actual Render / Yahoo data without local dependencies."""
import json, sys, urllib.request, urllib.error
BASE='https://finsight-equity-terminal.onrender.com'
CASES=[('RELIANCE.NS',[]),('ASIANPAINT.NS',[]),('ASIANPAINT.BO',[]),('ASIANPAINT.NS',['BERGEPAINT.NS','INDIGOPNTS.NS','KANSAINER.NS']),('MARUTI.NS',[]),('AAPL',[]),('MSFT',[]),('SHEL.L',[]),('SAP.DE',[])]
def request(path,body=None):
    req=urllib.request.Request(BASE+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=240) as r: return json.load(r)
    except urllib.error.HTTPError as e: return {'http_status':e.code,'detail':e.read().decode(errors='replace')}
    except Exception as e: return {'detail':str(e)}
health=request('/api/health'); print('API:',health,flush=True)
if health.get('version')!='4.7': sys.exit('Deploy version 4.7 before running the live check.')
print('Name search:',request('/api/search?q=Asian%20Paints'),flush=True)
results=[]
for ticker,peers in CASES:
    r=request('/api/research',{'ticker':ticker,'peers':peers})
    fields=['currency','reporting_currency','fiscal_date','price_date','price','revenue','ebitda','net_income','debt','cash','shares','beta','ebit','da','capex','wc_cash','data_warnings','peer_issues','field_sources','adaptive','peer_selection','detail','http_status']
    item={'ticker':ticker,**{k:r.get(k) for k in fields}}; results.append(item)
    print(json.dumps(item,ensure_ascii=True),flush=True)
    with open('finsight_live_check.json','w',encoding='utf-8') as f: json.dump(results,f,indent=2)
print('Saved finsight_live_check.json. This report identifies every unavailable field for the selected tickers.')
