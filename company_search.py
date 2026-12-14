"""On-demand Yahoo equity lookup. No bundled company directory."""
import threading,time
from collections import OrderedDict
from data import ticker_symbol
_cache=OrderedDict(); _lock=threading.Lock(); _slots=threading.BoundedSemaphore(2)

def lookup(query):
    query=' '.join(query.split())
    if not 2<=len(query)<=100: raise ValueError('Enter at least two characters (maximum 100).')
    key=query.casefold()
    with _lock:
        entry=_cache.get(key)
        if entry and time.monotonic()-entry[0]<300: return entry[1]
    if not _slots.acquire(blocking=False): raise RuntimeError('Search is busy. Try again shortly.')
    try:
        import yfinance as yf
        quotes=yf.Search(query,max_results=15,news_count=0,lists_count=0,enable_fuzzy_query=True,timeout=10).quotes
        results=[]; seen=set()
        for q in quotes or []:
            if not isinstance(q,dict) or q.get('quoteType')!='EQUITY': continue
            try: symbol=ticker_symbol(q.get('symbol') or '')
            except (ValueError,TypeError,AttributeError): continue
            if symbol in seen: continue
            seen.add(symbol)
            results.append({'symbol':symbol,'name':str(q.get('longname') or q.get('shortname') or symbol)[:160], 'exchange':str(q.get('exchDisp') or q.get('exchange') or '')[:80]})
            if len(results)>=12: break
        with _lock:
            _cache[key]=(time.monotonic(),results); _cache.move_to_end(key)
            while len(_cache)>128: _cache.popitem(last=False)
        return results
    finally: _slots.release()
