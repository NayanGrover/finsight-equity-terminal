"""Never make network calls in the offline regression suite."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
import adaptive
@pytest.fixture(autouse=True)
def block_macro_network(monkeypatch):
    def denied(*a,**kw): raise RuntimeError('Network intentionally disabled during tests')
    monkeypatch.setattr(adaptive,'get',denied)
