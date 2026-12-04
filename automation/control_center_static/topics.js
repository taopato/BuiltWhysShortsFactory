// "Konular" page: the owner pastes topic ideas from his own Claude/Codex chats; the factory scores them for free
// and produces them before its own research pool. Plain Turkish, one screen.
(() => {
  if (typeof tr === 'object') tr.topics = 'Konular';
  const style = document.createElement('style');
  style.textContent = `
  .tp-card{border:1px solid rgba(var(--fg-rgb),.08);border-radius:16px;padding:16px 18px;margin:0 0 16px;background:rgba(var(--fg-rgb),.02)}
  .tp-card h2{margin:0 0 10px;font-size:1.05rem}
  .tp-now{border-color:rgba(255,197,61,.45);background:rgba(255,197,61,.06)}
  .tp-now .en{font-size:1.15rem;font-weight:700}
  .tp-tr{opacity:.8;margin-top:2px}
  .tp-meta{font-size:.82rem;opacity:.75;margin-top:6px}
  .tp-area{width:100%;min-height:130px;border-radius:12px;padding:10px;background:rgba(0,0,0,.25);color:inherit;border:1px solid rgba(var(--fg-rgb),.12);font:inherit}
  .tp-row{display:grid;grid-template-columns:34px 1fr auto;gap:12px;align-items:center;padding:10px 0;border-bottom:1px solid rgba(var(--fg-rgb),.06)}
  .tp-rank{font-weight:800;font-size:1.1rem;opacity:.8;text-align:center}
  .tp-btns button{margin-left:4px;padding:4px 9px;border-radius:8px;border:1px solid rgba(var(--fg-rgb),.15);background:transparent;color:inherit;cursor:pointer}
  .tp-chip{display:inline-block;font-size:.75rem;padding:2px 8px;border-radius:99px;margin-right:6px;background:rgba(var(--fg-rgb),.08)}
  .tp-ok{color:#50e196}.tp-bad{color:#ff5c5c}.tp-wait{color:#ffc53d}
  .tp-step{padding:10px 0;border-top:1px dashed rgba(var(--fg-rgb),.08)}
  .tp-step:first-of-type{border-top:0}
  .tp-step a{color:#5aa9ff}
  .tp-prompt{white-space:pre-wrap;font-size:.82rem;background:rgba(0,0,0,.25);padding:10px;border-radius:10px;margin-top:8px}`;
  document.head.appendChild(style);

  const e = v => (typeof esc === 'function' ? esc(String(v == null ? '' : v)) : String(v == null ? '' : v));
  const cls = s => ({ pending: 'tp-wait', producing: 'tp-wait', needs_family: 'tp-bad', ready_for_review: 'tp-ok',
    approved: 'tp-ok', published: 'tp-ok', failed: 'tp-bad', rejected_auto: 'tp-bad', rejected_by_owner: 'tp-bad' }[s] || '');

  function row(t, i) {
    const active = t.state === 'pending' || t.state === 'needs_family';
    const btns = active
      ? `<button data-a="top" data-id="${t.id}" title="En üste al">⤒</button><button data-a="up" data-id="${t.id}">↑</button>`
        + `<button data-a="down" data-id="${t.id}">↓</button><button data-a="skip" data-id="${t.id}">Atla</button>`
      : (t.state === 'skipped' ? `<button data-a="restore" data-id="${t.id}">Geri al</button>` : '');
    return `<div class="tp-row"><div class="tp-rank">${i == null ? '' : i + 1}</div><div>`
      + `<div><b>${e(t.en)}</b></div>${t.tr ? `<div class="tp-tr">${e(t.tr)}</div>` : ''}`
      + `<div class="tp-meta"><span class="tp-chip ${cls(t.state)}">${e(t.state_tr)}</span>`
      + `${t.family_tr ? `<span class="tp-chip">${e(t.family_tr)}</span>` : ''}`
      + `<span>Puan ${t.score} · ${e((t.reasons || []).join(' · '))}</span>`
      + `${t.why ? `<br>${e(t.why)}` : ''}${t.proof ? `<br>🔥 Viral olduğu yer: ${e(t.proof)}` : ''}</div></div>`
      + `<div class="tp-btns">${btns}<button data-a="delete" data-id="${t.id}" title="Sil">✕</button></div></div>`;
  }

  function render(d) {
    const root = document.querySelector('#topicsRoot');
    if (!root) return;
    const cur = d.current;
    let html = `<div class="tp-card tp-now"><h2>Şu an seçilen konu</h2>`
      + (cur ? `<div class="en">${e(cur.en)}</div>${cur.tr ? `<div class="tp-tr">${e(cur.tr)}</div>` : ''}`
        + `<div class="tp-meta">${e(cur.state_tr)} · Puan ${cur.score}${cur.family_tr ? ' · ' + e(cur.family_tr) : ''}</div>`
        : `<div class="tp-meta">Henüz sizin eklediğiniz bir konu yok. Aşağıya yapıştırın; o zamana kadar fabrika kendi araştırma havuzunu kullanır.</div>`)
      + `</div>`;
    html += `<div class="tp-card"><h2>Konu ekle · 3 adım</h2>`
      + `<div class="tp-step"><b>1. Bu istemi kopyalayın</b>`
      + `<div class="tp-prompt" id="tpPrompt">${e(d.prompt)}</div>`
      + `<button id="tpCopy" class="primary" style="margin-top:6px">İstemi kopyala</button> <span id="tpCopied" class="tp-ok"></span></div>`
      + `<div class="tp-step"><b>2. ChatGPT, Claude veya Codex'e yapıştırıp gönderin</b>`
      + `<div class="tp-meta">Yeni bir sohbet açın → istemi yapıştırın → gönderin. `
      + `<a href="https://chatgpt.com/" target="_blank" rel="noopener">ChatGPT'yi aç</a> · `
      + `<a href="https://claude.ai/new" target="_blank" rel="noopener">Claude'u aç</a></div></div>`
      + `<div class="tp-step"><b>3. Gelen cevabın tamamını kopyalayıp buraya yapıştırın</b>`
      + `<textarea id="tpText" class="tp-area" placeholder="Yapay zekânın cevabını olduğu gibi buraya yapıştırın. Düzenlemenize gerek yok."></textarea>`
      + `<div style="margin-top:8px;display:flex;gap:8px;align-items:center"><button id="tpAdd" class="primary">Ekle ve sırala</button><span id="tpMsg" class="muted"></span></div></div>`
      + `<p class="muted" style="font-size:.8rem;margin:10px 0 0">Cevap JSON gelmezse de olur: her satıra bir konu yazabilirsiniz (İngilizce | Türkçe). `
      + `Konu bulmak ücretsiz; fabrika her konunun senaryosunu tek bir Claude çağrısıyla yazar (≈ $0.015).</p></div>`;
    html += `<div class="tp-card"><h2>Sıra (${d.queue.length})</h2>`
      + (d.queue.length ? d.queue.map((t, i) => row(t, i)).join('') : '<p class="muted">Sırada konu yok.</p>')
      + `<p class="muted" style="font-size:.8rem">Sıralama: sizin ↑↓ düzeniniz her zaman önce; sonra puan = gerilim %45 + YouTube talebi %35 + çizilebilirlik %20. "Yeni çizim türü gerekli" olanlar o tür eklenince üretilir.</p></div>`;
    if (d.done.length) {
      html += `<details class="tp-card"><summary><b>Biten konular (${d.done.length})</b></summary>${d.done.map(t => row(t, null)).join('')}</details>`;
    }
    root.innerHTML = html;
    root.querySelector('#tpAdd').onclick = async () => {
      const text = root.querySelector('#tpText').value;
      try {
        const r = await api('/api/studio/topics', { method: 'POST', body: JSON.stringify({ text }) });
        root.querySelector('#tpMsg').innerHTML = `${r.added} konu eklendi${r.duplicates ? `, ${r.duplicates} tanesi zaten yapılmış olduğu için otomatik silindi` : ''}.`
          + (r.removed || []).map(x => `<div class="tp-tr">✕ ${e(x.topic)} <span style="opacity:.7">= ${e(x.same_as)}</span></div>`).join('');
        load();
      } catch (err) { root.querySelector('#tpMsg').textContent = 'Eklenemedi: ' + err.message; }
    };
    root.querySelector('#tpCopy').onclick = async () => {
      try { await navigator.clipboard.writeText(d.prompt); root.querySelector('#tpCopied').textContent = 'Kopyalandı ✓'; }
      catch (_) { root.querySelector('#tpCopied').textContent = 'Kopyalanamadı: metni seçip Ctrl+C yapın'; }
    };
    root.querySelectorAll('[data-a]').forEach(b => b.onclick = async () => {
      try { await api(`/api/studio/topics/${b.dataset.id}`, { method: 'POST', body: JSON.stringify({ action: b.dataset.a }) }); load(); }
      catch (err) { if (typeof toast === 'function') toast(err.message, true); }
    });
  }

  async function load() {
    try { render(await api('/api/studio/topics')); } catch (_) { /* connection indicator shows outages */ }
  }

  const nav = document.querySelector('.nav[data-view="topics"]');
  if (nav) nav.addEventListener('click', load);
  setInterval(() => {
    const box = document.querySelector('#tpText');
    const busy = box && (box.value.trim() || document.activeElement === box);  // never wipe what the owner is typing
    if (document.querySelector('#topics.active') && !document.hidden && !busy) load();
  }, 15000);
})();
