// "🎬 Uzun Videolar": 16:9 long videos made from approved Shorts. Three steps, big buttons, Turkish.
(() => {
  const style = document.createElement('style');
  style.textContent = `
  #longformRoot{max-width:1100px}
  .lf-step{border:1px solid rgba(var(--fg-rgb),.1);border-radius:18px;padding:18px;margin:0 0 16px;background:rgba(var(--fg-rgb),.03)}
  .lf-step h3{margin:0 0 6px;font-size:1.15rem}
  .lf-num{display:inline-block;width:30px;height:30px;border-radius:50%;background:#ffc53d;color:#111;text-align:center;line-height:30px;font-weight:800;margin-right:8px}
  .lf-small{opacity:.75;font-size:.9rem;margin:4px 0 10px}
  .lf-list{max-height:330px;overflow:auto;border-radius:12px;background:rgba(0,0,0,.12);padding:4px 10px}
  .lf-row{display:flex;gap:10px;align-items:flex-start;padding:8px 0;border-bottom:1px solid rgba(var(--fg-rgb),.06);cursor:pointer}
  .lf-row:last-child{border-bottom:0}
  .lf-row input{margin-top:4px;width:18px;height:18px}
  .lf-tag{font-size:.75rem;padding:2px 8px;border-radius:999px;background:rgba(var(--fg-rgb),.08);margin-left:6px}
  .lf-btn{border:0;border-radius:12px;padding:11px 16px;font-weight:800;cursor:pointer;margin:6px 8px 0 0;font-size:.95rem}
  .lf-go{background:#ffc53d;color:#111}.lf-ok{background:#2fbf71;color:#fff}.lf-no{background:rgba(var(--fg-rgb),.1);color:inherit}
  .lf-btn:disabled{opacity:.45;cursor:not-allowed}
  .lf-text{width:100%;min-height:130px;border-radius:12px;padding:10px;background:rgba(0,0,0,.18);color:inherit;border:1px solid rgba(var(--fg-rgb),.15);font-family:inherit}
  .lf-card{border:1px solid rgba(var(--fg-rgb),.12);border-radius:16px;padding:14px;margin:12px 0}
  .lf-card.ready{border-color:rgba(255,197,61,.6)}.lf-card.published{border-color:rgba(47,191,113,.6)}.lf-card.bad{border-color:rgba(255,92,92,.6)}
  .lf-card video{width:100%;max-height:420px;border-radius:12px;background:#000;margin-top:10px}
  .lf-card img{max-width:320px;border-radius:10px;margin-top:10px;display:block}
  .lf-bar{height:8px;border-radius:8px;background:rgba(var(--fg-rgb),.1);overflow:hidden;margin-top:8px}
  .lf-bar i{display:block;height:100%;background:#ffc53d}
  .lf-msg{margin-left:6px;font-weight:700}
  .lf-chapters{font-size:.85rem;opacity:.8;white-space:pre-wrap;margin-top:8px}`;
  document.head.appendChild(style);

  const e = v => (typeof esc === 'function' ? esc(String(v == null ? '' : v)) : String(v == null ? '' : v));
  const root = () => document.querySelector('#longformRoot');
  let data = null, promptJobs = [];

  function typing() {
    const t = root() && root().querySelector('#lfText');
    const playing = root() && [...root().querySelectorAll('video')].some(v => !v.paused || v.currentTime > 0);
    return playing || (t && (t.value.trim() || document.activeElement === t));
  }

  function selected() {
    return [...root().querySelectorAll('.lf-row input:checked')].map(x => x.value);
  }

  function count() {
    const n = selected().length, out = root().querySelector('#lfCount');
    if (out) out.textContent = `${n} seçili` + (n < data.min ? ` · en az ${data.min} gerekli` : n > data.max ? ` · en çok ${data.max}` : ' ✓');
  }

  function card(it) {
    const cls = { ready: 'ready', published: 'published', failed: 'bad', qa_failed: 'bad' }[it.state] || '';
    let h = `<div class="lf-card ${cls}"><div style="font-size:1.15rem;font-weight:800">${e(it.title)}</div>`
      + `<div>${it.icon} ${e(it.state_tr)} · ${it.segments} bölüm${it.duration ? ` · ${Math.floor(it.duration / 60)} dk ${Math.round(it.duration % 60)} sn` : ''}</div>`;
    const m = /%(\d+)/.exec(it.state_tr || '');
    if (it.state === 'building' && m) h += `<div class="lf-bar"><i style="width:${m[1]}%"></i></div>`;
    if (it.error) h += `<div style="color:#ff7a7a;margin-top:6px">${e(it.error)}</div>`;
    if (it.thumb) h += `<img alt="kapak" src="/api/studio/longform/${it.id}/thumb?t=${Date.now() >> 16}">`;
    if (it.video) h += `<video controls playsinline preload="metadata" src="/api/studio/longform/${it.id}/video"></video>`;
    if (it.meta && it.meta.chapters) h += `<details><summary>Açıklama ve bölümler</summary><div class="lf-chapters">${e(it.meta.description || '')}</div></details>`;
    if (it.youtube) h += `<div style="margin-top:8px">▶ <a href="${e(it.youtube)}" target="_blank" rel="noopener">${e(it.youtube)}</a></div>`;
    h += '<div>';
    if (it.state === 'ready') h += `<button class="lf-btn lf-ok" data-lf="publish" data-id="${it.id}">📤 Herkese açık yayınla</button>`;
    if (['ready', 'qa_failed', 'failed'].includes(it.state)) h += `<button class="lf-btn lf-no" data-lf="rebuild" data-id="${it.id}">🔁 Yeniden kurgula</button>`;
    if (!['building', 'publishing'].includes(it.state)) h += `<button class="lf-btn lf-no" data-lf="delete" data-id="${it.id}">🗑 Sil</button>`;
    h += `<span class="lf-msg" id="lfm-${it.id}"></span></div></div>`;
    return h;
  }

  function render(d) {
    data = d;
    const keep = new Set(root().querySelector('.lf-row') ? selected() : d.eligible.slice(0, 12).map(x => x.job));
    const rows = d.eligible.map(x => `<label class="lf-row"><input type="checkbox" value="${e(x.job)}" ${keep.has(x.job) ? 'checked' : ''}>`
      + `<div><b>${e(x.title)}</b><span class="lf-tag">${x.status === 'published' ? 'yayında' : 'onaylı'}</span>`
      + `${x.views ? `<span class="lf-tag">${x.views} izlenme</span>` : ''}<div class="lf-small" style="margin:2px 0 0">“${e(x.first_line)}”</div></div></label>`).join('');
    root().innerHTML = `
      <div class="lf-step"><h3><span class="lf-num">1</span>Short'ları seç</h3>
        <div class="lf-small">Sadece senin onayladığın ya da yayınlanmış Short'lar listelenir: uzun video kaliteyi asla düşürmez. 8-14 Short ≈ 8-12 dakika (en iyi uzunluk).</div>
        <div class="lf-list">${rows || '<div class="lf-small">Henüz onaylı Short yok.</div>'}</div>
        <div class="lf-small" id="lfCount"></div>
        <button class="lf-btn lf-go" data-lf="prompt">📋 Planlama istemini kopyala</button><span class="lf-msg" id="lfp"></span></div>
      <div class="lf-step"><h3><span class="lf-num">2</span>Claude / Codex'e yapıştır, cevabı buraya yapıştır</h3>
        <div class="lf-small">Başlığı, kapak yazısını, sırayı, girişi ve bölümler arası korku cümlelerini yapay zekâ yazar. Cevabın tamamını olduğu gibi yapıştır.</div>
        <textarea id="lfText" class="lf-text" placeholder='{"title": "...", "segments": [...] }'></textarea>
        <button class="lf-btn lf-go" data-lf="submit">🎬 Uzun videoyu yap</button><span class="lf-msg" id="lfs"></span></div>
      <div class="lf-step"><h3><span class="lf-num">3</span>İzle ve yayınla</h3>
        <div class="lf-small">Fabrika kurgular (8-12 dakikalık video için yaklaşık 1,5-2 saat). Hazır olunca burada izlersin; beğenirsen tek tıkla YouTube'a herkese açık gider.</div>
        ${d.items.map(card).join('') || '<div class="lf-small">Henüz uzun video yok.</div>'}</div>`;
    count();
  }

  async function load() {
    try { render(await api('/api/studio/longform')); } catch (_) { /* connection indicator shows outages */ }
  }

  document.addEventListener('change', ev => { if (ev.target.closest && ev.target.closest('#longformRoot .lf-row')) count(); });
  document.addEventListener('click', async ev => {
    const b = ev.target.closest && ev.target.closest('#longformRoot [data-lf]');
    if (!b) return;
    const act = b.dataset.lf, id = b.dataset.id;
    try {
      if (act === 'prompt') {
        const jobs = selected(), out = root().querySelector('#lfp');
        if (jobs.length < data.min || jobs.length > data.max) { out.textContent = `${data.min}-${data.max} Short seç`; return; }
        const p = await api('/api/studio/longform/prompt', { method: 'POST', body: JSON.stringify({ jobs }) });
        promptJobs = jobs;
        try { await navigator.clipboard.writeText(p.prompt); out.textContent = '✓ Kopyalandı. Şimdi Claude/Codex\'e yapıştır.'; }
        catch (_) { out.textContent = 'Kopyalanamadı'; }
        return;
      }
      if (act === 'submit') {
        const out = root().querySelector('#lfs'), text = root().querySelector('#lfText').value;
        const jobs = promptJobs.length ? promptJobs : selected();
        out.textContent = 'Gönderiliyor...';
        const r = await api('/api/studio/longform', { method: 'POST', body: JSON.stringify({ jobs, text }) });
        root().querySelector('#lfText').value = '';
        out.textContent = `✓ Sıraya alındı (${r.segments} bölüm).`;
        return load();
      }
      if (act === 'delete' && !confirm('Bu uzun video silinsin mi? (YouTube\'daki yayın silinmez)')) return;
      if (act === 'publish' && !confirm('YouTube\'a HERKESE AÇIK olarak yüklensin mi?')) return;
      await api(`/api/studio/longform/${id}`, { method: 'POST', body: JSON.stringify({ action: act }) });
      load();
    } catch (err) {
      const out = root().querySelector(id ? `#lfm-${id}` : (act === 'submit' ? '#lfs' : '#lfp'));
      if (out) out.textContent = '⚠ ' + err.message;
    }
  });

  const nav = document.querySelector('.nav[data-view="longform"]');
  if (nav) nav.addEventListener('click', () => { document.querySelector('#pageTitle').textContent = 'Uzun Videolar'; load(); });
  setInterval(() => {
    if (document.querySelector('#longform.active') && !document.hidden && !typing()) load();
  }, 20000);
})();
