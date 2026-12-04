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
    border:1px solid rgba(var(--fg-rgb),.12);background:rgba(var(--fg-rgb),.04);color:inherit;font:inherit}
  .sh-big:hover{background:rgba(255,197,61,.08);border-color:rgba(255,197,61,.5)}
  .sh-big .ic{font-size:2rem}.sh-big .t{font-size:1.15rem;font-weight:800}.sh-big .d{opacity:.75;font-size:.92rem}
  .sh-badge{display:inline-block;background:#ffc53d;color:#111;border-radius:99px;padding:1px 9px;font-weight:800;margin-left:6px}
  .sh-line{opacity:.75;font-size:.9rem;margin:6px 0}
  .sh-back{margin:0 0 14px;padding:8px 14px;border-radius:10px;border:1px solid rgba(var(--fg-rgb),.15);background:transparent;color:inherit;cursor:pointer;font-size:1rem}
  .sh-card{border:1px solid rgba(var(--fg-rgb),.1);border-radius:18px;padding:14px;margin:0 0 16px;background:rgba(var(--fg-rgb),.03);
    display:grid;grid-template-columns:minmax(200px,300px) 1fr;gap:16px}
  .sh-card video{width:100%;border-radius:12px;background:#000;aspect-ratio:9/16}
  .sh-card h3{margin:0 0 6px;font-size:1.15rem}
  .sh-btns{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}
  .sh-btn{padding:12px 16px;border-radius:12px;border:0;font-size:1rem;font-weight:700;cursor:pointer}
  .sh-ok{background:#50e196;color:#0b1a12}.sh-go{background:#ffc53d;color:#1a1405}.sh-no{background:rgba(255,92,92,.18);color:#ff8a8a}
  .sh-gray{background:rgba(var(--fg-rgb),.08);color:inherit}
  .sh-note{width:100%;margin-top:8px;padding:8px;border-radius:10px;background:rgba(0,0,0,.25);color:inherit;border:1px solid rgba(var(--fg-rgb),.15)}
  .sh-row{display:flex;justify-content:space-between;gap:12px;padding:12px 0;border-bottom:1px solid rgba(var(--fg-rgb),.07)}
  .sh-good{color:#50e196}.sh-bad{color:#ff8a8a}
  .sh-box{border:1px solid rgba(var(--fg-rgb),.12);border-radius:18px;padding:14px 18px;margin:0 0 14px;background:rgba(var(--fg-rgb),.03)}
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

  // Plain-Turkish reason for a failed attempt or an idle worker (the raw reasons are English engineering text).
  const whyTr = r => {
    r = String(r || '').toLowerCase();
    if (!r) return '';
    if (r.includes('fact-check') || r.includes('fact check')) return 'Bilgi kontrolünden geçemedi';
    if (r.includes('readable source')) return 'Yeterli kaynak bulunamadı';
    if (r.includes('storyboard invalid') || r.includes('invalid')) return 'Senaryo kurallara uymadı';
    if (r.includes('month cap')) return "Bu ayın Claude bütçesi (4 $) doldu";
    if (r.includes('cap')) return 'Video başı bütçe sınırına takıldı';
    if (r.includes('no_fit') || r.includes('does not fit')) return 'Konu mevcut çizimlerle anlatılamadı';
    if (r.includes('videos waiting')) return 'Stok dolu, yeni videoya gerek yok';
    if (r.includes('daily limit')) return 'Günlük video sayısına ulaşıldı';
    if (r.includes('failed') && r.includes('today')) return 'Araştırma konularında bugün çok deneme başarısız oldu; yarın tekrar dener (senin konuların bundan etkilenmez)';
    if (r.includes('no drawable topic') || r.includes('no unused')) return 'Üretilecek konu kalmadı → "Konu ekle"';
    if (r.includes('quality') || r.includes('qa')) return 'Kalite kontrolünde elendi';
    return 'Teknik bir sorun';
  };
  const ago = ts => {
    const t = typeof ts === 'number' ? ts * 1000 : Date.parse(ts);
    if (!t) return '';
    const m = Math.round((Date.now() - t) / 60000);
    return m < 1 ? 'az önce' : m < 60 ? `${m} dk önce` : m < 1440 ? `${Math.round(m / 60)} saat önce` : `${Math.round(m / 1440)} gün önce`;
  };

  function factoryBox(p, tp, light, pendingN, poolN, credit) {
    const w = p.worker || {};
    const act = (p.active || [])[0];
    let now;
    if (act) {
      const step = (act.steps || []).find(s => (s.state === 'active' || s.state === 'running')) || (act.steps || []).find(s => s.state === 'pending') || {};
      const eta = act.eta_seconds ? ` · yaklaşık ${Math.max(1, Math.round(act.eta_seconds / 60))} dk kaldı` : '';
      now = `🎬 <b>Şu an video yapıyor:</b> ${e(act.title)}<br>Adım: <b>${e(step.label || 'hazırlanıyor')}</b> · %${act.overall || 0} bitti${eta}`
        + `<div style="height:8px;border-radius:6px;background:rgba(var(--fg-rgb),.1);margin-top:6px"><div style="height:8px;border-radius:6px;background:#50e196;width:${Math.min(100, act.overall || 0)}%"></div></div>`;
    } else if (w.state === 'producing') now = `🎬 <b>Şu an video yapıyor:</b> ${e(w.topic || '')}`;
    else if (w.state === 'drawing') now = '🎨 <b>Şu an bir çizimin önizleme videosunu hazırlıyor.</b>';
    else if (w.state === 'revising') now = '✏️ <b>Şu an istediğin düzeltmeyi yapıyor.</b>';
    else if (w.state === 'error') now = `🔴 <b>Bir hata oldu:</b> ${e(whyTr(w.reason))}. Birkaç dakika sonra kendisi tekrar dener.`;
    else now = `⏸ <b>Şu an bekliyor:</b> ${e(whyTr(w.reason) || 'yeni iş yok')}. En geç 10 dakikada bir tekrar bakar.`;
    const q = tp.queue || [], done = tp.done || [];
    const cnt = (arr, ss) => arr.filter(t => ss.includes(t.state)).length;
    const topics = `Sırada <b>${cnt(q, ['pending'])}</b> · yapılıyor <b>${cnt(q, ['producing'])}</b> · çizim bekliyor <b>${cnt(q, ['needs_family'])}</b>`
      + ` · videosu çıktı <b>${cnt(done, ['ready_for_review', 'approved', 'published'])}</b> · üretilemedi <b>${cnt(done, ['failed', 'rejected_auto'])}</b>`;
    const recent = (p.recent || []).slice().sort((a, b) => (b.updated || 0) - (a.updated || 0)).slice(0, 5).map(r => {
      const okRes = r.result && !['failed', 'error', 'rejected_auto'].includes(r.result);
      const mark = r.result ? (okRes ? '✅' : '❌') : '⏳';
      const why = r.result && !okRes ? ` — <span style="opacity:.75">${e(whyTr(r.reason))}</span>` : (r.result_label ? ` — ${e(r.result_label)}` : '');
      return `<li>${mark} ${e(r.title)}${why} <span style="opacity:.55">(${ago(r.updated)})</span></li>`;
    }).join('');
    const next = (p.next_topics || []).slice(0, 3).map(t => `<li>${e(t.topic)}</li>`).join('');
    const api = p.api || {};
    const money = api.month_cap ? `Bu ay harcanan: <b>$${Number(api.spent_month || 0).toFixed(2)}</b> / $${api.month_cap}` : '';
    return `<div class="sh-box"><div class="sh-boxt">${light} Fabrika şu an ne yapıyor?</div>`
      + `<p class="sh-status" style="margin:6px 0">${now}</p>`
      + `<p class="sh-line" style="opacity:.6;margin:0">Son haber: ${ago(w.updated) || '—'}</p>`
      + `<p class="sh-line">📋 <b>Senin konuların:</b> ${topics}</p>`
      + `<p class="sh-line">🎬 Onayını bekleyen video: <b>${pendingN}</b> · 📅 Onaylanmış, yayın sırasında: <b>${poolN}</b></p>`
      + (next ? `<details><summary class="sh-line" style="cursor:pointer">⏭ Sıradaki konular</summary><ol class="sh-todo">${next}</ol></details>` : '')
      + (recent ? `<details open><summary class="sh-line" style="cursor:pointer">🕘 Son denemeler</summary><ul class="sh-todo" style="list-style:none;padding-left:4px">${recent}</ul></details>` : '')
      + `<p class="sh-line" style="opacity:.75">${money}${money && credit ? ' · ' : ''}${credit ? '💳 ' + e(credit) : ''}</p></div>`;
  }

  // The whole factory as one assembly line: where every video is right now, and which station is working.
  function factoryLine(p, ready, pendingN, poolN, pubN) {
    const act = (p.active || [])[0];
    const steps = {};
    ((act && act.steps) || []).forEach(s => { steps[s.key] = s; });
    const group = keys => {
      const ss = keys.map(k => steps[k]).filter(Boolean);
      if (!ss.length) return { state: '', pct: 0 };
      const r = ss.find(s => (s.state === 'active' || s.state === 'running'));
      if (r) return { state: 'live', pct: r.pct || 0 };
      if (ss.every(s => s.state === 'done')) return { state: 'done', pct: 100 };
      return { state: '', pct: 0 };
    };
    const work = (icon, label, keys) => {
      const g = group(keys);
      return [icon, label, g.state === 'live' ? `%${g.pct}` : g.state === 'done' ? '✓' : '·', g.state];
    };
    const st = [
      ['💡', 'Konular sırada', ready, ready < 3 ? 'need' : ''],
      work('✍️', 'Senaryo ve bilgi kontrolü', ['script']),
      work('🎙', 'Seslendirme', ['voice']),
      work('🎨', 'Çizim ve animasyon', ['timeline', 'hook', 'render']),
      work('🎚', 'Ses miksajı', ['mix']),
      work('⭐', 'Kalite kontrolü', ['qa']),
      ['👀', 'Senin onayın', pendingN, pendingN ? 'need' : ''],
      ['📅', 'Yayın sırası', poolN, ''],
      ['🚀', 'Yayında', pubN, 'done'],
    ];
    const head = act ? `Şu an hatta: <b>${e(act.title)}</b>` : 'Hat şu an boşta; yeni iş gelince kendiliğinden başlar.';
    return `<div class="tw-line"><div class="tw-line-head"><b>🏭 Fabrika hattı</b><small>${head}</small></div>`
      + `<div class="tw-stations">${st.map(([i, l, n, c]) => `<div class="tw-st ${c}"><span class="i">${i}</span><span class="n">${e(n)}</span><span class="l">${e(l)}</span></div>`).join('')}</div>`
      + `<div class="tw-legend"><span><i style="background:var(--aqua)"></i>şu an çalışan istasyon</span><span><i style="background:var(--gold)"></i>senin dikkatini istiyor</span><span><i style="background:var(--good)"></i>tamamlandı</span></div></div>`;
  }

  function hero(pendingN, poolN, pubN, views) {
    const h = Number(new Date().toLocaleString('en-US', { timeZone: 'Europe/Istanbul', hour: 'numeric', hour12: false }));
    const hi = h < 6 ? 'İyi geceler' : h < 12 ? 'Günaydın' : h < 18 ? 'İyi günler' : 'İyi akşamlar';
    const now = new Date().toLocaleString('tr-TR', { timeZone: 'Europe/Istanbul', weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
    return `<div class="tw-hero"><div><span class="tw-kicker">BuiltWhys Shorts Fabrikası</span>`
      + `<h2>${hi} Tarık 👋</h2><p>Fikirden yayına kadar her adım burada. Sen konu ve çizim ver, fabrika gerisini yapar. <span style="opacity:.7">(${e(now)} · TR saati)</span></p>`
      + `<div class="tw-pills"><span>🎬 ${pendingN} onay bekliyor</span><span>📅 ${poolN} yayın sırasında</span><span>📺 ${pubN} yayında</span><span>👁 ${views} izlenme</span></div></div>`
      + `<img class="tw-hero-mark" src="/assets/takosware-mark-white.png" alt="Takosware"></div>`;
  }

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
    root().innerHTML = hero(pending.length, pool.length, pub.length, views)
      + factoryLine(p, ready, pending.length, pool.length, pub.length)
      + factoryBox(p, tp, light, pending.length, pool.length, credit)
      + `<div class="sh-box"><div class="sh-boxt">✅ Senin yapman gerekenler</div>`
      + (todo ? `<ol class="sh-todo">${todo}</ol>` : `<p class="sh-status" style="margin:4px 0 0">Şu an yapman gereken bir şey yok. Fabrika kendi kendine çalışıyor. 🎉</p>`)
      + `</div>`
      + `<div class="sh-grid">`
      + `<button class="sh-big" data-go="review"><span class="ic">🎬</span><span class="t">Videoları izle ve karar ver${pending.length ? `<span class="sh-badge">${pending.length}</span>` : ''}</span><span class="d">Yeni videoları izle. Beğendiysen yayınla, beğenmediysen söyle.</span></button>`
      + `<button class="sh-big" data-go="topics"><span class="ic">💡</span><span class="t">Konu ekle</span><span class="d">ChatGPT veya Claude'dan konu al, buraya yapıştır. Sırada ${ready} konu var.</span></button>`
      + `<button class="sh-big" data-go="drawings"><span class="ic">🎨</span><span class="t">Çizim ekle${dwBadge}</span><span class="d">${dwText}</span></button>`
      + `<button class="sh-big" data-go="published"><span class="ic">📺</span><span class="t">Yayındaki videolarım${hidden ? `<span class="sh-badge">${hidden} gizli</span>` : ''}</span><span class="d">${pub.length} video · toplam ${views} izlenme</span></button>`
      + `</div>`
      + `<p class="sh-line"><a href="#" data-go="overview">⚙️ Gelişmiş panel</a> (ayrıntılı ayarlar, takvim, analitik)</p>`
      + `<div class="tw-footer"><img src="/assets/takosware-mark-white.png" alt=""><span>BuiltWhys, <a href="https://takosware.com" target="_blank" rel="noopener">Tarık Çetintürk · Takosware</a> tarafından tasarlandı ve geliştirildi.</span></div>`;
    bind();
  }

  let reviewSort = localStorage.getItem('bwReviewSort') || 'score';
  const scoreOf = j => { const v = viral(j); return Number((v && v.score) || j.candidate_score || 0); };
  const sortJobs = list => {
    const by = {
      score: (a, b) => scoreOf(b) - scoreOf(a),
      newest: (a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')),
      oldest: (a, b) => String(a.created_at || '').localeCompare(String(b.created_at || '')),
    }[reviewSort] || ((a, b) => scoreOf(b) - scoreOf(a));
    return list.slice().sort(by);
  };
  const scoreChip = n => `<span class="sh-badge" style="background:${n >= 80 ? '#2e9e62' : n >= 65 ? '#b8860b' : '#a33'}">${n}/100</span>`;
  // the server speaks English engineering; the owner reads Turkish
  const errTr = m => {
    m = String(m || '');
    if (/production quality gate/i.test(m)) return 'Videoda teknik bir sorun var (' + m.replace(/^.*approval:\s*/i, '') + ')';
    if (/originality|policy/i.test(m)) return 'Kurallara uygunluk kontrolünden geçmedi: ' + m.replace(/^.*approval:\s*/i, '');
    if (/watch the complete video/i.test(m)) return 'Önce videoyu sonuna kadar izlemelisin.';
    if (/publishing is disabled|publishing_disabled/i.test(m)) return 'Yayınlama ayarı kapalı.';
    if (/only approved/i.test(m)) return 'Önce videoyu onaylaman gerekiyor.';
    return m;
  };

  async function review() {
    mode = 'review';
    const [pending0, pool0] = await Promise.all([api('/api/jobs?view=pending'), api('/api/jobs?view=pool')]);
    const pending = sortJobs(pending0), pool = sortJobs(pool0);
    const opt = (v, t) => `<option value="${v}" ${reviewSort === v ? 'selected' : ''}>${t}</option>`;
    let html = `<button class="sh-back" data-go="home">← Ana sayfa</button>`
      + `<div class="sh-hello">🎬 Videoları izle ve karar ver</div>`
      + `<p class="sh-status">Videoyu izle, sonra bir düğmeye bas. Sen onaylarsan puanı düşük olsa da yayına girer; sadece teknik bozukluk (ses yok, görüntü bozuk) engeller.</p>`
      + `<p class="sh-line">Sırala: <select id="shSort" style="font-size:1rem;padding:4px 8px;border-radius:8px">`
      + opt('score', '⭐ Puana göre (en yüksek önce)') + opt('newest', '🆕 En yeni önce') + opt('oldest', '⏳ En eski önce') + `</select>`
      + ` · Bekleyen: <b>${pending.length}</b> · Sırada: <b>${pool.length}</b></p>`;
    if (!pending.length) html += `<p class="sh-status">🎉 Şu an bekleyen yeni video yok.</p>`;
    html += pending.map(j => {
      const v = viral(j);
      const note = v ? `<p class="sh-line">${(v.good || [])[0] ? `<span class="sh-good">👍 ${e(v.good[0])}</span> ` : ''}${(v.bad || []).slice(0, 2).map(x => `<br><span class="sh-bad">👎 ${e(x)}</span>`).join('')}</p>` : '';
      const made = j.created_at ? `<p class="sh-line" style="opacity:.6">Hazırlandı: ${e(fmtDate(j.created_at))}</p>` : '';
      return `<div class="sh-card"><video controls playsinline preload="metadata" src="/api/jobs/${j.id}/video"></video><div>`
        + `<h3>${scoreChip(scoreOf(j))} ${e(j.title || j.topic)}</h3>${note}${made}`
        + `<div class="sh-btns"><button class="sh-btn sh-ok" data-act="approve" data-id="${j.id}">✅ Güzel, sıraya koy</button>`
        + `<button class="sh-btn sh-go" data-act="publish" data-id="${j.id}">🚀 Hemen yayınla</button>`
        + `<button class="sh-btn sh-no" data-act="no" data-id="${j.id}">👎 Beğenmedim</button></div>`
        + `<div id="why-${j.id}" style="display:none"><input class="sh-note" placeholder="Neden beğenmedin? (istersen boş bırak)"><div class="sh-btns"><button class="sh-btn sh-no" data-act="reject" data-id="${j.id}">Gönder</button></div></div>`
        + `<p class="sh-line" id="msg-${j.id}"></p></div></div>`;
    }).join('');
    if (pool.length) {
      html += `<div class="sh-hello" style="font-size:1.15rem;margin-top:10px">📦 Yayın sırasında bekleyenler</div>`
        + pool.map(j => `<div class="sh-row"><span>${scoreChip(scoreOf(j))} ${e(j.title || j.topic)}<span id="msg-${j.id}" class="sh-line"></span></span><span>`
          + `<button class="sh-btn sh-go" data-act="publishpool" data-id="${j.id}">🚀 Hemen yayınla</button> `
          + `<button class="sh-btn sh-gray" data-act="unreserve" data-id="${j.id}">↩ Geri al</button></span></div>`).join('');
    }
    root().innerHTML = html;
    bind();
    const sel = root().querySelector('#shSort');
    if (sel) sel.onchange = () => { reviewSort = sel.value; localStorage.setItem('bwReviewSort', reviewSort); review(); };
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
      } catch (err) { b.disabled = false; say('Olmadı: ' + errTr(err.message)); }
    });
  }

  window.openSimpleHome = home;
  const nav = document.querySelector('.nav[data-view="home"]');
  if (nav) nav.addEventListener('click', () => home());
  // open the simple home first
  const start = () => { if (typeof go === 'function') { go('home'); home(); } };
  if (document.readyState === 'complete') start(); else window.addEventListener('load', start);
})();
