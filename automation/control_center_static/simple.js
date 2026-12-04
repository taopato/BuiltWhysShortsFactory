// "Ana Sayfa": the simple home. Big buttons, plain Turkish, one decision per button. Everything else lives in
// the old panel ("Gelişmiş"), untouched.
(() => {
  if (typeof tr === 'object') tr.home = 'Ana Sayfa';
  const style = document.createElement('style');
  style.textContent = `
  .sh-hello{font-size:1.5rem;font-weight:800;margin:4px 0 6px}
  .sh-status{font-size:1.1rem;line-height:1.5;margin:0 0 18px;opacity:.92}
  .sh-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:14px;margin-bottom:18px}
  .sh-big{display:flex;flex-direction:column;gap:6px;text-align:left;padding:20px;border-radius:18px;cursor:pointer;
    border:1px solid rgba(255,255,255,.12);background:rgba(255,255,255,.04);color:inherit;font:inherit}
  .sh-big:hover{background:rgba(255,197,61,.08);border-color:rgba(255,197,61,.5)}
  .sh-big .ic{font-size:2rem}.sh-big .t{font-size:1.15rem;font-weight:800}.sh-big .d{opacity:.75;font-size:.92rem}
  .sh-badge{display:inline-block;background:#ffc53d;color:#111;border-radius:99px;padding:1px 9px;font-weight:800;margin-left:6px}
  .sh-line{opacity:.75;font-size:.9rem;margin:6px 0}
  .sh-back{margin:0 0 14px;padding:8px 14px;border-radius:10px;border:1px solid rgba(255,255,255,.15);background:transparent;color:inherit;cursor:pointer;font-size:1rem}
  .sh-card{border:1px solid rgba(255,255,255,.1);border-radius:18px;padding:14px;margin:0 0 16px;background:rgba(255,255,255,.03);
    display:grid;grid-template-columns:minmax(200px,300px) 1fr;gap:16px}
  .sh-card video{width:100%;border-radius:12px;background:#000;aspect-ratio:9/16}
  .sh-card h3{margin:0 0 6px;font-size:1.15rem}
  .sh-btns{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}
  .sh-btn{padding:12px 16px;border-radius:12px;border:0;font-size:1rem;font-weight:700;cursor:pointer}
  .sh-ok{background:#50e196;color:#0b1a12}.sh-go{background:#ffc53d;color:#1a1405}.sh-no{background:rgba(255,92,92,.18);color:#ff8a8a}
  .sh-gray{background:rgba(255,255,255,.08);color:inherit}
  .sh-note{width:100%;margin-top:8px;padding:8px;border-radius:10px;background:rgba(0,0,0,.25);color:inherit;border:1px solid rgba(255,255,255,.15)}
  .sh-row{display:flex;justify-content:space-between;gap:12px;padding:12px 0;border-bottom:1px solid rgba(255,255,255,.07)}
  .sh-good{color:#50e196}.sh-bad{color:#ff8a8a}
  .sh-box{border:1px solid rgba(255,255,255,.12);border-radius:18px;padding:14px 18px;margin:0 0 14px;background:rgba(255,255,255,.03)}
  .sh-boxt{font-weight:800;font-size:1.1rem}
  .sh-todo{margin:8px 0 0;padding-left:22px;line-height:1.9;font-size:1.02rem}
  @media (max-width:700px){.sh-card{grid-template-columns:1fr}}`;
  document.head.appendChild(style);
  const e = v => (typeof esc === 'function' ? esc(String(v == null ? '' : v)) : String(v == null ? '' : v));
  const root = () => document.querySelector('#homeRoot');
  let mode = 'home';

  async function call(id, action, extra) {
    return api(`/api/jobs/${id}/action`, { method: 'POST', body: JSON.stringify({ action, note: '', ...extra }) });
  }
  const viral = j => { try { return (JSON.parse(j.candidate_report || '{}').viral) || null; } catch (_) { return null; } };

  const fmtDate = v => {
    if (!v) return '';
    const d = new Date(String(v).replace(' ', 'T') + (/[zZ+]/.test(String(v).slice(10)) ? '' : 'Z'));
    return isNaN(d) ? '' : d.toLocaleString('tr-TR', { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  };
  const pubDate = j => (j.publications || []).filter(x => x.status === 'published' && x.published_at)
    .map(x => x.published_at).sort()[0] || j.published_at || '';
  const ytOf = j => (j.publications || []).find(x => x.platform === 'youtube' && x.status === 'published' && x.remote_id);

  async function home() {
    mode = 'home';
    const [p, pending, pool, pub, dw, tp, yt] = await Promise.all([api('/api/studio/progress'), api('/api/jobs?view=pending'),
      api('/api/jobs?view=pool'), api('/api/jobs?view=published&sort=newest'),
      api('/api/studio/drawings').catch(() => ({ drawings: [], waiting: [] })),
      api('/api/studio/topics').catch(() => ({ queue: [] })), api('/api/youtube/status').catch(() => ({}))]);
    const dwReady = dw.drawings.filter(x => x.state === 'preview_ready' || x.state === 'fix_needed').length;
    const dwBadge = dwReady ? `<span class="sh-badge">${dwReady} hazır</span>` : '';
    const dwText = dwReady ? 'Önizleme videosu seni bekliyor. İzle ve karar ver.'
      : (dw.waiting.length ? `${dw.waiting.length} konu çizim bekliyor. ChatGPT veya Claude'a yaptır, buraya yapıştır.`
        : "Yeni bir konu için çizimi ChatGPT veya Claude'a yaptır, buraya yapıştır.");
    const views = pub.reduce((s, j) => s + Number((j.metrics || {}).views || 0), 0);
    const hidden = pub.filter(j => { const y = ytOf(j); return y && yt[y.remote_id] === 'private'; }).length;
    const credit = p.api && p.api.prepaid ? (p.api.state === 'out_of_credit' ? 'Claude kredisi BİTTİ' : `Claude kredisi ≈ $${Number(p.api.remaining_est).toFixed(2)}`) : '';
    const ready = (tp.queue || []).filter(t => t.state === 'pending').length;
    const w = p.worker || {};
    const busy = (p.active || []).length > 0 || w.state === 'producing' || w.state === 'drawing' || w.state === 'revising';
    const light = busy ? '🟢' : (w.state === 'error' ? '🔴' : '🟡');
    const todo = [
      [pending.length > 0, `🎬 <b>${pending.length} yeni video</b> seni bekliyor → "Videoları izle ve karar ver"`],
      [dwReady > 0, `🎨 <b>${dwReady} çizim önizlemesi</b> onay bekliyor → "Çizim ekle"`],
      [hidden > 0, `🔒 <b>${hidden} video YouTube'da gizli</b> → "Yayındaki videolarım"dan herkese aç`],
      [ready < 3, `💡 Sırada sadece <b>${ready}</b> üretilebilir konu var → "Konu ekle" ile yenilerini ekle`],
      [dw.waiting.length > 0 && dwReady === 0, `🎨 <b>${dw.waiting.length} konu</b> çizimi olmadığı için bekliyor → "Çizim ekle"`],
    ].filter(x => x[0]).map(x => `<li>${x[1]}</li>`).join('');
    root().innerHTML = `<div class="sh-hello">Merhaba 👋</div>`
      + `<div class="sh-box"><div class="sh-boxt">${light} Fabrika şu an</div><p class="sh-status" style="margin:4px 0 0">${e(p.headline)}</p>`
      + `<p class="sh-line">Üretime hazır konu: <b>${ready}</b> · Onayını bekleyen video: <b>${pending.length}</b> · Yayın sırasında: <b>${pool.length}</b>${credit ? ' · 💳 ' + e(credit) : ''}</p></div>`
      + `<div class="sh-box"><div class="sh-boxt">✅ Senin yapman gerekenler</div>`
      + (todo ? `<ol class="sh-todo">${todo}</ol>` : `<p class="sh-status" style="margin:4px 0 0">Şu an yapman gereken bir şey yok. Fabrika kendi kendine çalışıyor. 🎉</p>`)
      + `</div>`
      + `<div class="sh-grid">`
      + `<button class="sh-big" data-go="review"><span class="ic">🎬</span><span class="t">Videoları izle ve karar ver${pending.length ? `<span class="sh-badge">${pending.length}</span>` : ''}</span><span class="d">Yeni videoları izle. Beğendiysen yayınla, beğenmediysen söyle.</span></button>`
      + `<button class="sh-big" data-go="topics"><span class="ic">💡</span><span class="t">Konu ekle</span><span class="d">ChatGPT veya Claude'dan konu al, buraya yapıştır. Sırada ${ready} konu var.</span></button>`
      + `<button class="sh-big" data-go="drawings"><span class="ic">🎨</span><span class="t">Çizim ekle${dwBadge}</span><span class="d">${dwText}</span></button>`
      + `<button class="sh-big" data-go="published"><span class="ic">📺</span><span class="t">Yayındaki videolarım${hidden ? `<span class="sh-badge">${hidden} gizli</span>` : ''}</span><span class="d">${pub.length} video · toplam ${views} izlenme</span></button>`
      + `</div>`
      + `<p class="sh-line"><a href="#" data-go="overview">⚙️ Gelişmiş panel</a> (ayrıntılı ayarlar, takvim, analitik)</p>`;
    bind();
  }

  async function review() {
    mode = 'review';
    const [pending, pool] = await Promise.all([api('/api/jobs?view=pending'), api('/api/jobs?view=pool')]);
    let html = `<button class="sh-back" data-go="home">← Ana sayfa</button>`
      + `<div class="sh-hello">🎬 Videoları izle ve karar ver</div>`
      + `<p class="sh-status">Videoyu izle, sonra bir düğmeye bas. Hepsi bu.</p>`;
    if (!pending.length) html += `<p class="sh-status">🎉 Şu an bekleyen yeni video yok.</p>`;
    html += pending.map(j => {
      const v = viral(j);
      const note = v ? `<p class="sh-line">Tahmini ilgi: <b>${v.score}/100</b>${(v.good || [])[0] ? ` · <span class="sh-good">${e(v.good[0])}</span>` : ''}${(v.bad || [])[0] ? ` · <span class="sh-bad">${e(v.bad[0])}</span>` : ''}</p>` : '';
      return `<div class="sh-card"><video controls playsinline preload="metadata" src="/api/jobs/${j.id}/video"></video><div>`
        + `<h3>${e(j.title || j.topic)}</h3>${note}`
        + `<div class="sh-btns"><button class="sh-btn sh-ok" data-act="approve" data-id="${j.id}">✅ Güzel, sıraya koy</button>`
        + `<button class="sh-btn sh-go" data-act="publish" data-id="${j.id}">🚀 Hemen yayınla</button>`
        + `<button class="sh-btn sh-no" data-act="no" data-id="${j.id}">👎 Beğenmedim</button></div>`
        + `<div id="why-${j.id}" style="display:none"><input class="sh-note" placeholder="Neden beğenmedin? (istersen boş bırak)"><div class="sh-btns"><button class="sh-btn sh-no" data-act="reject" data-id="${j.id}">Gönder</button></div></div>`
        + `<p class="sh-line" id="msg-${j.id}"></p></div></div>`;
    }).join('');
    if (pool.length) {
      html += `<div class="sh-hello" style="font-size:1.15rem;margin-top:10px">📦 Yayın sırasında bekleyenler</div>`
        + pool.map(j => `<div class="sh-row"><span>${e(j.title || j.topic)}</span><span>`
          + `<button class="sh-btn sh-go" data-act="publishpool" data-id="${j.id}">🚀 Hemen yayınla</button> `
          + `<button class="sh-btn sh-gray" data-act="unreserve" data-id="${j.id}">↩ Geri al</button></span></div>`).join('');
    }
    root().innerHTML = html;
    bind();
  }

  async function published() {
    mode = 'published';
    const [pub, yt] = await Promise.all([api('/api/jobs?view=published&sort=newest'), api('/api/youtube/status').catch(() => ({}))]);
    const icon = p => ({ youtube: '▶️ YouTube', instagram: '📷 Instagram', facebook: '📘 Facebook' }[p] || p);
    pub.sort((a, b) => String(pubDate(b)).localeCompare(String(pubDate(a))));
    const hidden = pub.filter(j => { const y = ytOf(j); return y && yt[y.remote_id] === 'private'; });
    let h = `<button class="sh-back" data-go="home">← Ana sayfa</button><div class="sh-hello">📺 Yayındaki videolarım</div>`
      + `<p class="sh-line">YouTube'da sildiğin videolar birkaç saat içinde buradan da kendiliğinden kalkar.</p>`;
    if (hidden.length) {
      h += `<div class="sh-box"><div class="sh-boxt">🔒 YouTube'da gizli duran videolar (${hidden.length})</div>`
        + `<p class="sh-line">YouTube, otomatik yüklenen videoları şimdilik gizli yayınlıyor. Her birinin yanındaki düğmeye bas, `
        + `açılan YouTube Studio sayfasında <b>Görünürlük → Herkese açık → Kaydet</b> yap.</p>`
        + hidden.map(j => `<div class="sh-row"><span><b>${e(j.title || j.topic)}</b><br><span class="sh-line">${e(fmtDate(pubDate(j)))}</span></span>`
          + `<span><a class="sh-btn sh-go" style="text-decoration:none;display:inline-block" target="_blank" rel="noopener" href="https://studio.youtube.com/video/${e(ytOf(j).remote_id)}/edit">Herkese aç ↗</a></span></div>`).join('')
        + `</div>`;
    }
    h += pub.map(j => {
      const m = j.metrics || {};
      const y = ytOf(j);
      const lock = y && yt[y.remote_id] === 'private' ? ' <span class="sh-bad">🔒 gizli</span>' : (y && yt[y.remote_id] === 'unlisted' ? ' <span class="sh-bad">liste dışı</span>' : '');
      const links = (j.publications || []).filter(x => x.status === 'published').map(x =>
        x.remote_url ? `<a href="${e(x.remote_url)}" target="_blank" rel="noopener">${icon(x.platform)}</a>` : icon(x.platform)).join(' · ');
      return `<div class="sh-row"><span><b>${e(j.title || j.topic)}</b>${lock}<br><span class="sh-line">📅 ${e(fmtDate(pubDate(j)) || 'tarih yok')} · ${links}</span></span>`
        + `<span style="text-align:right;white-space:nowrap"><b>${Number(m.views || 0)}</b> izlenme<br><span class="sh-line">${Number(m.likes || 0)} beğeni</span></span></div>`;
    }).join('');
    root().innerHTML = h;
    bind();
  }

  function drawingsSoon() {
    root().innerHTML = `<button class="sh-back" data-go="home">← Ana sayfa</button><div class="sh-hello">🎨 Çizim ekle</div>`
      + `<p class="sh-status">Bu bölüm hazırlanıyor: yakında burada da "istemi kopyala → ChatGPT/Claude'a yapıştır → cevabı buraya yapıştır" adımlarıyla yeni çizimler ekleyebileceksin.</p>`;
    bind();
  }

  function bind() {
    root().querySelectorAll('[data-go]').forEach(b => b.onclick = ev => {
      ev.preventDefault();
      const to = b.dataset.go;
      if (to === 'home') return home();
      if (to === 'review') return review();
      if (to === 'published') return published();
      if (to === 'drawings') return (window.openDrawings ? window.openDrawings() : drawingsSoon());
      if (typeof go === 'function') go(to);
    });
    root().querySelectorAll('[data-act]').forEach(b => b.onclick = async () => {
      const id = b.dataset.id, act = b.dataset.act;
      const msg = root().querySelector(`#msg-${id}`);
      const say = t => { if (msg) msg.textContent = t; else if (typeof toast === 'function') toast(t); };
      try {
        if (act === 'no') { root().querySelector(`#why-${id}`).style.display = 'block'; return; }
        b.disabled = true;
        if (act === 'approve') { await call(id, 'approve', { human_confirmed: true, note: 'Basit panel onayı' }); say('✅ Sıraya kondu. Sıradaki yayın saatinde çıkacak.'); }
        if (act === 'publish') { await call(id, 'approve', { human_confirmed: true, note: 'Basit panel onayı' }); await call(id, 'publish_now'); say('🚀 Yayına gönderildi. Birkaç dakika içinde çıkar.'); }
        if (act === 'publishpool') { await call(id, 'publish_now'); say('🚀 Yayına gönderildi.'); }
        if (act === 'unreserve') { await call(id, 'unreserve'); say('↩ Geri alındı.'); }
        if (act === 'reject') {
          const why = root().querySelector(`#why-${id} input`).value || 'Beğenmedim';
          await call(id, 'reject', { note: why }); say('👍 Tamam, bu video yayınlanmayacak. Benzer konular daha az seçilecek.');
        }
        setTimeout(() => (mode === 'review' ? review() : home()), 1500);
      } catch (err) { b.disabled = false; say('Olmadı: ' + err.message); }
    });
  }

  window.openSimpleHome = home;
  const nav = document.querySelector('.nav[data-view="home"]');
  if (nav) nav.addEventListener('click', () => home());
  // open the simple home first
  const start = () => { if (typeof go === 'function') { go('home'); home(); } };
  if (document.readyState === 'complete') start(); else window.addEventListener('load', start);
})();
