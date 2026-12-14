"""CLI: python terminal.py --offline or --ticker WMT --peers COST TGT KR BJ."""
import argparse
from pathlib import Path
import matplotlib.pyplot as plt
from data import synthetic_company,synthetic_peers,live_bundle
from valuation import Assumptions,analyse
from reports import charts,excel,tear_sheet

def main():
    p=argparse.ArgumentParser(); p.add_argument('--offline',action='store_true'); p.add_argument('--ticker',default='WMT'); p.add_argument('--peers',nargs='+',default=['COST','TGT','KR','BJ']); p.add_argument('--rf',type=float,default=.043); p.add_argument('--erp',type=float,default=.05); p.add_argument('--tax',type=float,default=.21); p.add_argument('--kd',type=float,default=.055); p.add_argument('--terminal-growth',type=float,default=.025); p.add_argument('--growth',type=float,nargs=5,default=[.08,.07,.06,.05,.04]); p.add_argument('--sources',default='Illustrative assumptions, not verified market inputs'); p.add_argument('--out',default='outputs'); args=p.parse_args()
    a=Assumptions(args.rf,args.erp,args.tax,args.kd,tuple(args.growth),args.terminal_growth,args.sources)
    c,peers=(synthetic_company(),synthetic_peers()) if args.offline else live_bundle(args.ticker,args.peers)
    r=analyse(c,peers,a); out=Path(args.out)/('offline' if args.offline else c['ticker']); out.mkdir(parents=True,exist_ok=True)
    fig,ff=charts(c,r); fig.savefig(out/'price.png',dpi=150); ff.savefig(out/'football_field.png',dpi=150); plt.close(fig); plt.close(ff)
    text=tear_sheet(c,r,a); (out/'tear_sheet.md').write_text(text,encoding='utf-8'); (out/'research_report.xlsx').write_bytes(excel(c,peers,r,a)); print(text); print(f'\nSaved to {out.resolve()}')
if __name__=='__main__': main()
