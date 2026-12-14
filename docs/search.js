/* Live name/ticker autocomplete, powered by the existing FinSight API. */
(()=>{
 const form=document.getElementById('search'), target=document.getElementById('ticker'), peer=document.getElementById('peer-tickers'), preset=document.getElementById('preset');
 function attach(input,multi){
  const wrap=document.createElement('div');wrap.className='lookup-wrap';input.parentNode.insertBefore(wrap,input);wrap.appendChild(input);
  const list=document.createElement('div');list.className='lookup-menu';list.id=input.id+'-suggestions';list.hidden=true;list.setAttribute('role','listbox');wrap.appendChild(list);
  input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');input.setAttribute('aria-controls',list.id);input.setAttribute('aria-expanded','false');input.autocomplete='off';input.spellcheck=false;
  let timer,controller,seq=0,items=[],active=-1;
  const token=()=> (multi?input.value.split(',').at(-1):input.value).trim();
  const hide=()=>{list.hidden=true;input.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant');active=-1};
  const cancel=()=>{clearTimeout(timer);controller?.abort();seq++;items=[];hide()};
  const open=()=>{list.hidden=false;input.setAttribute('aria-expanded','true')};
  function message(t){items=[];active=-1;list.replaceChildren();const d=document.createElement('div');d.className='lookup-message';d.textContent=t;list.appendChild(d);open()}
  function choose(q){cancel();if(multi){let parts=input.value.split(',');parts.pop();parts=parts.map(x=>x.trim()).filter(Boolean);if(!parts.includes(q.symbol))parts.push(q.symbol);input.value=parts.join(', ')}else{if(input.dataset.selected!==q.symbol){preset.value='custom';peer.value=''}input.value=q.name;input.dataset.selected=q.symbol;input.title=q.symbol+" · "+q.name}input.focus()}
  function focusItem(i){active=i;[...list.children].forEach((e,j)=>e.setAttribute('aria-selected',String(i===j)));if(i>=0){input.setAttribute('aria-activedescendant',list.children[i].id);list.children[i].scrollIntoView({block:'nearest'})}}
  function render(results){items=results;active=-1;list.replaceChildren();if(!items.length){message('No matching listed equities. Try another name or ticker.');return}items.forEach((q,i)=>{const option=document.createElement('div');option.className='lookup-option';option.id=list.id+'-'+i;option.setAttribute('role','option');option.setAttribute('aria-selected','false');const name=document.createElement('strong');name.textContent=q.name;const details=document.createElement('small');details.textContent=q.symbol+(q.exchange?' · '+q.exchange:'');option.append(name,details);option.addEventListener('pointerdown',e=>{e.preventDefault();choose(q)});list.appendChild(option)});open()}
  input.addEventListener('input',()=>{if(!multi){delete input.dataset.selected;input.title='';preset.value='custom';peer.value=''}cancel();const q=token();if(q.length<2)return;message('Searching Yahoo Finance…');const stamp=seq;timer=setTimeout(async()=>{controller=new AbortController();let timeout=setTimeout(()=>controller.abort(),25000);try{const response=await fetch(apiBase()+'/api/search?q='+encodeURIComponent(q),{signal:controller.signal});if(!response.ok)throw Error('Search unavailable');const data=await response.json();if(stamp===seq&&document.activeElement===input)render(data.results||[])}catch(e){if(stamp===seq&&document.activeElement===input)message('Search unavailable. Retry or enter a ticker directly.')}finally{clearTimeout(timeout)}},350)});
  input.addEventListener('keydown',e=>{if(e.key==='Escape'){cancel();return}if(list.hidden||!items.length)return;if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();focusItem(active<0?(e.key==='ArrowDown'?0:items.length-1):(active+(e.key==='ArrowDown'?1:items.length-1)+items.length)%items.length)}else if(e.key==='Enter'){e.preventDefault();choose(items[active<0?0:active])}});
  input.addEventListener('blur',cancel);preset.addEventListener('change',()=>{cancel();if(!multi){input.dataset.selected=input.value;input.title=''}});
  form.addEventListener('submit',e=>{cancel();if(!multi&&!input.dataset.selected&&/\s/.test(input.value.trim())){e.preventDefault();e.stopImmediatePropagation();input.focus();message('Choose a matching company from the suggestions, or enter its ticker.')}} ,true);
 }
 attach(target,false);attach(peer,true);
})();
