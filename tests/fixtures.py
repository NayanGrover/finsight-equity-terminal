import numpy as np
import pandas as pd

def synthetic_company(seed=7):
    rng=np.random.default_rng(seed); idx=pd.bdate_range(end='2026-12-04',periods=1260)
    h=pd.Series(100*np.exp(np.cumsum(rng.normal(.0004,.014,len(idx)))),index=idx,name='Adjusted close')
    return dict(ticker='SYNTH',name='SynthCo (fictional)',mode='synthetic',currency='USD',price=float(h.iloc[-1]),price_date=str(idx[-1].date()),fiscal_date='Fictional',shares=500e6,beta=1.1,debt=4e9,cash=3e9,revenue=20e9,ebitda=5e9,net_income=2.6e9,equity=14e9,fcf0=2.4e9,hist=h,news=[],source='Invented data from PDF guide; not real securities')

def synthetic_peers():
    return pd.DataFrame(dict(price=[80,120,60,95],shares=[400e6,300e6,700e6,350e6],debt=[3e9,2e9,6e9,1e9],cash=[2e9,1e9,2e9,2e9],ebitda=[4e9,3.5e9,7e9,3e9],net_income=[2.1e9,1.9e9,3e9,1.7e9],revenue=[16e9,12e9,30e9,11e9]),index=['PEER1','PEER2','PEER3','PEER4'])

