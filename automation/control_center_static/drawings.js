// "🎨 Çizim ekle": the owner gets a new drawing from ChatGPT/Claude (free) and pastes it. One screen, big buttons.
// Opened from the simple home (simple.js calls window.openDrawings). Uses simple.js styles (sh-*).
(() => {
  const style = document.createElement('style');
  style.textContent = `
  .dw-step{border:1px solid rgba(var(--fg-rgb),.1);border-radius:18px;padding:16px;margin:0 0 14px;background:rgba(var(--fg-rgb),.03)}
  .dw-step h3{margin:0 0 8px;font-size:1.15rem}
  .dw-num{display:inline-block;width:30px;height:30px;border-radius:50%;background:#ffc53d;color:#111;text-align:center;line-height:30px;font-weight:800;margin-right:8px}
  .dw-topic{display:flex;gap:10px;align-items:flex-start;padding:8px 0;border-bottom:1px solid rgba(var(--fg-rgb),.06);cursor:pointer}
  .dw-topic input{width:22px;height:22px;margin-top:2px}
  .dw-area{width:100%;min-height:140px;border-radius:12px;padding:10px;background:rgba(0,0,0,.25);color:inherit;border:1px solid rgba(var(--fg-rgb),.15);font:13px monospace}
  .dw-card{border:1px solid rgba(var(--fg-rgb),.12);border-radius:18px;padding:16px;margin:0 0 14px;background:rgba(var(--fg-rgb),.03)}
  .dw-card.ready{border-color:rgba(255,197,61,.6);background:rgba(255,197,61,.05)}
  .dw-card.bad{border-color:rgba(255,92,92,.5)}
  .dw-card.ok{border-color:rgba(80,225,150,.45)}
  .dw-card video{width:100%;max-width:300px;border-radius:12px;background:#000;aspect-ratio:9/16;display:block;margin:10px 0}
  .dw-state{font-size:1.1rem;margin:6px 0}
  .dw-small{opacity:.7;font-size:.88rem}
  .dw-prompt{white-space:pre-wrap;font-size:.8rem;max-height:160px;overflow:auto;background:rgba(0,0,0,.25);padding:10px;border-radius:10px;margin:8px 0}
  .dw-link{color:#5aa9ff;margin-right:14px}`;
  document.head.appendChild(style);
  const e = v => (typeof esc === 'function' ? esc(String(v == null ? '' : v)) : String(v == null ? '' : v));
  const root = () => document.querySelector('#homeRoot');
  let open = false, timer = null, chosen = null;

  function typing() {
    return [...root().querySelectorAll('textarea,input[type=text]')].some(x => x.value.trim() || document.activeElement === x);
  }

  async function copy(text, out) {
    try { await navigator.clipboard.writeText(text); out.textContent = '✓ Kopyalandı'; }
    catch (_) { out.textContent = 'Kopyalanamadı: kutudaki yazıyı seçip Ctrl+C yap'; }
  }

  function card(d) {
    const cls = { preview_ready: 'ready', fix_needed: 'bad', active: 'ok' }[d.state] || '';
    let h = `<div class="dw-card ${cls}"><div style="font-size:1.2rem;font-weight:800">${e(d.title_tr)}</div>`
      + `<div class="dw-state">${d.icon} ${e(d.state_tr)}</div>`;
    if (d.topics.length) h += `<div class="dw-small">Konu: ${d.topics.map(e).join(' · ')}</div>`;
    if (d.preview) h += `<video controls playsinline preload="metadata" src="/api/studio/drawings/${d.id}/preview?v=${d.version}"></video>`;
    if (d.state === 'preview_ready') {
      h += `<div class="sh-btns"><button class="sh-btn sh-ok" data-dw="approve" data-id="${d.id}">✅ Güzel, kullan</button>`
        + `<button class="sh-btn sh-no" data-dw="fixopen" data-id="${d.id}">✏️ Düzelt</button></div>`
        + `<div id="dwfix-${d.id}" style="display:none"><input type="text" class="sh-note" placeholder="Neyi değiştirelim? Örnek: araba daha büyük olsun, patlama daha belirgin olsun">`
        + `<div class="sh-btns"><button class="sh-btn sh-no" data-dw="fix" data-id="${d.id}">Gönder</button></div></div>`;
    }
    if (d.state === 'fix_needed') {
      if (d.owner_note) h += `<p class="dw-small">Senin notun: ${e(d.owner_note)}</p>`;
      else if (d.problem) h += `<p class="dw-small">Sorun: ${e(d.problem)}</p>`;
      h += `<p><b>1.</b> Bu düzeltme istemini kopyala ve <b>aynı sohbete</b> yapıştır:</p>`
        + `<div class="dw-prompt">${e(d.fix_prompt)}</div>`
        + `<button class="sh-btn sh-go" data-dw="copyfix" data-id="${d.id}">📋 Düzeltme istemini kopyala</button> <span id="dwc-${d.id}" class="sh-good"></span>`
        + `<p><b>2.</b> Gelen cevabın tamamını buraya yapıştır:</p>`
        + `<textarea class="dw-area" id="dwt-${d.id}" placeholder="Yapay zekânın cevabını olduğu gibi yapıştır"></textarea>`
        + `<div class="sh-btns"><button class="sh-btn sh-ok" data-dw="resend" data-id="${d.id}">📤 Gönder</button></div>`;
    }
    if (d.state === 'active') {
      h += `<p class="dw-small">${d.uses} konu bu çizimi kullanıyor.</p>`
        + `<div class="sh-btns"><button class="sh-btn sh-gray" data-dw="off" data-id="${d.id}">⏸ Kullanmayı durdur</button></div>`;
    }
    if (d.state === 'off') h += `<div class="sh-btns"><button class="sh-btn sh-ok" data-dw="on" data-id="${d.id}">▶ Yeniden kullan</button></div>`;
    h += `<p class="dw-small" id="dwm-${d.id}"></p><a href="#" class="dw-small" data-dw="delete" data-id="${d.id}">Bu çizimi sil</a></div>`;
    return h;
  }

  async function render() {
    const d = await api('/api/studio/drawings');
    if (!open) return;
    if (!d.waiting.some(t => t.id === chosen)) chosen = d.waiting.length ? d.waiting[0].id : null;
    const mine = d.drawings;
    const by = s => mine.filter(x => s.includes(x.state));
    const decide = by(['preview_ready']), fix = by(['fix_needed']), busy = by(['checking', 'rendering']);
    const done = by(['active', 'off']), used = by(['active']);
    const need = d.waiting.length;
    let todo;  // ONE clear next step, most urgent first
    if (decide.length) todo = `👀 <b>${decide.length} çizimin önizlemesi hazır.</b> Aşağıda videoyu izle: beğenirsen <b>✅ Güzel, kullan</b>, beğenmezsen <b>✏️ Düzelt</b>.`;
    else if (fix.length) todo = `🛠 <b>${fix.length} çizim düzeltme bekliyor.</b> Aşağıdaki düzeltme istemini kopyala, aynı sohbete yapıştır, gelen cevabı geri yapıştır.`;
    else if (busy.length) todo = `⏳ <b>Bekle:</b> ${busy.length} çizim kontrol ediliyor / önizlemesi çiziliyor. Birkaç dakika sonra bu sayfa kendini yenileyecek.`
      + (need ? ` İstersen bu sırada aşağıdan yeni çizim de yapabilirsin.` : '');
    else if (need) todo = `✏️ <b>${need} konunun çizimi yok.</b> O konuların videosu çizim gelene kadar yapılamaz. Aşağıdaki 3 adımla yeni çizim yap.`;
    else todo = `🎉 <b>Her şey tamam.</b> Senden beklenen bir şey yok. Yeni konu eklersen ve çizimi yoksa burada sana söylerim.`;
    const box = (n, label, color) => `<div style="flex:1;min-width:120px;border-radius:14px;padding:10px;background:rgba(var(--fg-rgb),.04);border:1px solid ${color}">`
      + `<div style="font-size:1.6rem;font-weight:800">${n}</div><div class="dw-small">${label}</div></div>`;
    let h = `<button class="sh-back" data-go="home">← Ana sayfa</button><div class="sh-hello" id="dwPage">🎨 Çizimler</div>`
      + `<div style="display:flex;gap:10px;flex-wrap:wrap;margin:6px 0 12px">`
      + box(used.length, 'çizim kullanılıyor ✅', 'rgba(80,225,150,.45)')
      + box(decide.length + fix.length, 'çizim senin kararını bekliyor', (decide.length + fix.length) ? 'rgba(255,197,61,.7)' : 'rgba(var(--fg-rgb),.1)')
      + box(busy.length, 'çizim hazırlanıyor', 'rgba(var(--fg-rgb),.1)')
      + box(need, 'konu çizim bekliyor', need ? 'rgba(255,92,92,.5)' : 'rgba(var(--fg-rgb),.1)') + `</div>`
      + `<div class="dw-step" style="border-color:rgba(255,197,61,.5)"><h3>👉 Şimdi ne yapmalısın?</h3><p style="margin:0;font-size:1.05rem">${todo}</p></div>`;
    if (decide.length || fix.length) h += `<div class="sh-hello" style="font-size:1.2rem">Senin kararını bekleyenler</div>` + decide.concat(fix).map(card).join('');
    if (busy.length) h += `<div class="sh-hello" style="font-size:1.2rem">Hazırlananlar (bir şey yapmana gerek yok)</div>` + busy.map(card).join('');
    if (done.length) h += `<details style="margin:6px 0 14px"><summary style="cursor:pointer;font-size:1.05rem">✅ Onayladığın çizimler (${done.length}) — görmek için tıkla</summary>`
      + done.map(card).join('') + `</details>`;
    h += `<div class="sh-hello" style="font-size:1.2rem;margin-top:10px">Yeni çizim yap</div>`
      + `<p class="dw-small">Çizimi Claude veya ChatGPT'ye ücretsiz yaptırırsın, buraya yapıştırırsın. Ben kontrol edip kısa bir önizleme videosu gösteririm; sen onaylayınca o konuların videoları üretilir.</p>`;
    if (!d.waiting.length) {
      h += `<p class="sh-status">🎉 Çizim bekleyen konu yok. Önce "💡 Konu ekle" ile konu ekleyebilirsin.</p>`;
    } else {
      h += `<div class="dw-step"><h3><span class="dw-num">1</span>Hangi konu için?</h3>`
        + `<p class="dw-small">Bir konu seç. Aynı çizime uyan başka konular varsa onları da işaretle (en çok 3: her konu 4-5 ayrı sahneyle çizilsin diye).</p>`
        + d.waiting.slice(0, 5).map(topicRow).join('')
        + (d.waiting.length > 5 ? `<details><summary class="dw-small" style="cursor:pointer;margin-top:8px">Diğer ${d.waiting.length - 5} konuyu göster</summary>`
          + d.waiting.slice(5, 30).map(topicRow).join('') + `</details>` : '') + `</div>`
        + `<div class="dw-step"><h3><span class="dw-num">2</span>İstemi kopyala, yapay zekâya ver</h3>`
        + `<div class="sh-btns"><button class="sh-btn sh-go" data-dw="copyprompt">📋 İstemi kopyala</button> <span id="dwcp" class="sh-good"></span></div>`
        + `<p>Sonra bunlardan birini aç, <b>yeni sohbet</b> başlat, yapıştır ve gönder:</p>`
        + `<p><a class="dw-link" href="https://claude.ai/new" target="_blank" rel="noopener">Claude'u aç</a>`
        + `<a class="dw-link" href="https://chatgpt.com/" target="_blank" rel="noopener">ChatGPT'yi aç</a></p></div>`
        + `<div class="dw-step"><h3><span class="dw-num">3</span>Gelen cevabı buraya yapıştır</h3>`
        + `<textarea class="dw-area" id="dwNew" placeholder="Yapay zekânın cevabının tamamını olduğu gibi yapıştır. Düzenlemene gerek yok."></textarea>`
        + `<div class="sh-btns"><button class="sh-btn sh-ok" data-dw="send">📤 Gönder</button></div><p id="dwNewMsg" class="sh-line"></p></div>`;
    }
    root().innerHTML = h;
    bind();
    clearTimeout(timer);
    if (d.busy) timer = setTimeout(refresh, 10000);
  }

  function topicRow(t) {
    return `<label class="dw-topic"><input type="checkbox" value="${t.id}" ${t.id === chosen ? 'checked' : ''}>`
      + `<span><b>${e(t.tr || t.en)}</b><br><span class="dw-small">${e(t.en)}</span></span></label>`;
  }

  function selected() {
    return [...root().querySelectorAll('.dw-topic input:checked')].map(x => x.value).slice(0, 3);
  }

  function bind() {
    root().querySelectorAll('[data-go]').forEach(b => b.onclick = ev => {
      ev.preventDefault(); open = false; clearTimeout(timer);
      if (window.openSimpleHome) window.openSimpleHome();
    });
    root().querySelectorAll('.dw-topic input').forEach(x => x.onchange = () => { if (x.checked) chosen = x.value; });
    root().querySelectorAll('[data-dw]').forEach(b => b.onclick = async ev => {
      ev.preventDefault();
      const id = b.dataset.id, act = b.dataset.dw;
      const msg = id ? root().querySelector(`#dwm-${id}`) : root().querySelector('#dwNewMsg');
      const say = t => { if (msg) msg.textContent = t; };
      try {
        if (act === 'copyprompt') {
          const ids = selected();
          if (!ids.length) { root().querySelector('#dwcp').textContent = 'Önce 1. adımda bir konu seç'; return; }
          const p = await api('/api/studio/drawings/prompt', { method: 'POST', body: JSON.stringify({ topic_ids: ids }) });
          return copy(p.prompt, root().querySelector('#dwcp'));
        }
        if (act === 'copyfix') {
          const d = await api('/api/studio/drawings');
          const it = d.drawings.find(x => x.id === id);
          return copy(it ? it.fix_prompt : '', root().querySelector(`#dwc-${id}`));
        }
        if (act === 'fixopen') { root().querySelector(`#dwfix-${id}`).style.display = 'block'; return; }
        if (act === 'delete' && !confirm('Bu çizim silinsin mi?')) return;
        b.disabled = true;
        if (act === 'send' || act === 'resend') {
          const box = act === 'send' ? root().querySelector('#dwNew') : root().querySelector(`#dwt-${id}`);
          const body = { text: box.value, topic_ids: act === 'send' ? selected() : [], drawing_id: act === 'resend' ? id : '' };
          const r = await api('/api/studio/drawings', { method: 'POST', body: JSON.stringify(body) });
          say(r.message);
          if (!r.ok) { b.disabled = false; return; }
          box.value = '';
        } else {
          const note = act === 'fix' ? (root().querySelector(`#dwfix-${id} input`).value || '') : '';
          await api(`/api/studio/drawings/${id}`, { method: 'POST', body: JSON.stringify({ action: act, note }) });
          say({ approve: '✅ Tamam! Bu çizimi bekleyen konular sıraya girdi.', fix: 'Not alındı. Aşağıdaki düzeltme istemini kullan.',
            off: 'Durduruldu.', on: 'Yeniden kullanılıyor.', delete: 'Silindi.' }[act] || 'Tamam');
        }
        setTimeout(render, 1200);
      } catch (err) { b.disabled = false; say('Olmadı: ' + err.message); }
    });
  }

  function refresh() {
    if (!document.querySelector('#dwPage')) { open = false; return; }  // the owner left this screen
    if (!open || document.hidden || typing()) { timer = setTimeout(refresh, 10000); return; }
    render().catch(() => { timer = setTimeout(refresh, 15000); });
  }

  window.openDrawings = () => { open = true; render().catch(err => { root().innerHTML = `<p class="sh-status">Açılamadı: ${e(err.message)}</p>`; }); };
})();
