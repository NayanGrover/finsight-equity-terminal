"""CLI: python terminal.py --ticker WMT --peers COST TGT KR BJ.
Automatic assumptions mirror the web terminal; overrides are decimal rates.
"""
import argparse
from pathlib import Path
import matplotlib.pyplot as plt
from data import live_bundle
from adaptive import derive
from valuation import Assumptions,analyse
from reports import charts,excel,tear_sheet

def main():
    p=argparse.ArgumentParser(); p.add_argument('--ticker',required=True); p.add_argument('--peers',nargs='*',default=[])
    for key in ('rf','erp','tax','kd','terminal-growth'): p.add_argument('--'+key,type=float)
    p.add_argument('--growth',type=float,nargs=5); p.add_argument('--sources',default='Analyst-provided override'); p.add_argument('--out',default='outputs'); args=p.parse_args()
    c,peers=live_bundle(args.ticker,args.peers); auto=derive(c,peers); c['adaptive']=auto; v=auto['values']; source=auto['sources']; applied={}
    def get(key,override):
        applied[key]=args.sources if override is not None else source[key]
        return override if override is not None else v[key]/100 if v[key] is not None else float('nan')
    rf,erp,tax,kd,term=(get(k,x) for k,x in [('rf',args.rf),('erp',args.erp),('tax',args.tax),('kd',args.kd),('term',args.terminal_growth)])
    if args.growth is not None:
        path=tuple(args.growth); applied['growth']=args.sources
    else:
        start,fade=get('growth',None),get('fade',None); path=tuple(start-i*fade for i in range(5))
    a=Assumptions(rf,erp,tax,kd,path,term,'; '.join(k+': '+s for k,s in applied.items()))
    r=analyse(c,peers,a,allow_missing=True); out=Path(args.out)/c['ticker']; out.mkdir(parents=True,exist_ok=True)
    fig,ff=charts(c,r); fig.savefig(out/'price.png',dpi=150); ff.savefig(out/'football_field.png',dpi=150); plt.close(fig); plt.close(ff)
    text=tear_sheet(c,r,a); (out/'tear_sheet.md').write_text(text,encoding='utf-8'); (out/'research_report.xlsx').write_bytes(excel(c,peers,r,a)); print(text); print(f'\nSaved to {out.resolve()}')
if __name__=='__main__': main()
