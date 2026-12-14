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

def implied_price_from_comps(c,table):
    valid=table[['EV/EBITDA','P/E','EV/Sales']]; m=valid.median().where(valid.count()>=2); nd=c['debt']-c['cash']; s=c['shares']
    return pd.Series({'EV/EBITDA':(m['EV/EBITDA']*c['ebitda']-nd)/s if c['ebitda']>0 else np.nan,'P/E':m['P/E']*c['net_income']/s if c['net_income']>0 else np.nan,'EV/Sales':(m['EV/Sales']*c['revenue']-nd)/s if c['revenue']>0 else np.nan})

def key_ratios(c):
    mc=c['price']*c['shares']; ev=mc+c['debt']-c['cash']; div=lambda n,d: n/d if d>0 else np.nan
    return pd.Series({'Market cap':mc,'Enterprise value':ev,'P/E':div(mc,c['net_income']),'EV/EBITDA':div(ev,c['ebitda']),'EV/Sales':div(ev,c['revenue']),'EBITDA margin':div(c['ebitda'],c['revenue']),'Net margin':div(c['net_income'],c['revenue']),'ROE (ending equity)':div(c['net_income'],c['equity']),'Net debt/EBITDA':div(c['debt']-c['cash'],c['ebitda'])})

def analyse(c,peers,a):
    a.validate(); ke=capm(a.rf,c['beta'],a.erp); w=wacc(c['price']*c['shares'],c['debt'],ke,a.kd,a.tax); nd=c['debt']-c['cash']; fcf=c['fcf0'] if 'fcf0' in c else c['ebit']*(1-a.tax)+c['da']-c['capex']+c['wc_cash']
    calc=lambda growth,rate=w,g=a.terminal: dcf(fcf,growth,rate,g,nd,c['shares'])
    d=calc(a.growth); s=sensitivity(fcf,a.growth,nd,c['shares'],[w+x for x in (-.01,-.005,0,.005,.01)],[a.terminal+x for x in (-.005,-.0025,0,.0025,.005)])
    t=comps_table(peers); imp=implied_price_from_comps(c,t)
    scenarios=pd.Series({name:calc(tuple(x+shift for x in a.growth))['value_per_share'] for name,shift in [('Bear',-.03),('Base',0),('Bull',.03)]})
    fn=lambda g:calc((g,)*5)['value_per_share']-c['price']
    try: reverse=brentq(fn,-.95,2.0)
    except ValueError: reverse=np.nan
    forecasts=pd.DataFrame({'FCFF growth':a.growth,'FCFF':d['fcf'],'Discount factor':1/(1+w)**np.arange(1,6),'PV of FCFF':d['pv_fcf']},index=pd.Index(range(1,6),name='Year'))
    return dict(ke=ke,wacc=w,dcf=d,sens=s,comps=t,implied=imp,ratios=key_ratios(c),scenarios=scenarios,reverse=reverse,forecasts=forecasts,fcf0=fcf)
