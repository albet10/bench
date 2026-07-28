// DocChain — app frontend (modalità live, dati reali dal server)
const API = `/api/${PROJECT_ID}`;

let mdlDocs = [];
let blocks = [];
let mergedDocs = [];
let activeCat = '';
let activeCard = null;
let selectedMdlId = null;

const CAT_LABEL = {ADM:"Amministrativi",DAT:"Dati / Import",REL:"Relazioni",MOD:"Modelli",PGR:"Pianificazione",IT:"IT / Accessi"};
const CATS = Object.keys(CAT_LABEL);

async function apiGet(path) {
  const res = await fetch(API + path);
  if (!res.ok) throw new Error('HTTP ' + res.status);
  return res.json();
}
async function apiJson(path, method, body) {
  const res = await fetch(API + path, {method, headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
  return res.json();
}
async function apiForm(path, method, formData) {
  const res = await fetch(API + path, {method, body: formData});
  return res.json();
}

// ── Caricamento dati ─────────────────────────────────────────────────────────
async function loadAll() {
  try {
    const [mdlRes, chainRes, verifyRes] = await Promise.all([
      apiGet('/mdl'), apiGet('/chain'), apiGet('/chain/verify'),
    ]);
    mdlDocs = mdlRes;
    blocks = chainRes.blocks;
    mergedDocs = mergeData();
    updateStats(verifyRes);
    renderTable();
    renderCards();
    renderMdlList();
    setServerStatus(true);
  } catch (e) {
    setServerStatus(false);
  }
}

function setServerStatus(ok) {
  const dot = document.getElementById('srv-dot');
  const st = document.getElementById('srv-status');
  dot.className = 'server-dot ' + (ok ? 'dot-ok' : 'dot-off');
  st.textContent = ok ? 'Server connesso' : 'Server non raggiungibile';
  st.style.color = ok ? 'var(--ok)' : 'var(--muted)';
  document.getElementById('srv-last').textContent = ok ? ('Aggiornato alle ' + new Date().toLocaleTimeString('it-IT', {hour:'2-digit',minute:'2-digit'})) : '';
}

function mergeData() {
  const byIndex = new Map(blocks.filter(b => b.block_index > 0).map(b => [b.block_index, b]));
  const used = new Set();
  const merged = mdlDocs.map(d => {
    let extra = {};
    if (d.on_chain && d.block_index != null && byIndex.has(d.block_index)) {
      const b = byIndex.get(d.block_index);
      used.add(d.block_index);
      extra = {author:b.author, doc_hash:b.doc_hash, block_hash:b.block_hash,
               ts_verified:b.ts_verified, created_at:b.created_at, file_name:b.file_name};
    }
    return Object.assign({}, d, extra, {block_index: d.block_index});
  });
  blocks.filter(b => b.block_index > 0 && !used.has(b.block_index)).forEach(b => {
    merged.push({
      id: null, code: b.doc_code, revision: b.revision, category: b.category || 'ADM',
      description: b.doc_name, trasmittal: '', date_planned: '',
      date_actual: (b.created_at || '').slice(0,10).split('-').reverse().join('/'),
      status: b.status, note: b.note, responsabile: '', destinatari: '',
      on_chain: true, block_index: b.block_index,
      author: b.author, doc_hash: b.doc_hash, block_hash: b.block_hash,
      ts_verified: b.ts_verified, created_at: b.created_at, file_name: b.file_name,
    });
  });
  return merged;
}

function updateStats(verify) {
  const on = mergedDocs.filter(d => d.on_chain).length;
  const off = mergedDocs.filter(d => !d.on_chain).length;
  const tsa = mergedDocs.filter(d => d.ts_verified).length;
  document.getElementById('s-tot').textContent = mergedDocs.length;
  document.getElementById('s-on').textContent = on;
  document.getElementById('s-off').textContent = off;
  document.getElementById('s-tsa').textContent = tsa;
  const integrityEl = document.getElementById('s-integrity');
  if (verify) {
    integrityEl.textContent = verify.valid ? 'Integra ✓' : `${verify.errors.length} errori`;
    integrityEl.style.color = verify.valid ? 'var(--ok)' : 'var(--err)';
  }
}

// ── Navigazione tab ──────────────────────────────────────────────────────────
function switchView(id, el) {
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));
  document.getElementById('view-' + id).classList.add('active');
  el.classList.add('active');
  if (id === 'cards') renderCards();
  if (id === 'mdl') renderMdlList();
  if (id === 'email') loadEmailConfig();
}

