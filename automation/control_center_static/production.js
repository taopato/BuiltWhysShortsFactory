// Studio production line: which video, which step, how far, how long left. Polls /api/studio/progress.
(() => {
  const style = document.createElement('style');
  style.textContent = `
  .sp-job{border:1px solid rgba(var(--fg-rgb),.08);border-radius:14px;padding:14px 16px;margin:10px 0;background:rgba(var(--fg-rgb),.02)}
  .sp-head{display:flex;justify-content:space-between;gap:12px;align-items:baseline;flex-wrap:wrap}
  .sp-head strong{font-size:1.05rem}
  .sp-kind{font-size:.75rem;padding:2px 8px;border-radius:99px;background:rgba(255,197,61,.15);color:#ffc53d;margin-left:8px}
  .sp-pct{font-size:1.6rem;font-weight:800}
  .sp-eta{opacity:.75;font-size:.85rem}
  .sp-bar{height:10px;border-radius:99px;background:rgba(var(--fg-rgb),.08);overflow:hidden;margin:8px 0 12px}
  .sp-bar>i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,#ffc53d,#50e196);transition:width .8s}
  .sp-steps{display:grid;gap:6px}
  .sp-step{display:grid;grid-template-columns:22px 1fr 90px 56px;gap:8px;align-items:center;font-size:.88rem}
  .sp-step .mini{height:6px;border-radius:99px;background:rgba(var(--fg-rgb),.07);overflow:hidden}
  .sp-step .mini>i{display:block;height:100%;background:#ffc53d}
  .sp-step.done{opacity:.75}
  .sp-step.done .mini>i{background:#50e196}
  .sp-step.failed .mini>i{background:#ff5c5c}
  .sp-step.pending{opacity:.45}
  .sp-ic{text-align:center}
  .sp-step.active .sp-ic{animation:sp-blink 1s infinite}
  @keyframes sp-blink{50%{opacity:.3}}
  .sp-sub{margin-top:14px;font-size:.85rem}
  .sp-sub h4{margin:0 0 6px;font-size:.8rem;letter-spacing:.06em;opacity:.7;text-transform:uppercase}
  .sp-row{display:flex;justify-content:space-between;gap:10px;padding:5px 0;border-bottom:1px solid rgba(var(--fg-rgb),.05)}
  .sp-ok{color:#50e196}
  .sp-bad{color:#ff5c5c}
  .sp-wait{color:#ffc53d}
  .sp-muted{opacity:.7}
  .sp-summary{padding:4px 2px 10px}
  .sp-headline{font-size:1.05rem;font-weight:600;margin:0 0 10px;line-height:1.45}
  .sp-stock{display:flex;align-items:baseline;gap:10px;margin-top:6px}
  .sp-stock b{font-size:1.3rem}
  .sp-bar-stock>i{background:linear-gradient(90deg,#5aa9ff,#50e196)}
  .sp-next ol{margin:6px 0 0 18px;padding:0}
  .sp-next li{margin:3px 0}
  .sp-details{margin-top:8px;border-top:1px solid rgba(var(--fg-rgb),.06);padding-top:8px}
  .sp-details>summary{cursor:pointer;opacity:.8;font-size:.9rem}`;
  document.head.appendChild(style);

  const e = v => (typeof esc === 'function' ? esc(String(v == null ? '' : v)) : String(v == null ? '' : v));
  const dur = s => {
    if (s == null) return '';
    if (s < 60) return `${s} sn`;
    const m = Math.floor(s / 60), r = s % 60;
    return r ? `${m} dk ${r} sn` : `${m} dk`;
  };
  const icon = { done: '✓', active: '●', failed: '✗', pending: '○' };
  const revState = {
    queued: ['Sırada', 'sp-wait'], working: ['Hazırlanıyor', 'sp-wait'], done: ['Hazır', 'sp-ok'],
    needs_developer: ['Yeni çizim gerekiyor', 'sp-bad'], failed: ['Olmadı', 'sp-bad'],
  };
  const revType = {
    visuals: 'Görsel', hook: 'İlk 3 sn', script: 'Senaryo', voice: 'Ses', subtitles: 'Altyazı',
    metadata: 'Başlık/açıklama', full: 'Tamamen', topic: 'Konu',
  };
  let last = null;

  function stepRow(s) {
    let right = '';
    if (s.state === 'done' && s.seconds != null) right = dur(s.seconds);
    else if (s.state === 'active') right = `%${s.pct}`;
    return `<div class="sp-step ${s.state}"><span class="sp-ic">${icon[s.state] || '○'}</span>`
      + `<span>${e(s.label)}${s.detail ? ` <span class="sp-muted">· ${e(s.detail)}</span>` : ''}</span>`
      + `<span class="mini"><i style="width:${s.pct}%"></i></span><span class="sp-muted">${right}</span></div>`;
  }

  function jobCard(j) {
    let eta = '';
    if (j.stale) eta = '<span class="sp-bad">20 dakikadır ilerleme yok, takılmış olabilir</span>';
    else if (j.eta_seconds != null) eta = `Yaklaşık ${dur(j.eta_seconds)} kaldı`;
    return `<div class="sp-job"><div class="sp-head"><div><strong>${e(j.title)}</strong>`
      + `${j.kind === 'revision' ? '<span class="sp-kind">REVİZYON</span>' : ''}<div class="sp-eta">${eta}</div></div>`
      + `<span class="sp-pct">%${j.overall}</span></div><div class="sp-bar"><i style="width:${j.overall}%"></i></div>`
      + `<div class="sp-steps">${j.steps.map(stepRow).join('')}</div></div>`;
  }

  function render(d) {
    const live = document.querySelector('#productionLive');
    const box = document.querySelector('#currentProduction');
    if (!live || !box || !d) return;
    const busy = d.active.length > 0;
    live.textContent = busy ? 'CANLI' : d.worker.label.toLocaleUpperCase('tr-TR');
    live.className = `chip ${busy ? 'approved' : d.worker.state === 'error' ? 'rejected' : 'pending_review'}`;
    // --- simple summary: one sentence, stock, next three topics ---
    const st = d.stock || {};
    const target = st.target || 25, ready = st.ready || 0;
    const fill = Math.min(100, Math.round(100 * ready / target));
    let html = `<div class="sp-summary"><p class="sp-headline">${e(d.headline || '')}</p>`;
    if (busy) {
      const j = d.active[0];
      html += `<div class="sp-bar"><i style="width:${j.overall}%"></i></div>`;
    }
    html += `<div class="sp-stock"><span>Hazır video stoku</span><b>${ready} / ${target}</b>`
      + `<small class="sp-muted">${st.approved || 0} tanesi onaylı</small></div>`
      + `<div class="sp-bar sp-bar-stock"><i style="width:${fill}%"></i></div>`;
    if ((st.items || []).length) {
      const badge = v => v == null ? '<span class="sp-muted">—</span>'
        : `<b class="${v >= 75 ? 'sp-ok' : v >= 60 ? 'sp-wait' : 'sp-bad'}">${v}</b>`;
      html += `<div class="sp-next"><span class="sp-muted">Stoktaki videolar · viral tahmini</span>${st.items.map(it =>
        `<div class="sp-row"><span>${e(it.title)}${it.status === 'approved' ? ' <span class="sp-ok">· onaylı</span>' : ''}`
        + `${(it.bad || []).length ? `<br><small class="sp-bad">${e(it.bad[0])}</small>` : (it.good || []).length ? `<br><small class="sp-ok">${e(it.good[0])}</small>` : ''}</span>`
        + `${badge(it.viral)}</div>`).join('')}</div>`;
    }
    if ((d.next_topics || []).length) {
      html += `<div class="sp-next"><span class="sp-muted">Sıradaki konular</span><ol>${d.next_topics.map(t =>
        `<li>${e(t.topic)} <span class="sp-muted">· ${e(t.family)}</span></li>`).join('')}</ol></div>`;
    }
    const apiInfo = d.api || {};
    if (apiInfo.prepaid) {
      const out = apiInfo.state === 'out_of_credit';
      const pct = Math.max(0, Math.min(100, Math.round(100 * apiInfo.remaining_est / apiInfo.prepaid)));
      html += `<div class="sp-stock" style="margin-top:12px"><span>Claude API kredisi (tahmini)</span>`
        + `<b class="${out ? 'sp-bad' : pct < 20 ? 'sp-wait' : ''}">${out ? 'BİTTİ' : '$' + Number(apiInfo.remaining_est).toFixed(2) + ' / $' + Number(apiInfo.prepaid).toFixed(0)}</b>`
        + `<small class="sp-muted">bu ay $${Number(apiInfo.spent_month).toFixed(3)} · aylık tavan $${Number(apiInfo.month_cap).toFixed(0)}</small></div>`
        + `<div class="sp-bar"><i style="width:${out ? 0 : pct}%;${out ? '' : pct < 20 ? 'background:#ffc53d' : ''}"></i></div>`;
      if (out) html += `<p class="sp-bad" style="margin:6px 0 0">Claude API kredisi bitti. console.anthropic.com → Billing'den yükleyin. O zamana kadar viral konu senaryoları ve revizyonlar duruyor; hazır şablonlar ücretsiz üretilmeye devam ediyor.</p>`;
      else if (apiInfo.state === 'auth_error') html += `<p class="sp-bad" style="margin:6px 0 0">Claude API anahtarı reddedildi; anahtarın süresi dolmuş olabilir.</p>`;
    }
    html += `</div><details class="sp-details"><summary>Ayrıntılar</summary>`;
    html += busy ? d.active.map(jobCard).join('') : '';
    if (d.revisions.length) {
      html += `<div class="sp-sub"><h4>Revizyonlar</h4>${d.revisions.map(r => {
        const [lbl, cls] = revState[r.state] || [r.state, 'sp-muted'];
        let extra = '';
        if (r.reason) extra = `<br><small class="sp-bad">${e(r.reason)}</small>`;
        else if (r.changed) extra = `<br><small class="sp-ok">${e(r.changed)}</small>`;
        return `<div class="sp-row"><span>${e(revType[r.type] || r.type)}: <span class="sp-muted">${e(r.note || '—')}</span>${extra}</span><b class="${cls}">${e(lbl)}</b></div>`;
      }).join('')}</div>`;
    }
    if (d.recent.length) {
      html += `<div class="sp-sub"><h4>Son biten işler</h4>${d.recent.map(j => {
        const ok = j.result === 'ready_for_review';
        const took = j.finished && j.started ? dur(Math.round(j.finished - j.started)) : '';
        let why = !ok && j.reason ? `<br><small class="sp-bad">${e(j.reason)}</small>` : '';
        if (j.viral && j.viral.score != null) why += `<br><small class="sp-muted">Viral tahmini ${j.viral.score}</small>`;
        return `<div class="sp-row"><span>${e(j.title)}${j.kind === 'revision' ? ' <span class="sp-muted">(revizyon)</span>' : ''}${why}</span>`
          + `<span><b class="${ok ? 'sp-ok' : 'sp-bad'}">${e(j.result_label)}</b> <span class="sp-muted">${took}</span></span></div>`;
      }).join('')}</div>`;
    }
    const pool = d.pool || {};
    const fam = { elevator: 'Asansör', locks: 'Kilit', pressure_shape: 'Basınç/şekil', measuring: 'Ölçüm', plumbing: 'Tesisat', engine: 'Motor', gears: 'Dişli', stapler: 'Zımba', seatbelt: 'Emniyet kemeri' };
    const tstate = { pending: ['Sırada', 'sp-muted'], producing: ['Üretiliyor', 'sp-wait'], ready_for_review: ['Panele geldi', 'sp-ok'],
      rejected_auto: ['Elendi', 'sp-bad'], failed: ['Hata', 'sp-bad'] };
    const k = n => (n >= 1000000 ? (n / 1000000).toFixed(1) + 'M' : n >= 1000 ? Math.round(n / 1000) + 'B' : String(n || 0));
    if ((pool.topics || []).length) {
      html += `<div class="sp-sub"><h4>Viral konu havuzu <span class="sp-muted">· ${pool.videos_measured} video ölçüldü</span></h4>${pool.topics.map(t => {
        const [lbl, cls] = tstate[t.state] || [t.state, 'sp-muted'];
        const b = t.best || {};
        const ev = b.views_per_day ? `<br><small class="sp-muted">Kanıt: benzer Short günde ${k(b.views_per_day)} izlenme${b.multiple ? `, kanalının ${Math.round(b.multiple)} katı` : ''}</small>` : '';
        return `<div class="sp-row"><span><b>${t.score}</b> · ${e(t.topic)} <span class="sp-muted">(${e(fam[t.family] || t.family)})</span>${ev}</span><b class="${cls}">${e(lbl)}</b></div>`;
      }).join('')}</div>`;
    } else if (pool.research_at === '') {
      html += `<div class="sp-sub"><h4>Viral konu havuzu</h4><p class="sp-muted">İlk araştırma bekleniyor.</p></div>`;
    }
    if ((pool.wishlist || []).length) {
      html += `<div class="sp-sub"><h4>Viral ama henüz çizemediğimiz konular</h4>${pool.wishlist.map(w =>
        `<div class="sp-row"><span>${e(w.family)} <span class="sp-muted">· ör. ${e(w.example)}</span></span><b class="sp-wait">talep ${w.demand}</b></div>`).join('')}</div>`;
    }
    html += `<p class="sp-muted" style="margin-top:10px;font-size:.8rem">Formül: viral tahmini = açılış %35 + konu %25 + tempo %20 + süre %20</p>`;
    html += `</details>`;
    const open = box.querySelector('details.sp-details')?.open;  // keep "Ayrıntılar" open across refreshes
    box.innerHTML = html;
    if (open) box.querySelector('details.sp-details').open = true;
  }

  async function refresh(force) {
    // poll only while visible, but always draw once on load so the box never sits on "Kontrol ediliyor"
    if (typeof api !== 'function' || (document.hidden && !force && last)) return;
    try {
      last = await api('/api/studio/progress');
      render(last);
    } catch (_) {
      // keep the last view; the connection indicator already shows outages
    }
  }

  const base = window.renderDashboard;
  window.renderDashboard = function renderDashboardWithStudio() {
    if (typeof base === 'function') base();
    if (last) render(last);
    refresh();
  };
  setInterval(refresh, 4000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(true); });
  refresh(true);
})();
