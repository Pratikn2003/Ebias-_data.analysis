const $ = (s, r = document) => r.querySelector(s);
let META = {}, cur = 'overview';
const api = async (u, o = {}) => {
  const headers = new Headers(o.headers || {});
  if (!['GET', 'HEAD', 'OPTIONS'].includes((o.method || 'GET').toUpperCase())) {
    headers.set('X-CSRFToken', $('meta[name="csrf-token"]').content);
  }
  const r = await fetch('/api/v1/' + u, {...o, headers});
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).error || m } catch {} throw new Error(m) }
  return r.json();
};
const qs = () => `from=${$('#from').value}&to=${$('#to').value}&branch=${$('#branch').value}`;
const money = v => v == null ? 'N/A' : new Intl.NumberFormat('en', {style: 'currency', currency: META.currency, maximumFractionDigits: 0}).format(v);
const pct = v => v == null ? 'N/A' : v.toFixed(1) + '%';
const num = v => v == null ? 'N/A' : new Intl.NumberFormat('en').format(Math.round(v));
const sgn = v => v == null ? '' : v < 0 ? 'loss' : 'gain';
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const L = {paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', font: {color: '#d9e2ef'}, margin: {t: 20, r: 10, b: 40, l: 60},
  xaxis: {gridcolor: '#1a2a44'}, yaxis: {gridcolor: '#1a2a44'}, legend: {orientation: 'h'}};
const plot = (id, data, extra = {}) => Plotly.newPlot(id, data, {...L, ...extra}, {responsive: true, displaylogo: false});
const view = html => $('#view').innerHTML = html;
const banner = (msgs, err) => $('#banner').innerHTML = msgs.map(m => `<div class="banner ${err ? 'err' : ''}">${esc(m)}</div>`).join('');

