import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
import pytest
from valuation import *
from data import live_bundle,row
from fixtures import synthetic_company,synthetic_peers
from reports import excel,tear_sheet,charts
from io import BytesIO
from openpyxl import load_workbook

def setup(): return synthetic_company(),synthetic_peers(),Assumptions()
def test_dcf_hand():
    d=dcf(100,[.1,.05],.1,.02,20,10); expected=(110/1.1+115.5/1.1**2+115.5*1.02/(.1-.02)/1.1**2-20)/10
    assert d['value_per_share']==pytest.approx(expected)
def test_wacc(): assert wacc(80,20,.1,.05,.25)==pytest.approx(.0875)
def test_capm(): assert capm(.04,1.2,.05)==pytest.approx(.10)
@pytest.mark.parametrize('w,g',[(.02,.02),(.01,.02),(0,0)])
def test_invalid_terminal(w,g):
    with pytest.raises(ValueError): dcf(100,[.1],w,g,0,10)
def test_debt_bridge(): assert dcf(100,[.1],.1,.02,0,10)['equity_value']-dcf(100,[.1],.1,.02,500,10)['equity_value']==pytest.approx(500)
def test_sensitivity():
    c,p,a=setup(); s=analyse(c,p,a)['sens']; assert (s.diff(axis=0).iloc[1:]<0).all().all(); assert (s.diff(axis=1).iloc[:,1:]>0).all().all()
def test_scenario_order():
    c,p,a=setup(); x=analyse(c,p,a)['scenarios']; assert x.Bear<x.Base<x.Bull

def test_reverse():
    c,p,a=setup(); r=analyse(c,p,a); x=dcf(r['fcf0'],[r['reverse']]*5,r['wacc'],a.terminal,c['debt']-c['cash'],c['shares']); assert x['value_per_share']==pytest.approx(c['price'])
def test_invalid_peer_earnings():
    p=synthetic_peers(); p.loc['PEER1','net_income']=-1; assert np.isnan(comps_table(p).loc['PEER1','P/E'])
def test_peer_median():
    c,p,a=setup(); p.loc['PEER1','price']=1e10; tab=comps_table(p); assert implied_price_from_comps(c,tab)['P/E']==pytest.approx(tab['P/E'].median()*c['net_income']/c['shares'])
def test_missing_row():
    with pytest.raises(ValueError): row(pd.DataFrame(),['Cash'],2025)
def test_peer_validation():
    with pytest.raises(ValueError): live_bundle('WMT',['WMT','A','B','C'])
def test_excel():
    c,p,a=setup(); r=analyse(c,p,a); w=load_workbook(BytesIO(excel(c,p,r,a)),data_only=True); assert len(w.sheetnames)==12 and 'Assumption audit' in w.sheetnames; assert w['Sensitivity'].max_row==6; assert w['Inputs']['B4'].value=='synthetic'
def test_tear_sheet():
    c,p,a=setup(); assert 'SYNTHETIC' in tear_sheet(c,analyse(c,p,a),a)
def test_charts():
    c,p,a=setup(); f,g=charts(c,analyse(c,p,a)); assert len(f.axes[0].lines)==3; assert len(g.axes[0].patches)==3
