"""Pure valuation functions. All money inputs use full currency units, rates decimals."""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from scipy.optimize import brentq

@dataclass(frozen=True)
class Assumptions:
    rf: float = .043
    erp: float = .05
    tax: float = .21
    kd: float = .055
    growth: tuple = (.08,.07,.06,.05,.04)
    terminal: float = .025
    source: str = 'Illustrative assumptions; replace with dated inputs'
    def validate(self):
        vals = [self.rf,self.erp,self.tax,self.kd,self.terminal,*self.growth]
        if not all(np.isfinite(vals)) or not 0<=self.tax<1 or self.rf<0 or self.erp<0 or self.kd<0 or len(self.growth)!=5 or min(self.growth)<=-1 or self.terminal<=-1:
            raise ValueError('Invalid assumptions: five growth rates, finite rates, valid tax and growth required.')

def capm(rf,beta,erp): return rf+beta*erp

def wacc(mkt_cap,debt,cost_equity,cost_debt,tax):
    if mkt_cap<=0 or debt<0: raise ValueError('Invalid capital structure')
    return (mkt_cap*cost_equity+debt*cost_debt*(1-tax))/(mkt_cap+debt)

def dcf(fcf0,growth_path,wacc_,g,net_debt,shares):
    if not np.isfinite([fcf0,wacc_,g,net_debt,shares,*growth_path]).all() or fcf0<=0 or shares<=0 or not len(growth_path) or min(growth_path)<=-1 or wacc_<=max(g,0) or g<=-1:
        raise ValueError('DCF requires positive base FCFF and shares, valid growth and WACC > max(g,0).')
    fcf=fcf0*np.cumprod(1+np.array(growth_path)); years=np.arange(1,len(fcf)+1)
    pv=fcf/(1+wacc_)**years; tv=fcf[-1]*(1+g)/(wacc_-g); pvt=tv/(1+wacc_)**years[-1]
    ev=pv.sum()+pvt; eq=ev-net_debt
    return dict(fcf=fcf,pv_fcf=pv,terminal_value=tv,pv_terminal=pvt,enterprise_value=ev,equity_value=eq,value_per_share=eq/shares,tv_share_of_ev=pvt/ev)

def sensitivity(fcf0,growth,net_debt,shares,waccs,gs):
    return pd.DataFrame([[dcf(fcf0,growth,w,g,net_debt,shares)['value_per_share'] if w>max(0,g) else np.nan for g in gs] for w in waccs],index=pd.Index(waccs,name='WACC'),columns=pd.Index(gs,name='Terminal growth'))

def comps_table(peers):
    p=peers.copy(); mc=p.price*p.shares; ev=mc+p.debt-p.cash
    return pd.DataFrame({'Market cap':mc,'Enterprise value':ev,'EV/EBITDA':ev.where(ev>0)/p.ebitda.where(p.ebitda>0),'P/E':mc/p.net_income.where(p.net_income>0),'EV/Sales':ev.where(ev>0)/p.revenue.where(p.revenue>0)})

def value(c,k):
    v=c.get(k)
    return float(v) if v is not None and np.isfinite(v) else np.nan

def implied_price_from_comps(c,table):
    valid=table[['EV/EBITDA','P/E','EV/Sales']]; m=valid.median().where(valid.count()>=2)
    nd=value(c,'debt')-value(c,'cash'); s=value(c,'shares')
    return pd.Series({'EV/EBITDA':(m['EV/EBITDA']*value(c,'ebitda')-nd)/s if value(c,'ebitda')>0 and s>0 else np.nan,'P/E':m['P/E']*value(c,'net_income')/s if value(c,'net_income')>0 and s>0 else np.nan,'EV/Sales':(m['EV/Sales']*value(c,'revenue')-nd)/s if value(c,'revenue')>0 and s>0 else np.nan})