const VIEWS = {
  overview: ['CEO overview', async () => {
    const [k, d, b] = await Promise.all([api('kpis?' + qs()), api('finance/pnl?level=day&' + qs()), api('sales/branches?' + qs())]);
    const K = k.kpis, notes = [...META.notices, ...k.notes];
    const card = (l, v) => `<div class="kpi"><small>${l}</small><b class="${/profit/i.test(l) ? sgn(v == null ? null : parseFloat(v)) : ''}">${v == null ? 'N/A' : v}</b></div>`;
    view(`<div class="cards">${[['Net sales', money(K.net_sales)], ['Gross profit', money(K.gross_profit)], ['Operating profit', money(K.operating_profit)],
      ['Net profit', money(K.net_profit)], ['Gross margin', pct(K.gross_margin_pct)], ['Net margin', pct(K.net_margin_pct)], ['Orders', num(K.orders)],
      ['Avg order value', money(K.avg_order_value)], ['Return rate', pct(K.return_rate_pct)], ['Discounts', money(K.discounts)]].map(x => card(...x)).join('')}</div>
      <div class="grid"><div class="card wide"><h3>Daily net sales</h3><div id="c1"></div></div>
      <div class="card"><h3>Branch ranking</h3><div id="c2"></div></div><div class="card"><h3>Profit bridge</h3><div id="c3"></div></div></div>`);
    banner(notes);
    plot('c1', [{x: d.map(r => r.date), y: d.map(r => r.net_sales), type: 'scatter', mode: 'lines', line: {color: '#f2b84b', width: 1.5}, fill: 'tozeroy', fillcolor: 'rgba(242,184,75,.08)', name: 'Net sales', connectgaps: false}],
      {height: 300, xaxis: {...L.xaxis, rangeslider: {visible: true}}});
    plot('c2', [{x: b.map(r => r.net_sales), y: b.map(r => r.name), type: 'bar', orientation: 'h', marker: {color: '#3ddc97'}}], {height: 280, yaxis: {autorange: 'reversed'}});
    const x = ['Net sales'], y = [K.net_sales], m = ['absolute'];
    const add = (n, v, mm) => { x.push(n); y.push(v); m.push(mm) };
    if (K.cogs != null) { add('COGS', -K.cogs, 'relative'); add('Gross profit', null, 'total') }
    if (K.operating_expenses != null && K.cogs != null) { add('Opex', -K.operating_expenses, 'relative'); add('Operating profit', null, 'total') }
    plot('c3', [{type: 'waterfall', x, y, measure: m, increasing: {marker: {color: '#3ddc97'}}, decreasing: {marker: {color: '#ff6b6b'}}, totals: {marker: {color: '#f2b84b'}}}], {height: 280});
  }],
  finance: ['Financial', async () => {
    view(`<div class="toolbar"><select id="lvl"><option value="day">Daily</option><option value="month" selected>Monthly</option><option value="quarter">Quarterly</option><option value="year">Yearly</option></select>
      ${['csv', 'xlsx', 'pdf'].map(f => `<a class="btn alt" style="padding:6px 10px;border-radius:4px;color:inherit;text-decoration:none;border:1px solid var(--line)" id="x${f}" href="#">Export ${f.toUpperCase()}</a>`).join('')}</div>
      <div class="card"><div id="c1"></div></div><div class="card scroll" style="margin-top:12px"><table id="t"></table></div>`);
    const go = async () => {
      const lv = $('#lvl').value, d = await api(`finance/pnl?level=${lv}&` + qs());
      ['csv', 'xlsx', 'pdf'].forEach(f => $('#x' + f).href = `/api/v1/reports/export?type=pnl&format=${f}&level=${lv}&` + qs());
      plot('c1', [{x: d.map(r => r.date), y: d.map(r => r.net_sales), name: 'Net sales', type: 'bar', marker: {color: '#26456e'}},
        {x: d.map(r => r.date), y: d.map(r => r.operating_profit), name: 'Operating profit', type: 'scatter', mode: 'lines+markers', line: {color: '#3ddc97'}}], {height: 320});
      const c = (v, f = money) => `<td class="${sgn(v)}">${f(v)}</td>`;
      $('#t').innerHTML = '<tr><th>Period<th>Net sales<th>COGS<th>Gross profit<th>Opex<th>Operating profit<th>Net profit<th>Margin<th>Growth</tr>' +
        d.slice().reverse().map(r => `<tr><td>${r.period}</td>${c(r.net_sales).replace(/ class="[^"]*"/, '')}${c(r.cogs).replace(/ class="[^"]*"/, '')}${c(r.gross_profit)}${c(r.opex).replace(/ class="[^"]*"/, '')}${c(r.operating_profit)}${c(r.net_profit)}<td>${pct(r.margin_pct)}</td>${c(r.growth_pct, pct)}</tr>`).join('');
    };
    $('#lvl').onchange = go; go();
  }],
  sales: ['Sales & products', async () => {
    const p = await api('products/performance?' + qs());
    const tb = (rows) => `<div class="scroll"><table><tr><th>Product<th>Net sales<th>Units<th>Margin</tr>${rows.map(r => `<tr><td>${esc(r.product_name)}<td>${money(r.net_sales)}<td>${num(r.units)}<td>${pct(r.margin_pct)}`).join('')}</table></div>`;
    view(`<div class="grid"><div class="card"><h3>Category mix</h3><div id="c1"></div></div><div class="card"><h3>Top products</h3>${tb(p.top)}</div>
      <div class="card"><h3>Bottom products</h3>${tb(p.bottom)}</div><div class="card"><h3>Lowest margin</h3>${p.lowest_margin.length ? tb(p.lowest_margin) : '<p class="mute">Margins need unit costs.</p>'}</div></div>`);
    banner(META.notices);
    plot('c1', [{type: 'treemap', labels: p.categories.map(c => c.category), parents: p.categories.map(() => ''), values: p.categories.map(c => Math.max(c.net_sales, 0))}], {height: 300});
  }],
  forecast: ['Forecast', async () => {
    view(`<div class="toolbar"><select id="h"><option>7</option><option selected>30</option><option>90</option></select><span class="mute">days ahead</span></div><div class="card"><div id="c1"></div><p id="m" class="mute"></p></div>`);
    const go = async () => {
      const f = await api(`forecast?horizon=${$('#h').value}&branch=${$('#branch').value}`);
      if (!f.available) { $('#c1').innerHTML = `<p class="mute">${esc(f.reason)}</p>`; return }
      const fx = f.forecast.map(r => r.date);
      plot('c1', [{x: f.history.map(r => r.date), y: f.history.map(r => r.value), name: 'Actual', line: {color: '#d9e2ef', width: 1.5}},
        {x: [...fx, ...fx.slice().reverse()], y: [...f.forecast.map(r => r.upper), ...f.forecast.map(r => r.lower).reverse()], fill: 'toself', fillcolor: 'rgba(242,184,75,.15)', line: {width: 0}, name: '95% band', hoverinfo: 'skip'},
        {x: fx, y: f.forecast.map(r => r.value), name: 'Forecast', line: {color: '#f2b84b'}}], {height: 380});
      $('#m').textContent = `Model: ${f.model}. Hold-out (last ${f.metrics.holdout_days} days) WAPE: model ${(f.metrics.wape_model * 100).toFixed(1)}% vs seasonal-naive baseline ${(f.metrics.wape_baseline * 100).toFixed(1)}%.`;
    };
    $('#h').onchange = go; go();
  }],
  anomalies: ['Anomalies', async () => {
    const a = await api('anomalies?' + qs());
    if (!a.available) return view(`<p class="mute">${esc(a.reason)}</p>`);
    const fl = a.series.filter(s => s.flag);
    view(`<div class="card"><div id="c1"></div></div><div class="card scroll" style="margin-top:12px"><table><tr><th>Date<th>Severity<th>Net sales<th>Return rate<th>Why</tr>${a.anomalies.map(r => `<tr><td>${r.date}<td class="${r.severity == 'high' ? 'loss' : ''}">${r.severity}<td>${money(r.net_sales)}<td>${pct(r.return_rate_pct)}<td style="text-align:left">${esc(r.reason)}`).join('')}</table></div>`);
    plot('c1', [{x: a.series.map(s => s.date), y: a.series.map(s => s.net_sales), name: 'Net sales', line: {color: '#8091ab', width: 1}},
      {x: fl.map(s => s.date), y: fl.map(s => s.net_sales), mode: 'markers', name: 'Flagged', marker: {color: '#ff6b6b', size: 8}}], {height: 320});
  }],
  inventory: ['Inventory', async () => {
    const i = await api('inventory/risk?branch=' + $('#branch').value);
    if (!i.available) return view(`<p class="mute">${esc(i.reason)}</p>`);
    view(`<p class="mute">Snapshot date: ${i.as_of}. Stockout risk = under 7 days of cover; overstock = over 90 days.</p><div class="card scroll"><table><tr><th>Product<th>Branch<th>On hand<th>Avg daily sales<th>Days of cover<th>Status</tr>${i.items.map(r => `<tr><td>${esc(r.product)}<td>${esc(r.branch_id)}<td>${num(r.closing_qty)}<td>${r.avg_daily_sales ?? 'N/A'}<td>${r.days_of_cover ?? 'N/A'}<td class="${/stock/i.test(r.status) && r.status != 'Overstock' ? 'loss' : ''}">${r.status}`).join('')}</table></div>`);
  }],
  assistant: ['AI assistant', async () => {
    view(`<div class="chat"><div id="log"></div><div class="toolbar"><input id="q" style="flex:1" placeholder="Ask a business question or anything else..."><button class="btn" id="ask">Ask</button></div>
      <p class="mute">Ask general questions with a configured AI provider. Business-data questions use read-only analytics. Try: "Which five products have the lowest margin?", "Compare this quarter with last year", "Forecast next week", "Which items may run out of stock?"</p></div>`);
    const say = (t, me) => { const d = document.createElement('div'); d.className = 'msg' + (me ? ' me' : ''); d.textContent = t; $('#log').append(d); return d };
    const ask = async () => {
      const q = $('#q').value.trim(); if (!q) return; $('#q').value = ''; say(q, 1);
      try {
        const r = await api('assistant/chat', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({question: q, from: $('#from').value, to: $('#to').value, branch: $('#branch').value})});
        const d = say(r.answer); const e = document.createElement('details');
        e.innerHTML = `<summary>Evidence (tool: ${esc(r.tool)}${r.llm_used ? ', worded by LLM' : ''})</summary><pre style="overflow:auto;max-height:240px">${esc(JSON.stringify(r.evidence, null, 1))}</pre>`; d.append(e);
      } catch (x) { say('Error: ' + x.message) }
    };
    $('#ask').onclick = ask; $('#q').onkeydown = e => e.key == 'Enter' && ask();
    $('#q').focus();
  }],
  csv: ['CSV Manager', async () => {
    const files = await api('csv');
    view(`<p class="mute">Edit your data here, or open the files in <code>data/csv/</code> with Excel/VS Code. The dashboard reloads automatically. Every save or upload keeps a backup in <code>data/csv/_backups/</code>.</p>
      <div class="files">${files.map(f => `<button class="file" data-n="${f.name}"><b>${f.name}.csv</b><br><small class="mute">${f.exists ? num(f.rows) + ' rows - ' + f.modified : 'missing'}</small></button>`).join('')}</div><div id="ed"></div>`);
    document.querySelectorAll('.file').forEach(b => b.onclick = () => { document.querySelectorAll('.file').forEach(x => x.classList.remove('on')); b.classList.add('on'); edit(b.dataset.n) });
  }],
};

