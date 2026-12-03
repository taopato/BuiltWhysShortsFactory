(() => {
  const $ = (selector) => document.querySelector(selector);
  const esc = (value) => String(value ?? '').replace(/[&<>'"]/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[char]));
  const api = async (path, options = {}) => {
    const response = await fetch(path, { ...options, headers: { 'content-type': 'application/json', ...(options.headers || {}) } });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.detail || body.error || response.statusText);
    return body;
  };
  const duration = (seconds) => {
    const hours = Math.floor((seconds || 0) / 3600);
    const minutes = Math.floor(((seconds || 0) % 3600) / 60);
    return hours ? `${hours}s ${minutes}dk` : `${minutes}dk`;
  };
  const statusName = { PRODUCT_REVIEW: 'Ürün sözleşmesi hazırlanıyor', ARCHITECTURE_REVIEW: 'Mimari sözleşme hazırlanıyor', UI_REVIEW: 'UI/UX seçimin bekleniyor', DEVELOPMENT_QUEUE: 'Otonom üretim kuyruğunda', DEVELOPMENT_RUNNING: 'Sözleşmeler ve kod üretiliyor', CONTRACT_CODE_READY: 'Sözleşme paketi hazır', DEVELOPMENT_FAILED: 'Üretim durdu · hata ayrıntısını aç', IMPLEMENTATION_PLAN_READY: 'Otonom üretim ve test sürüyor', READY_FOR_USER_REVIEW: 'Ürün test etmen için hazır' };
  const approvalName = { product: 'Ürün planını onayla', architecture: 'Mimariyi onayla', ui: 'Seçilen UI/UX’i onayla' };
  let projects = [];
  let dialogAction = null;
  const projectPrompt = `Sen deneyimli bir ürün yöneticisi, yazılım mimarı, QA lideri ve UI/UX tasarımcısısın. Mobile App Factory için yeni bir SaaS uygulamasını benimle konuşarak netleştireceksin.

ÇALIŞMA ŞEKLİ
1. Önce uygulama fikrimi dinle.
2. Belirsiz noktalar için kısa ve numaralı sorular sor. Varsayım yapma.
3. Ben "FINAL JSON ÜRET" demeden JSON üretme. Bu aşamada sadece öneri, risk, akış ve alternatifleri konuş.
4. "FINAL JSON ÜRET" dediğimde yalnızca geçerli JSON döndür. Markdown, açıklama veya kod bloğu kullanma.

KAPSAM KURALLARI
- platformlar: sadece "web", "android", "ios". Sadece web için ["web"], sadece mobil için ["android","ios"], web+mobil için ["web","android","ios"].
- slug: küçük harf, rakam ve tire; örnek "taskflow-pro".
- Her entity PascalCase; alan adları camelCase olmalı.
- ownerScoped=true olan veriler başka kullanıcı tarafından okunamaz/değiştirilemez.
- authentication, email, socialLogin, payments, fileUpload, notifications gibi özellikleri yalnızca gerçekten gerekiyorsa true yap.
- UI, önceki Roomora/Fuelora tasarımlarını kopyalamamalı; ürünün konusuna özgü en az 3 farklı tasarım kararı içermeli.
- UI openQuestions dizisi finalde boş olmalı. Açık soru varsa önce bana sor.
- Kabul kriterleri Given/When/Then biçiminde, test edilebilir olmalı.
- acceptance.journeys içinde her kritik kullanıcı yolunu; adımları, kalıcılık kontrolünü ve sahiplik yalıtımını açıkça yaz.
- UI için mümkünse önce Google Stitch/Figma/harici tasarım aracında görsel prototip üret; seçilen kaynağı designSource ve designArtifacts alanlarında belirt.
- production hedefi seçilse bile approvalRequired=true kalmalı.

FINAL JSON ŞEKLİ
{
  "product": {
    "schemaVersion": "1.0",
    "product": { "slug": "ornek-saas", "name": "Örnek SaaS", "category": "Kategori", "primaryGoal": "En az on karakterlik ana hedef açıklaması", "targetUsers": ["hedef kullanıcı"], "locale": "tr-TR" },
    "platforms": ["web"],
    "features": { "authentication": true, "email": false, "socialLogin": false, "notifications": false, "offline": false, "fileUpload": false, "destructiveActions": false, "payments": false, "persistentPreferences": false, "personalData": false },
    "modules": ["Example"],
    "referenceBoundaries": { "mayReuse": [], "mustDiffer": ["Ürüne özgü UI ve UX"] }
  },
  "domain": {
    "schemaVersion": "1.0", "productSlug": "ornek-saas",
    "entities": [{ "name": "Example", "ownerScoped": true, "softDelete": true, "fields": [{ "name": "title", "type": "string", "required": true, "maxLength": 120 }] }],
    "businessRules": [{ "id": "EX-001", "module": "Example", "rule": "En az on karakterlik, test edilebilir iş kuralı yaz.", "requiresHumanApproval": false }]
  },
  "ui": {
    "schemaVersion": "1.0", "productSlug": "ornek-saas", "candidateName": "Ürüne özgü tasarım adı", "designThesis": "En az otuz karakterlik ürüne özgü tasarım yaklaşımı.", "designSource": "stitch", "designArtifacts": ["DESIGN.md", "prototype-url"],
    "distinctiveDecisions": ["En az on karakterlik birinci özgün karar", "En az on karakterlik ikinci özgün karar", "En az on karakterlik üçüncü özgün karar"],
    "tokens": { "colors": { "background": "#FFFFFF", "surface": "#F5F5F5", "text": "#111111", "primary": "#2255AA" }, "typography": { "body": { "family": "system", "weight": 400 }, "display": { "family": "system", "weight": 650 } }, "spacing": [0,4,8,16], "radius": [0,8,16], "motion": { "normalMs": 200 } },
    "navigation": { "type": "sidebar", "topLevelDestinations": ["Dashboard"], "deepLinks": [] },
    "screens": [{ "id": "Dashboard", "type": "dashboard", "purpose": "En az on karakterlik ekran amacı.", "states": ["loading","empty","success","server_error"], "primaryAction": "Yeni kayıt", "components": ["Özgün bileşen"], "interactions": ["Kullanıcı eylemi"] }],
    "assumptions": [], "openQuestions": [], "conflicts": []
  },
  "acceptance": { "schemaVersion": "1.0", "productSlug": "ornek-saas", "criteria": [{ "id": "EX-001", "module": "Example", "priority": "high", "given": "Geçerli kullanıcı oturumu varken", "when": "geçerli kayıt oluşturduğunda", "then": "yalnızca kendi kaydını görür", "automation": "api" }], "journeys": [{ "id": "JOURNEY-001", "name": "Ana kayıt yolculuğu", "priority": "critical", "steps": ["Demo kullanıcıyla giriş yap", "Geçerli kayıt oluştur", "Sayfayı yenile", "Kaydın hâlâ göründüğünü doğrula"], "assertions": ["Kayıt veritabanında kalıcıdır", "Başka kullanıcı kaydı göremez"], "persistence": true, "ownerIsolation": true }] },
  "deployment": { "schemaVersion": "1.0", "productSlug": "ornek-saas", "containerized": true, "targets": ["local-preview","web-staging"], "approvalRequired": true, "externalSetup": [] }
}

Şimdi benim uygulama fikrimi dinle ve önce gerekli soruları sor.`;

  const showDialog = ({ title, hint, value = '', action, choices = [], submitLabel = 'Doğrula ve kaydet', showSubmit = true, afterOpen = null }) => {
    dialogAction = action;
    $('#factoryDialogTitle').textContent = title;
    $('#factoryDialogHint').textContent = hint;
    $('#factoryDialogJson').value = value;
    $('#factoryDialogJson').style.display = choices.length ? 'none' : 'block';
    $('#factoryDialogChoices').innerHTML = choices.map((choice) => `<button class="ghost factory-choice" data-id="${esc(choice.id)}"><strong>${esc(choice.candidateName)}</strong><small>${esc(choice.designThesis)}</small><span>${choice.screenCount} ekran · ${choice.selectable ? 'seçilebilir' : 'açık soru var'}</span></button>`).join('');
    $('#factoryDialogSubmit').textContent = submitLabel;
    $('#factoryDialogSubmit').style.display = showSubmit && !choices.length ? 'inline-flex' : 'none';
    $('.factory-dialog-choices').querySelectorAll('.factory-choice').forEach((button) => button.onclick = () => action(button.dataset.id));
    $('#factoryDialog').showModal();
    afterOpen?.();
  };

  const render = () => {
    const target = $('#factoryProjects');
    target.innerHTML = projects.map((project) => {
      const approvals = Object.entries(project.approvals).map(([key, value]) => `<span class="chip ${value ? 'approved' : 'pending_review'}">${key}: ${value ? 'onaylı' : 'bekliyor'}</span>`).join('');
      const run = project.latestRun;
      const actions = [
        ...(!project.selectedUiCandidateId ? [`<button class="primary small" data-ui-prompt="${esc(project.slug)}">UI tasarım istemini aç</button>`, `<button class="ghost small" data-ui="${esc(project.slug)}">UI adayı ekle / seç</button>`] : []),
        ...(project.status === 'READY_FOR_USER_REVIEW' ? [`<button class="primary small" data-test="${esc(project.slug)}">Nasıl test edeceğim?</button>`] : [])
      ].join('');
      const automation = project.automation;
      const runDetail = automation ? `<small>${esc(automation.status)} · ${automation.completedTasks}/${automation.totalTasks} otomatik görev</small><small>${esc(automation.currentTask || 'Kuyruk tamamlandı')}</small>` : run ? `<small>${esc(run.status)} · ${run.completedTasks}/${run.totalTasks} iş</small>` : `<small>${project.selectedUiCandidateId ? 'UI adayı seçildi' : 'UI adayı bekliyor'}</small>`;
      return `<article class="factory-project"><div><h3>${esc(project.name)}</h3><p>${esc(statusName[project.status] || project.status)} · ${esc((project.platforms || []).join(' + '))}</p><div class="chips">${approvals}</div></div><div class="factory-project-meta"><strong>${duration(project.elapsedSeconds)}</strong><small>başlangıçtan beri</small>${runDetail}</div><div class="factory-project-actions">${actions}</div></article>`;
    }).join('') || '<p>Henüz SaaS projesi yok. Üstteki “Proje JSON’u ekle” düğmesiyle başlayın.</p>';
    target.querySelectorAll('.factory-project').forEach((article, index) => {
      const pipeline = projects[index]?.pipeline || { percent: 0, currentStage: 'Bekliyor', message: 'Henüz üretim başlamadı.' };
      const automation = projects[index]?.automation;
      const taskRows = [...(automation?.tasks || []), ...(pipeline.tasks || [])].filter((task, index, all) => all.findIndex((row) => row.id === task.id) === index);
      const tasks = taskRows.map((task) => `<li class="${String(task.status).toLowerCase()}"><i></i><span><strong>${esc(task.label)}</strong><small>${esc(task.status)}${task.attempts ? ` · ${task.attempts}. deneme` : ''}${task.detail ? ` · ${esc(task.detail)}` : ''}</small></span></li>`).join('');
      const remaining = pipeline.remainingBeforeFinal?.length ? `<details class="factory-remaining"><summary>Final öncesi kalan ${pipeline.remainingBeforeFinal.length} madde</summary><ul>${pipeline.remainingBeforeFinal.map((item) => `<li>${esc(item)}</li>`).join('')}</ul></details>` : '';
      article.firstElementChild?.insertAdjacentHTML('beforeend', `<div class="factory-pipeline"><div><strong>${esc(pipeline.currentStage)}</strong><span>%${Number(pipeline.percent || 0)}</span></div><div class="factory-pipeline-bar"><i style="width:${Number(pipeline.percent || 0)}%"></i></div><small>${esc(pipeline.message)}</small>${tasks ? `<ol class="factory-task-list">${tasks}</ol>` : ''}${remaining}</div>`);
    });
    target.querySelectorAll('[data-implementation-plan]').forEach((button) => button.onclick = async () => {
      if (!confirm('Gerçek uygulama üretimi için backend, web/mobil, test ve dağıtım planı hazırlansın mı?')) return;
      try { await api(`/api/software-factory/projects/${button.dataset.implementationPlan}/implementation-plan`, { method: 'POST' }); await load(); } catch (error) { alert(error.message); }
    });
    target.querySelectorAll('[data-ui]').forEach((button) => button.onclick = () => openUi(button.dataset.ui));
    target.querySelectorAll('[data-ui-prompt]').forEach((button) => button.onclick = () => openUiPrompt(button.dataset.uiPrompt));
    target.querySelectorAll('[data-run]').forEach((button) => button.onclick = async () => {
      if (!confirm('Onaylı sözleşme kod paketi üretimi başlatılsın mı?')) return;
      try { await api(`/api/software-factory/projects/${button.dataset.run}/development-runs`, { method: 'POST' }); await load(); } catch (error) { alert(error.message); }
    });
    target.querySelectorAll('[data-test]').forEach((button) => button.onclick = () => {
      const project = projects.find((item) => item.slug === button.dataset.test);
      const hasWeb = project?.platforms?.includes('web');
      const hasMobile = project?.platforms?.some((item) => item === 'android' || item === 'ios');
      const localRoot = `D:\\MobileAppFactory\\generated\\${project?.slug || button.dataset.test}`;
      const value = [`Proje: ${project?.name || button.dataset.test}`, '', 'Demo kullanıcı: deneme@gmail.com', 'Demo şifre: Trk19077.', '', 'Windows hızlı önizleme (script varsa):', `cd ${localRoot}`, '.\\scripts\\start-preview.ps1', '', 'Genel API + PostgreSQL:', 'docker compose up -d --build', 'Sağlık: http://localhost:8080/health', hasWeb ? '\nWeb:\ncd web\nnpm ci\nnpm run dev -- --host 0.0.0.0' : '', hasMobile ? '\nMobil / Expo QR:\ncd mobile\nnpm ci\nnpx expo start --tunnel' : ''].filter(Boolean).join('\n');
      showDialog({ title: `${project?.name || ''} test talimatları`, hint: 'Bu komutlar teslim klasöründe DELIVERY.md olarak da bulunur.', value, action: null, showSubmit: false });
    });
  };

  const load = async () => {
    try { projects = (await api('/api/software-factory/projects')).projects || []; render(); } catch (error) { $('#factoryProjects').innerHTML = `<p>Proje durumu alınamadı: ${esc(error.message)}</p>`; }
  };

  const copyText = async (value) => {
    try { await navigator.clipboard.writeText(value); }
    catch { const area = document.createElement('textarea'); area.value = value; document.body.append(area); area.select(); document.execCommand('copy'); area.remove(); }
  };

  const openUiPrompt = async (slug) => {
    try {
      const result = await api(`/api/software-factory/projects/${slug}/ui-prompt`, { method: 'POST' });
      showDialog({ title: 'Bu proje için UI tasarım istemi', hint: 'İstem proje verilerinden otomatik hazırlandı. Kopyalayıp istediğin modele ver; modelle kararlarını konuş. Hazır olduğunda yalnızca FINAL UI JSON üretmesini iste. Dönen JSON’u ardından “UI JSON’u yapıştır” ile ekle.', value: result.prompt, action: null, showSubmit: false, afterOpen: () => {
        $('#factoryDialogChoices').innerHTML = '<button class="primary factory-choice" id="factoryCopyUiPrompt">İstemi kopyala</button><button class="ghost factory-choice" id="factoryPasteUiJson">UI JSON’u yapıştır</button>';
        $('#factoryCopyUiPrompt').onclick = async () => { await copyText(result.prompt); alert('UI tasarım istemi panoya kopyalandı.'); };
        $('#factoryPasteUiJson').onclick = () => { $('#factoryDialog').close(); openUiImport(slug); };
      } });
    } catch (error) { alert(error.message); }
  };

  const openProjectImportWithUiPrompt = () => showDialog({
    title: 'SaaS proje JSON’u ekle',
    hint: 'Product, Domain, UI, Acceptance ve Deployment bölümlerini içeren onaylı proje JSON’unu yapıştırın. Kaydedildikten sonra bu projeye özel UI istemi otomatik açılır.',
    action: async (raw) => {
      const specs = JSON.parse(raw);
      await api('/api/software-factory/projects/import', { method: 'POST', body: JSON.stringify(specs) });
      $('#factoryDialog').close();
      await load();
      await openUiPrompt(specs.product.product.slug);
    }
  });

  const openUi = async (slug) => {
    try {
      const candidates = (await api(`/api/software-factory/projects/${slug}/ui-candidates`)).candidates || [];
      showDialog({ title: 'UI/UX adayı', hint: 'Seçtiğin anda son insan onayı verilmiş olur; bundan sonrası otomatik ilerler.', action: async (candidateId) => { await api(`/api/software-factory/projects/${slug}/ui-candidates/${candidateId}/select`, { method: 'POST' }); $('#factoryDialog').close(); await load(); alert('UI onaylandı. Kaynak üretimi, testler, Docker önizleme ve teslim artık sunucuda otomatik ilerleyecek.'); }, choices: candidates });
      if (!candidates.length) { $('#factoryDialog').close(); openUiImport(slug); }
      else { $('#factoryDialogChoices').insertAdjacentHTML('afterbegin', `<button class="primary factory-choice" id="factoryAddUi">Yeni UI JSON'u ekle</button>`); $('#factoryAddUi').onclick = () => { $('#factoryDialog').close(); openUiImport(slug); }; }
    } catch (error) { alert(error.message); }
  };

  const openUiImport = (slug) => showDialog({ title: 'UI/UX JSON adayı ekle', hint: 'Harici modelden aldığınız UI aday JSON’unu yapıştırın. Açık soru varsa seçilemez.', action: async (raw) => { const candidate = JSON.parse(raw); await api(`/api/software-factory/projects/${slug}/ui-candidates`, { method: 'POST', body: JSON.stringify(candidate) }); $('#factoryDialog').close(); await openUi(slug); } });
  const openProjectImport = () => showDialog({ title: 'SaaS proje JSON’u ekle', hint: 'Product, Domain, UI, Acceptance ve Deployment bölümlerini içeren tam onaylı JSON’u yapıştırın.', action: async (raw) => { const specs = JSON.parse(raw); await api('/api/software-factory/projects/import', { method: 'POST', body: JSON.stringify(specs) }); $('#factoryDialog').close(); await load(); } });

  document.addEventListener('DOMContentLoaded', () => {
    $('#factoryCopyPrompt').onclick = async () => {
      try { await navigator.clipboard.writeText(projectPrompt); alert('Prompt panoya kopyalandı. ChatGPT, Claude veya Gemini’ye yapıştırıp önce fikrini anlat.'); }
      catch { const area = document.createElement('textarea'); area.value = projectPrompt; document.body.append(area); area.select(); document.execCommand('copy'); area.remove(); alert('Prompt panoya kopyalandı.'); }
    };
    $('#factoryImportProject').onclick = openProjectImportWithUiPrompt;
    $('#factoryDialog .dialog-close').onclick = () => $('#factoryDialog').close();
    $('#factoryDialogSubmit').onclick = async () => { try { await dialogAction($('#factoryDialogJson').value); } catch (error) { alert(error.message); } };
    const nav = document.querySelector('.nav[data-view="softwareFactory"]');
    nav?.addEventListener('click', () => setTimeout(load, 0));
    setInterval(() => { if ($('#softwareFactory').classList.contains('active')) load(); }, 15000);
  });
})();