// ── Badge ──────────────────────────────────────────────────────────────────
function badgeSt(s) {
  const m = {IFR:'b-info', IFA:'b-warn', IFC:'b-ok', NCR:'b-err', Pass:'b-ok'};
  return `<span class="badge ${m[s]||'b-dim'}">${s||'—'}</span>`;
}
function badgeChain(on) {
  return on ? `<span class="badge b-ok">Sì</span>` : `<span class="badge b-err">No</span>`;
}
function badgeTSA(v) {
  return v ? `<span class="badge b-ok" title="RFC 3161">TSA</span>` : `<span class="badge b-dim">locale</span>`;
}
function esc(s) {
  return (s == null ? '' : String(s)).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

// ── TABELLA ──────────────────────────────────────────────────────────────────
function renderTable() {
  const q = document.getElementById('tbl-q').value.toLowerCase();
  const st = document.getElementById('tbl-stato').value;
  const ch = document.getElementById('tbl-chain').value;

  const rows = mergedDocs.filter(d => {
    if (q && !(d.description||'').toLowerCase().includes(q) && !(d.code||'').toLowerCase().includes(q)) return false;
    if (st && d.status !== st) return false;
    if (ch === 'si' && !d.on_chain) return false;
    if (ch === 'no' && d.on_chain) return false;
    return true;
  });

  document.getElementById('tbl-count').textContent =
    `${rows.length} documento${rows.length!==1?'i':''} (${rows.filter(d=>d.on_chain).length} su chain, ${rows.filter(d=>!d.on_chain).length} da registrare)`;

  const onRows = rows.filter(d => d.on_chain);
  const offRows = rows.filter(d => !d.on_chain);
  let html = '';
  let n = 1;

  if (onRows.length) {
    html += `<tr style="background:var(--surf3)"><td colspan="9" style="padding:5px 10px;font-size:10px;font-weight:600;color:var(--ok);text-transform:uppercase;letter-spacing:.5px;border-bottom:1px solid var(--border)">Registrati sulla blockchain (${onRows.length})</td></tr>`;
    html += onRows.map(d => rowHtml(d, n++)).join('');
  }
  if (offRows.length) {
    html += `<tr style="background:#FDF3E0"><td colspan="9" style="padding:5px 10px;font-size:10px;font-weight:600;color:var(--warn);text-transform:uppercase;letter-spacing:.5px;border-bottom:1px solid var(--warn-bd);border-top:2px solid var(--warn-bd)">Non ancora registrati (${offRows.length})</td></tr>`;
    html += offRows.map(d => rowHtml(d, n++)).join('');
  }
  document.getElementById('tbl-body').innerHTML = html || '<tr><td colspan="9" style="padding:20px;text-align:center;color:var(--dim)">Nessun documento.</td></tr>';
}

function rowHtml(d, n) {
  const key = d.id != null ? `'mdl',${d.id}` : `'block',${d.block_index}`;
  return `<tr class="${d.on_chain?'':'on-chain-no'}" onclick="openModalFor(${key})">
      <td class="td-center" style="font-size:11px;color:var(--dim)">${n}</td>
      <td class="td-desc">
        <div class="td-desc-text">${esc(d.description)}</div>
        <div class="td-desc-note">${esc(d.code)}</div>
      </td>
      <td class="td-center" style="font-size:11px">${esc(d.revision)||'—'}</td>
      <td style="font-size:11px;color:var(--muted)">${esc(d.date_actual)||'—'}</td>
      <td class="td-center">${badgeSt(d.status)}</td>
      <td class="td-center">${badgeChain(d.on_chain)}</td>
      <td class="td-center" style="font-size:11px;color:var(--muted)">${d.block_index?'#'+d.block_index:'—'}</td>
      <td class="td-center">${d.on_chain?badgeTSA(d.ts_verified):'—'}</td>
      <td>
        <div class="action-btns">
          ${!d.on_chain ? `<button class="btn-xs" onclick="event.stopPropagation();openRegisterModal(${d.id!=null?d.id:'null'})">Registra</button>` : `<button class="btn-xs" onclick="event.stopPropagation();openModalFor(${key})">Dettaglio</button>`}
        </div>
      </td>
    </tr>`;
}

// ── CARD ──────────────────────────────────────────────────────────────────
function setCat(cat, el) {
  activeCat = cat;
  activeCard = null;
  document.querySelectorAll('.cat-item').forEach(c => c.classList.remove('active'));
  el.classList.add('active');
  renderCards();
  document.getElementById('detail-panel').innerHTML =
    `<div class="dp-title" style="color:var(--muted)">Seleziona un documento</div>
     <div style="padding:16px;font-size:12px;color:var(--dim)">Clicca una card per vederne il dettaglio.</div>`;
}

function ensureCatItems() {
  const el = document.getElementById('cat-items');
  if (el.dataset.built) return;
  el.innerHTML = CATS.map(c => `<div class="cat-item" onclick="setCat('${c}',this)">${CAT_LABEL[c]} <span class="cat-count" id="cc-${c}">0</span></div>`).join('');
  el.dataset.built = '1';
}

function updateCatCounts() {
  document.getElementById('cc-all').textContent = mergedDocs.length;
  CATS.forEach(c => {
    const el = document.getElementById('cc-' + c);
    if (el) el.textContent = mergedDocs.filter(d => d.category === c).length;
  });
}

function renderCards() {
  ensureCatItems();
  updateCatCounts();
  const docs = activeCat ? mergedDocs.filter(d => d.category === activeCat) : mergedDocs;
  document.getElementById('card-grid').innerHTML = docs.map(d => {
    const key = d.id != null ? `${d.id}` : `null`;
    const bkey = d.block_index != null ? `${d.block_index}` : `null`;
    return `<div class="doc-card ${d.on_chain?'':'not-registered'} ${activeCard===`${key}_${bkey}`?'active':''}" onclick="selectCard(${key},${bkey})">
      <div class="card-top"><div class="card-code">${esc(d.code)}</div>${badgeSt(d.status)}</div>
      <div class="card-name">${esc(d.description)}</div>
      <div class="card-meta">
        ${d.revision?'Rev.'+esc(d.revision)+' · ':''}
        ${d.on_chain?'Blocco #'+d.block_index+' · '+(esc(d.date_actual)||''):'Non ancora registrato'}
      </div>
    </div>`;
  }).join('') || '<div style="padding:20px;color:var(--dim);font-size:12px">Nessun documento in questa categoria.</div>';
}

function findDoc(mdlId, blockIndex) {
  return mergedDocs.find(d =>
    (mdlId != null && d.id === mdlId) ||
    (mdlId == null && d.id == null && d.block_index === blockIndex));
}

function selectCard(mdlId, blockIndex) {
  activeCard = `${mdlId}_${blockIndex}`;
  renderCards();
  const d = findDoc(mdlId, blockIndex);
  if (!d) return;
  const panel = document.getElementById('detail-panel');
  panel.innerHTML = `
    <div class="dp-title">${esc(d.code)} ${badgeSt(d.status)}</div>
    <div class="dp-row"><div class="dp-label">Descrizione</div><div class="dp-val">${esc(d.description)}</div></div>
    <div class="dp-row"><div class="dp-label">Revisione</div><div class="dp-val">${esc(d.revision)||'—'}</div></div>
    <div class="dp-row"><div class="dp-label">Categoria</div><div class="dp-val">${CAT_LABEL[d.category]||d.category}</div></div>
    <div class="dp-row"><div class="dp-label">Data effettiva</div><div class="dp-val">${esc(d.date_actual)||'—'}</div></div>
    ${d.on_chain ? `
    <div class="dp-row"><div class="dp-label">Blocco</div><div class="dp-val">#${d.block_index}</div></div>
    <div class="dp-row"><div class="dp-label">Autore</div><div class="dp-val">${esc(d.author)}</div></div>
    <div class="dp-row"><div class="dp-label">Timestamp TSA</div><div class="dp-val">${d.ts_verified?'FreeTSA.org · RFC 3161':'Timestamp locale'} ${badgeTSA(d.ts_verified)}</div></div>
    <div class="dp-row"><div class="dp-label">Hash documento</div><div class="dp-mono">${d.doc_hash||'—'}</div></div>
    <div class="dp-row"><div class="dp-label">Hash blocco</div><div class="dp-mono">${d.block_hash||'—'}</div></div>
    ` : `<div class="dp-row"><div class="dp-val" style="color:var(--warn)">Non ancora registrato sulla blockchain</div></div>`}
    <div class="dp-actions">
      ${d.on_chain
        ? `<button class="btn btn-outline" style="justify-content:center;font-size:11px" onclick="copyText('${d.block_hash}')">Copia hash blocco</button>`
        : `<button class="btn btn-gold" style="justify-content:center;font-size:11px" onclick="openRegisterModal(${d.id!=null?d.id:'null'})">Registra ora</button>`}
    </div>`;
}

// ── MODALE DETTAGLIO ─────────────────────────────────────────────────────────
let modalDoc = null;
function openModalFor(kind, key) {
  const d = kind === 'mdl' ? findDoc(key, null) : findDoc(null, key);
  if (!d) return;
  openModal(d);
}
function openModal(d) {
  modalDoc = d;
  document.getElementById('modal-title-text').innerHTML =
    `${esc(d.code)} — ${esc((d.description||'').slice(0,40))}${(d.description||'').length>40?'...':''} ${badgeSt(d.status)}`;
  let body = `
    <div class="drow"><span class="dk">Codice</span><span class="dv">${esc(d.code)}</span></div>
    <div class="drow"><span class="dk">Descrizione</span><span class="dv">${esc(d.description)}</span></div>
    <div class="drow"><span class="dk">Revisione</span><span class="dv">${esc(d.revision)||'—'}</span></div>
    <div class="drow"><span class="dk">Categoria</span><span class="dv">${CAT_LABEL[d.category]||d.category||'—'}</span></div>
    <div class="drow"><span class="dk">Data effettiva</span><span class="dv">${esc(d.date_actual)||'—'}</span></div>
    <div class="drow"><span class="dk">Stato</span><span class="dv">${badgeSt(d.status)}</span></div>
    <div class="drow"><span class="dk">Su blockchain</span><span class="dv">${badgeChain(d.on_chain)}</span></div>`;
  if (d.on_chain) {
    body += `
    <div class="drow"><span class="dk">Numero blocco</span><span class="dv">#${d.block_index}</span></div>
    <div class="drow"><span class="dk">Registrato da</span><span class="dv">${esc(d.author)}</span></div>
    <div class="drow"><span class="dk">Timestamp TSA</span><span class="dv">${d.ts_verified?'FreeTSA.org (RFC 3161 / eIDAS)':'Timestamp locale (TSA non disponibile)'} ${badgeTSA(d.ts_verified)}</span></div>
    <div class="drow"><span class="dk">Hash documento</span><span class="dv dv-mono">${d.doc_hash||'—'}</span></div>
    <div class="drow"><span class="dk">Hash blocco</span><span class="dv dv-mono">${d.block_hash||'—'}</span></div>`;
    if (d.file_name) {
      body += `<div class="drow"><span class="dk">File</span><span class="dv"><a href="${API}/files/${d.block_index}" style="color:var(--gold)">${esc(d.file_name)}</a></span></div>`;
    }
  } else {
    body += `<div class="drow"><span class="dk"></span><span class="dv" style="color:var(--warn)">Documento non ancora registrato sulla blockchain</span></div>`;
  }
  document.getElementById('modal-body').innerHTML = body;
  document.getElementById('copy-hash-btn').style.display = d.on_chain ? 'inline-flex' : 'none';
  document.getElementById('modal').classList.add('open');
}
function closeModal() { document.getElementById('modal').classList.remove('open'); }
function copyHash() { if (modalDoc) copyText(modalDoc.block_hash); }
function copyText(t) { navigator.clipboard.writeText(t).then(()=>alert('Copiato negli appunti.')).catch(()=>{}); }

// ── CONFRONTA FILE ───────────────────────────────────────────────────────────
let cmpFiles = [];
async function addFiles(files) {
  for (const f of files) {
    if (cmpFiles.find(x => x.name===f.name && x.size===f.size)) continue;
    const buf = await f.arrayBuffer();
    const hb = await crypto.subtle.digest('SHA-256', buf);
    const hex = Array.from(new Uint8Array(hb)).map(b=>b.toString(16).padStart(2,'0')).join('');
    cmpFiles.push({name:f.name, size:f.size, hash:hex, file:f, status:'pending', match:null});
  }
  renderQueue();
  document.getElementById('cmp-btn').style.display = cmpFiles.length ? 'inline-flex' : 'none';
}
function renderQueue() {
  document.getElementById('fqueue').innerHTML = cmpFiles.map((f,i) => `
    <div class="frow">
      <div style="flex:1;min-width:0">
        <div class="frow-name">${esc(f.name)}</div>
        <div class="frow-hash">SHA-256: ${f.hash.slice(0,20)}...</div>
      </div>
      <div style="flex-shrink:0">
        ${f.status==='pending' ? '<span style="font-size:11px;color:var(--muted)">—</span>'
          : f.status==='found' ? '<span class="badge b-ok">Trovato</span>'
          : '<span class="badge b-err">Non trovato</span>'}
      </div>
      <button class="btn-xs" onclick="removeCmp(${i})">&times;</button>
    </div>`).join('');
}
function removeCmp(i) {
  cmpFiles.splice(i,1); renderQueue();
  if (!cmpFiles.length) {
    document.getElementById('cmp-btn').style.display='none';
    document.getElementById('cmp-results').innerHTML='Carica i file a sinistra per verificare.';
  }
}
function clearCmp() {
  cmpFiles=[];
  document.getElementById('fqueue').innerHTML='';
  document.getElementById('cmp-btn').style.display='none';
  document.getElementById('cmp-results').innerHTML='Carica i file a sinistra per verificare.';
  document.getElementById('cmp-input').value='';
}
async function runCompare() {
  const btn = document.getElementById('cmp-btn');
  btn.disabled = true;
  btn.innerHTML = '<div class="spin"></div> Ricerca...';
  let html = '';
  let found = 0;
  for (const f of cmpFiles) {
    const fd = new FormData();
    fd.append('file', f.file);
    try {
      const data = await apiForm('/compare', 'POST', fd);
      if (data.found) {
        f.status = 'found'; found++;
        const m = data.matches[0];
        html += `<div class="res-found">
          <div class="res-title">${esc(f.name)} ${badgeSt(m.status)}</div>
          <div class="res-detail">
            Blocco #${m.block_index} · ${esc(m.doc_code)} Rev.${esc(m.revision)}<br>
            <em>${esc(m.doc_name)}</em><br>
            Registrato da ${esc(m.author)} il ${(m.created_at||'').slice(0,10)}<br>
            ${m.ts_verified ? 'RFC 3161 certificato (FreeTSA.org)' : 'Timestamp locale'}
          </div>
          <div class="res-hash">SHA-256 verificato: ${f.hash}</div>
        </div>`;
      } else {
        f.status = 'notfound';
        html += `<div class="res-notfound">
          <div class="res-title">${esc(f.name)} — Non trovato</div>
          <div class="res-detail">Questo file non è registrato sulla blockchain, oppure è stato modificato dopo la registrazione.</div>
          <div class="res-hash">SHA-256 calcolato: ${f.hash}</div>
        </div>`;
      }
    } catch (e) {
      f.status = 'notfound';
      html += `<div class="res-notfound"><div class="res-title">${esc(f.name)} — Errore</div><div class="res-detail">Impossibile contattare il server.</div></div>`;
    }
  }
  document.getElementById('cmp-results').innerHTML =
    `<div style="font-size:12px;color:var(--muted);margin-bottom:10px">${found}/${cmpFiles.length} file trovato${cmpFiles.length!==1?'i':''} sulla blockchain</div><div class="res-area">${html}</div>`;
  btn.disabled = false;
  btn.innerHTML = 'Verifica sulla blockchain';
  renderQueue();
}
const dz = document.getElementById('dz');
dz.addEventListener('dragover', e=>{e.preventDefault(); dz.classList.add('drag');});
dz.addEventListener('dragleave', ()=>dz.classList.remove('drag'));
dz.addEventListener('drop', e=>{e.preventDefault(); dz.classList.remove('drag'); addFiles(e.dataTransfer.files);});

// ── EXPORT ────────────────────────────────────────────────────────────────
function exportCSV() { window.location.href = API + '/mdl/export.csv'; }
function exportPDF() {
  const el = document.getElementById('pdf-date');
  if (el) el.textContent = new Date().toLocaleDateString('it-IT', {day:'2-digit',month:'long',year:'numeric'});
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  document.getElementById('view-table').classList.add('active');
  setTimeout(() => window.print(), 150);
}

// ── MDL MANAGER ──────────────────────────────────────────────────────────────
function renderMdlList() {
  const q = (document.getElementById('mdl-search')?.value || '').toLowerCase();
  const filtered = mdlDocs.filter(d => !q || (d.description||'').toLowerCase().includes(q) || (d.code||'').toLowerCase().includes(q));
  document.getElementById('mdl-count').textContent = `${filtered.length} documenti`;
  document.getElementById('mdl-list-body').innerHTML = filtered.map(d => `
    <div class="mdl-row ${d.on_chain?'':'not-on-chain'} ${selectedMdlId===d.id?'active':''}" onclick="selectMdlDoc(${d.id})">
      <div class="mdl-row-code">${esc(d.code)}</div>
      <div class="mdl-row-desc">${esc(d.description)}</div>
      <div class="mdl-row-meta">
        ${badgeSt(d.status)}
        ${d.on_chain ? `<span style="font-size:10px;color:var(--ok)">Blocco #${d.block_index}</span>` : `<span style="font-size:10px;color:var(--warn)">Da registrare</span>`}
      </div>
    </div>`).join('') || '<div style="padding:16px;color:var(--dim);font-size:12px">Nessun documento.</div>';
}

function selectMdlDoc(id) {
  selectedMdlId = id;
  const d = mdlDocs.find(x => x.id === id);
  if (!d) return;
  renderMdlList();
  renderMdlEditor(d, false);
}

function newDoc() {
  selectedMdlId = null;
  renderMdlList();
  renderMdlEditor({id:null, code:'', revision:'', category:'ADM', description:'', trasmittal:'', date_actual:'', status:'IFR', note:'', responsabile:'', destinatari:''}, true);
}

function renderMdlEditor(d, isNew) {
  const panel = document.getElementById('mdl-edit-panel');
  const cats = ['ADM','DAT','REL','MOD','PGR','IT'];
  const stati = ['IFR','IFA','IFC','NCR','Pass'];
  panel.innerHTML = `
    <div class="edit-card">
      <div class="edit-title">${isNew ? 'Nuovo documento' : 'Modifica — ' + esc(d.code)} ${!isNew ? badgeSt(d.status) : ''}</div>
      <div class="field-row">
        <div class="field-group" style="flex:2"><label class="field-label">Codice documento</label><input class="field-input" id="ed-code" value="${esc(d.code)}" placeholder="888-ADM-0001"/></div>
        <div class="field-group" style="flex:1"><label class="field-label">Revisione</label><input class="field-input" id="ed-rev" value="${esc(d.revision)}" placeholder="0"/></div>
      </div>
      <div class="field-row">
        <div class="field-group"><label class="field-label">Categoria</label><select class="field-select" id="ed-cat">${cats.map(c=>`<option ${d.category===c?'selected':''}>${c}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Stato</label><select class="field-select" id="ed-stato">${stati.map(s=>`<option ${d.status===s?'selected':''}>${s}</option>`).join('')}</select></div>
      </div>
      <div class="field-group" style="margin-bottom:10px"><label class="field-label">Descrizione</label><input class="field-input" id="ed-desc" value="${esc(d.description)}" placeholder="Descrizione documento"/></div>
      <div class="field-row">
        <div class="field-group"><label class="field-label">Trasmittal</label><input class="field-input" id="ed-transm" value="${esc(d.trasmittal)}" placeholder="Mail A / Mail DA"/></div>
        <div class="field-group"><label class="field-label">Data effettiva</label><input class="field-input" id="ed-date" value="${esc(d.date_actual)}" placeholder="dd/mm/yyyy"/></div>
      </div>
      <div class="field-row">
        <div class="field-group"><label class="field-label">Responsabile</label><input class="field-input" id="ed-resp" value="${esc(d.responsabile)}"/></div>
        <div class="field-group"><label class="field-label">Destinatari</label><input class="field-input" id="ed-dest" value="${esc(d.destinatari)}"/></div>
      </div>
      <div class="field-group" style="margin-bottom:10px"><label class="field-label">Note</label><input class="field-input" id="ed-note" value="${esc(d.note)}"/></div>
      ${!isNew && d.on_chain ? `
      <div style="padding:10px 12px;background:var(--ok-bg);border:1px solid var(--ok-bd);border-radius:var(--r);font-size:12px;margin-bottom:12px">
        Registrato su blockchain al blocco #${d.block_index}
      </div>` : ''}
      ${!isNew && !d.on_chain ? `
      <div style="padding:10px 12px;background:var(--warn-bg);border:1px solid var(--warn-bd);border-radius:var(--r);font-size:12px;margin-bottom:12px">
        Non ancora registrato sulla blockchain
        <button class="btn btn-gold" style="font-size:11px;padding:4px 10px;margin-left:10px" onclick="openRegisterModal(${d.id})">Registra ora</button>
      </div>` : ''}
      <div class="edit-actions">
        <button class="btn btn-gold" onclick="${isNew?'saveMdlNew()':'saveMdlEdit('+d.id+')'}">${isNew?"Aggiungi all'elenco":'Salva modifiche'}</button>
        ${!isNew ? `<button class="btn btn-ghost" onclick="deleteMdlDoc(${d.id})" style="color:var(--err);border-color:var(--err-bd)">Elimina</button>` : ''}
        <button class="btn btn-ghost" onclick="cancelMdlEdit()">Annulla</button>
      </div>
      <div id="mdl-ed-alert" style="margin-top:8px"></div>
    </div>`;
}

function getMdlFormData() {
  return {
    code: document.getElementById('ed-code').value.trim(),
    revision: document.getElementById('ed-rev').value.trim(),
    category: document.getElementById('ed-cat').value,
    description: document.getElementById('ed-desc').value.trim(),
    trasmittal: document.getElementById('ed-transm').value.trim(),
    date_actual: document.getElementById('ed-date').value.trim(),
    status: document.getElementById('ed-stato').value,
    responsabile: document.getElementById('ed-resp').value.trim(),
    destinatari: document.getElementById('ed-dest').value.trim(),
    note: document.getElementById('ed-note').value.trim(),
  };
}

async function saveMdlNew() {
  const data = getMdlFormData();
  if (!data.code || !data.description) { showMdlAlert('Codice e descrizione sono obbligatori.', 'err'); return; }
  const r = await apiJson('/mdl', 'POST', data);
  if (!r.success) { showMdlAlert(r.error || 'Errore', 'err'); return; }
  await loadAll();
  showMdlAlert('Documento aggiunto.', 'ok');
}

async function saveMdlEdit(id) {
  const data = getMdlFormData();
  if (!data.code || !data.description) { showMdlAlert('Codice e descrizione sono obbligatori.', 'err'); return; }
  const r = await apiJson('/mdl/' + id, 'PUT', data);
  if (!r.success) { showMdlAlert(r.error || 'Errore', 'err'); return; }
  await loadAll();
  showMdlAlert('Modifiche salvate.', 'ok');
}

async function deleteMdlDoc(id) {
  if (!confirm("Eliminare questo documento dall'elenco? La blockchain non viene modificata.")) return;
  const res = await fetch(API + '/mdl/' + id, {method:'DELETE'});
  const r = await res.json();
  if (!r.success) { showMdlAlert(r.error || 'Errore', 'err'); return; }
  selectedMdlId = null;
  document.getElementById('mdl-edit-panel').innerHTML = '<div style="color:var(--muted);font-size:12px;padding:20px 0">Documento eliminato.</div>';
  await loadAll();
}

function cancelMdlEdit() {
  selectedMdlId = null;
  renderMdlList();
  document.getElementById('mdl-edit-panel').innerHTML = '<div style="color:var(--muted);font-size:12px;padding:20px 0">Seleziona un documento dalla lista.</div>';
}

function showMdlAlert(msg, type) {
  const el = document.getElementById('mdl-ed-alert');
  if (!el) return;
  const cls = type==='ok'?'b-ok':type==='warn'?'b-warn':'b-err';
  el.innerHTML = `<span class="badge ${cls}" style="font-size:11px;padding:5px 10px;text-transform:none">${esc(msg)}</span>`;
  setTimeout(()=>{ if (el) el.innerHTML=''; }, 4000);
}

// ── IMPORT EXCEL ──────────────────────────────────────────────────────────────
let xlFile = null;
function onXlSelect(input) {
  xlFile = input.files[0];
  if (!xlFile) return;
  document.getElementById('xl-fname').textContent = xlFile.name;
  document.getElementById('xl-preview').style.display = 'flex';
  document.getElementById('xl-import-btn').style.display = 'inline-flex';
  document.getElementById('xl-alert').innerHTML = '';
}
async function doImport() {
  if (!xlFile) return;
  const btn = document.getElementById('xl-import-btn');
  btn.disabled = true;
  btn.innerHTML = '<div class="spin"></div> Importazione...';
  const fd = new FormData();
  fd.append('file', xlFile);
  try {
    const data = await apiForm('/mdl/import', 'POST', fd);
    if (data.success) {
      document.getElementById('xl-alert').innerHTML =
        `<div style="padding:10px 12px;background:var(--ok-bg);border:1px solid var(--ok-bd);border-radius:var(--r);font-size:12px;color:var(--ok);margin-top:8px">
          Importazione completata — ${data.added} aggiunti · ${data.updated} aggiornati · ${data.skipped} ignorati
        </div>`;
      await loadAll();
    } else {
      throw new Error(data.error || 'Errore sconosciuto');
    }
  } catch (e) {
    document.getElementById('xl-alert').innerHTML =
      `<div style="padding:10px 12px;background:var(--err-bg);border:1px solid var(--err-bd);border-radius:var(--r);font-size:12px;color:var(--err);margin-top:8px">Errore: ${esc(e.message)}</div>`;
  }
  btn.disabled = false;
  btn.innerHTML = 'Importa nella MDL';
}
const xlDrop = document.getElementById('xl-drop');
xlDrop.addEventListener('dragover', e=>{e.preventDefault(); xlDrop.classList.add('drag');});
xlDrop.addEventListener('dragleave', ()=>xlDrop.classList.remove('drag'));
xlDrop.addEventListener('drop', e=>{
  e.preventDefault(); xlDrop.classList.remove('drag');
  document.getElementById('xl-input').files = e.dataTransfer.files;
  onXlSelect(document.getElementById('xl-input'));
});

// ── EMAIL & NOTIFICHE ─────────────────────────────────────────────────────────
let emailEnabled = false;
let recipients = [];

function renderRecipients() {
  document.getElementById('recipient-list').innerHTML = recipients.map((r,i) => `
    <div class="recipient-row">
      <span class="recipient-email">${esc(r)}</span>
      <button class="btn-xs" onclick="removeRecipient(${i})">&times;</button>
    </div>`).join('');
}
function addRecipient() {
  const inp = document.getElementById('new-recipient');
  const email = inp.value.trim();
  if (!email || !email.includes('@')) return;
  if (!recipients.includes(email)) recipients.push(email);
  inp.value = '';
  renderRecipients();
}
function removeRecipient(i) { recipients.splice(i,1); renderRecipients(); }

function toggleEmail() {
  emailEnabled = !emailEnabled;
  document.getElementById('em-toggle').classList.toggle('on', emailEnabled);
  const lb = document.getElementById('em-toggle-label');
  lb.textContent = emailEnabled ? 'Notifiche abilitate' : 'Notifiche disabilitate';
  lb.style.color = emailEnabled ? 'var(--ok)' : 'var(--text)';
}

async function loadEmailConfig() {
  try {
    const cfg = await apiGet('/email/config');
    document.getElementById('em-user').value = cfg.username || '';
    document.getElementById('em-fname').value = cfg.from_name || '';
    document.getElementById('em-proj').value = cfg.project_name || '';
    recipients = cfg.mailing_list || [];
    emailEnabled = !!cfg.enabled;
    document.getElementById('em-toggle').classList.toggle('on', emailEnabled);
    const lb = document.getElementById('em-toggle-label');
    lb.textContent = emailEnabled ? 'Notifiche abilitate' : 'Notifiche disabilitate';
    lb.style.color = emailEnabled ? 'var(--ok)' : 'var(--text)';
    renderRecipients();
  } catch (e) {}
}

async function saveEmailConfig() {
  const cfg = {
    username: document.getElementById('em-user').value.trim(),
    password: document.getElementById('em-pass').value,
    from_name: document.getElementById('em-fname').value.trim(),
    project_name: document.getElementById('em-proj').value.trim(),
    mailing_list: recipients,
    enabled: emailEnabled,
  };
  const data = await apiJson('/email/config', 'POST', cfg);
  showEmAlert(data.success ? 'Configurazione salvata.' : 'Errore nel salvataggio.', data.success?'ok':'err');
  document.getElementById('em-pass').value = '';
}

async function sendTestEmail() {
  showEmAlert('Invio email di test...', 'info');
  try {
    const res = await fetch(API + '/email/test', {method:'POST'});
    const data = await res.json();
    if (data.sent) showEmAlert(`Email di test inviata a ${data.count} destinatari.`, 'ok');
    else showEmAlert(`Errore: ${data.error || 'sconosciuto'}`, 'err');
  } catch (e) { showEmAlert('Errore di connessione.', 'err'); }
}

function showEmAlert(msg, type) {
  const el = document.getElementById('em-alert');
  const cls = type==='ok'?'b-ok':type==='info'?'b-info':type==='warn'?'b-warn':'b-err';
  el.innerHTML = `<span class="badge ${cls}" style="font-size:11px;padding:5px 10px;text-transform:none">${esc(msg)}</span>`;
  if (type !== 'info') setTimeout(()=>{ el.innerHTML=''; }, 5000);
}

// ── REGISTRAZIONE ─────────────────────────────────────────────────────────────
let regDocId = null;
let regFile = null;

function openRegisterModal(mdlId) {
  regDocId = mdlId;
  regFile = null;
  document.getElementById('reg-file').value = '';
  document.getElementById('reg-file-info').textContent = '';
  document.getElementById('reg-alert').innerHTML = '';
  document.getElementById('reg-difficulty').value = 4;
  const d = mdlId != null ? mdlDocs.find(x => x.id === mdlId) : null;
  document.getElementById('reg-code').value = d ? d.code : '';
  document.getElementById('reg-rev').value = d ? d.revision : '';
  document.getElementById('reg-desc').value = d ? d.description : '';
  document.getElementById('reg-cat').value = d ? d.category : 'ADM';
  document.getElementById('reg-stato').value = d ? d.status : 'IFR';
  document.getElementById('reg-author').value = '';
  document.getElementById('reg-note').value = d ? d.note : '';
  document.getElementById('reg-modal').classList.add('open');
}
function closeRegisterModal() { document.getElementById('reg-modal').classList.remove('open'); }

async function onRegFileSelect(input) {
  regFile = input.files[0];
  if (!regFile) return;
  const info = document.getElementById('reg-file-info');
  info.textContent = 'Calcolo SHA-256...';
  const buf = await regFile.arrayBuffer();
  const hb = await crypto.subtle.digest('SHA-256', buf);
  const hex = Array.from(new Uint8Array(hb)).map(b=>b.toString(16).padStart(2,'0')).join('');
  info.textContent = `${regFile.name} — SHA-256 (anteprima): ${hex.slice(0,24)}...`;
}
const regDz = document.getElementById('reg-dz');
regDz.addEventListener('dragover', e=>{e.preventDefault(); regDz.classList.add('drag');});
regDz.addEventListener('dragleave', ()=>regDz.classList.remove('drag'));
regDz.addEventListener('drop', e=>{
  e.preventDefault(); regDz.classList.remove('drag');
  document.getElementById('reg-file').files = e.dataTransfer.files;
  onRegFileSelect(document.getElementById('reg-file'));
});

function showRegAlert(msg, type) {
  const el = document.getElementById('reg-alert');
  const cls = type==='ok'?'b-ok':type==='err'?'b-err':'b-warn';
  el.innerHTML = `<span class="badge ${cls}" style="font-size:11px;padding:5px 10px;text-transform:none">${esc(msg)}</span>`;
}

async function submitRegister() {
  const code = document.getElementById('reg-code').value.trim();
  const desc = document.getElementById('reg-desc').value.trim();
  const author = document.getElementById('reg-author').value.trim();
  if (!code || !desc) { showRegAlert('Codice e descrizione sono obbligatori.', 'err'); return; }
  if (!author) { showRegAlert("Il campo autore è obbligatorio (tracciabilità).", 'err'); return; }
  if (!regFile) { showRegAlert('Carica il file da registrare.', 'err'); return; }

  const btn = document.getElementById('reg-submit-btn');
  btn.disabled = true;
  btn.innerHTML = '<div class="spin"></div> Mining in corso...';

  const fd = new FormData();
  fd.append('file', regFile);
  fd.append('code', code);
  fd.append('name', desc);
  fd.append('revision', document.getElementById('reg-rev').value.trim());
  fd.append('category', document.getElementById('reg-cat').value);
  fd.append('status', document.getElementById('reg-stato').value);
  fd.append('author', author);
  fd.append('note', document.getElementById('reg-note').value.trim());
  fd.append('difficulty', document.getElementById('reg-difficulty').value || '4');
  if (regDocId != null) fd.append('doc_id', regDocId);

  try {
    const data = await apiForm('/register', 'POST', fd);
    if (data.success) {
      showRegAlert(`Blocco #${data.block.block_index} registrato con successo.`, 'ok');
      await loadAll();
      setTimeout(closeRegisterModal, 1200);
    } else {
      showRegAlert(data.error || 'Errore durante la registrazione.', 'err');
    }
  } catch (e) {
    showRegAlert('Errore di connessione al server.', 'err');
  }
  btn.disabled = false;
  btn.innerHTML = 'Mina blocco';
}

// ── Init ──────────────────────────────────────────────────────────────────────
loadAll();
setInterval(loadAll, 30000);