async function edit(name) {
  const d = await api('csv/' + name), ed = $('#ed');
  let rows = d.rows.map(r => ({...r}));
  const issues = i => i.length ? i.map(x => `<div class="banner ${x.level == 'error' ? 'err' : ''}">${esc(x.msg)}</div>`).join('') : '<div class="mute">No problems found.</div>';
  ed.innerHTML = `<div class="card"><h3>${name}.csv</h3><p class="mute">${esc(d.help)}</p><div id="iss">${issues(d.issues)}</div>
    <div class="toolbar">${d.editable ? '<button class="btn" id="add">Add row</button><button class="btn" id="save">Save changes</button>' : `<span class="banner">${num(d.total)} rows: too large for the browser editor (showing first ${rows.length}). Download, edit in Excel, then upload.</span>`}
    <a class="btn alt" style="padding:6px 10px;border-radius:4px;color:inherit;text-decoration:none;border:1px solid var(--line)" href="/api/v1/csv/${name}/download">Download</a>
    <a style="color:var(--mute)" href="/api/v1/csv/${name}/template">Blank template</a>
    <label style="flex-direction:row;align-items:center;gap:6px">Replace with file <input type="file" id="up" accept=".csv"></label></div>
    <div class="scroll"><table id="g"></table></div></div>`;
  const grid = () => {
    const t = $('#g'); t.innerHTML = '';
    const h = t.insertRow(); h.insertCell().outerHTML = '<th></th>'; d.columns.forEach(c => h.insertCell().outerHTML = `<th>${c}</th>`);
    rows.forEach((r, i) => {
      const tr = t.insertRow(); const x = document.createElement('button'); x.textContent = 'x'; x.title = 'Delete row'; x.className = 'btn alt'; x.disabled = !d.editable;
      x.onclick = () => { rows.splice(i, 1); grid() }; tr.insertCell().append(x);
      d.columns.forEach(c => { const inp = document.createElement('input'); inp.value = r[c]; inp.readOnly = !d.editable; inp.oninput = () => r[c] = inp.value; tr.insertCell().append(inp) });
    });
  };
  grid();
  if (d.editable) {
    $('#add').onclick = () => { rows.push(Object.fromEntries(d.columns.map(c => [c, '']))); grid(); $('.scroll').scrollTop = 1e9 };
    $('#save').onclick = async () => {
      try { const r = await api('csv/' + name, {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({rows})}); $('#iss').innerHTML = `<div class="banner" style="border-color:var(--gain)">Saved ${r.saved} rows.</div>` + issues(r.issues); await loadMeta() }
      catch (e) { $('#iss').innerHTML = `<div class="banner err">${esc(e.message)}</div>` }
    };
  }
  $('#up').onchange = async e => {
    const fd = new FormData(); fd.append('file', e.target.files[0]);
    try { const r = await api(`csv/${name}/upload`, {method: 'POST', body: fd}); await loadMeta(); edit(name) } catch (x) { $('#iss').innerHTML = `<div class="banner err">${esc(x.message)}</div>` }
  };
}

async function show(k) {
  cur = k; document.querySelectorAll('#nav button').forEach(b => b.classList.toggle('on', b.dataset.k == k)); banner([]);
  try { await VIEWS[k][1]() } catch (e) { banner([e.message], true) }
}
async function loadMeta() {
  META = await api('meta');
  const sel = $('#branch'), v = sel.value;
  sel.innerHTML = '<option value="">All branches</option>' + META.branches.map(b => `<option value="${esc(b.id)}">${esc(b.name)}</option>`).join(''); sel.value = v;
  if (!$('#from').value) { $('#from').value = META.date_min || ''; $('#to').value = META.date_max || '' }
}
(async () => {
  const views = Object.entries(VIEWS).filter(([k]) => k !== 'csv' || META.admin_protected);
  $('#nav').innerHTML = views.map(([k, v]) => `<button data-k="${k}">${v[0]}</button>`).join('');
  $('#nav').onclick = e => e.target.dataset.k && show(e.target.dataset.k);
  $('#refresh').onclick = () => show(cur);
  await loadMeta(); show('overview');
})();