def key_ratios(c):
    v=lambda k:value(c,k); mc=v('price')*v('shares'); ev=mc+v('debt')-v('cash'); div=lambda n,d: n/d if d>0 else np.nan
    return pd.Series({'Market cap':mc,'Enterprise value':ev,'P/E':div(mc,v('net_income')),'EV/EBITDA':div(ev,v('ebitda')) if ev>0 else np.nan,'EV/Sales':div(ev,v('revenue')) if ev>0 else np.nan,'EBITDA margin':div(v('ebitda'),v('revenue')),'Net margin':div(v('net_income'),v('revenue')),'ROE (ending equity)':div(v('net_income'),v('equity')),'Net debt/EBITDA':div(v('debt')-v('cash'),v('ebitda'))})

def analyse(c,peers,a,allow_missing=False):
    if not allow_missing: a.validate()
    else:
        # Missing parameters remain NaN; finite supplied inputs still require valid bounds.
        if len(a.growth)!=5 or (np.isfinite(a.tax) and not 0<=a.tax<1): raise ValueError("Invalid growth or tax assumption")
    v=lambda k:value(c,k); mc=v('price')*v('shares'); ke=capm(a.rf,v('beta'),a.erp); nd=v('debt')-v('cash'); w=wacc(mc,v('debt'),ke,a.kd,a.tax) if mc>0 and v('debt')>=0 else np.nan
    fcf=v('fcf0') if 'fcf0' in c else v('ebit')*(1-a.tax)+v('da')-v('capex')+v('wc_cash')
    t=comps_table(peers); imp=implied_price_from_comps(c,t); ws=[w+x for x in (-.01,-.005,0,.005,.01)]; gs=[a.terminal+x for x in (-.005,-.0025,0,.0025,.005)]
    calc=lambda growth,rate=w,g=a.terminal: dcf(fcf,growth,rate,g,nd,v('shares'))
    problem=''; reverse=np.nan
    try: d=calc(a.growth)
    except ValueError as exc:
        missing=[k for k in ('shares','beta','debt','cash','ebit','da','capex','wc_cash') if not np.isfinite(v(k)) and not (k in ('ebit','da','capex','wc_cash') and 'fcf0' in c)]
        missing += [k for k,x in [('risk-free rate',a.rf),('equity risk premium',a.erp),('cost of debt',a.kd),('tax rate',a.tax),('terminal growth',a.terminal),('forecast growth/fade',a.growth[0])] if not np.isfinite(x)]
        problem='DCF unavailable: '+('missing '+', '.join(missing) if missing else str(exc))
        d=dict(fcf=np.full(5,np.nan),pv_fcf=np.full(5,np.nan),terminal_value=np.nan,pv_terminal=np.nan,enterprise_value=np.nan,equity_value=np.nan,value_per_share=np.nan,tv_share_of_ev=np.nan)
    if not problem:
        s=sensitivity(fcf,a.growth,nd,v('shares'),ws,gs)
        fn=lambda g:calc((g,)*5)['value_per_share']-v('price')
        try: reverse=brentq(fn,-.95,2.0)
        except ValueError: pass
    else: s=pd.DataFrame(np.nan,index=pd.Index(ws,name='WACC'),columns=pd.Index(gs,name='Terminal growth'))
    scenarios={}
    for name,shift in [('Bear',-.03),('Base',0),('Bull',.03)]:
        try: scenarios[name]=calc(tuple(x+shift for x in a.growth))['value_per_share']
        except ValueError: scenarios[name]=np.nan
    forecasts=pd.DataFrame({'FCFF growth':a.growth,'FCFF':d['fcf'],'Discount factor':1/(1+w)**np.arange(1,6),'PV of FCFF':d['pv_fcf']},index=pd.Index(range(1,6),name='Year'))
    return dict(ke=ke,wacc=w,dcf=d,sens=s,comps=t,implied=imp,ratios=key_ratios(c),scenarios=pd.Series(scenarios),reverse=reverse,forecasts=forecasts,fcf0=fcf,dcf_issue=problem)
