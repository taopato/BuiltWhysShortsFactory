(() => {
  const showHub = () => {
    document.querySelectorAll('.view,.nav').forEach((element) => element.classList.remove('active'));
    document.querySelector('#factoryHub').classList.add('active');
    document.querySelector('.nav[data-view="factoryHub"]').classList.add('active');
    document.querySelector('#pageTitle').textContent = 'Fabrikalar';
  };
  document.addEventListener('DOMContentLoaded', () => {
    const nav = document.createElement('button');
    nav.className = 'nav'; nav.dataset.view = 'factoryHub'; nav.textContent = 'Fabrikalar';
    document.querySelector('.sidebar nav').prepend(nav);
    const hub = document.createElement('section');
    hub.id = 'factoryHub'; hub.className = 'view';
    hub.innerHTML = `<div class="factory-hub"><article class="factory-hub-card youtube"><div><span>İÇERİK OTOMASYONU</span><h2>YouTube Shorts Fabrikası</h2><p>Video havuzu, takvim, yayın durumu ve kanal analitiğini yönetin.</p></div><button class="primary" id="openYoutubeFactory">YouTube’u aç</button></article><article class="factory-hub-card saas"><div><span>YAZILIM OTOMASYONU</span><h2>SaaS Fabrikası</h2><p>Proje JSON’u, UI/UX adayları, insan onayları, süre ve n8n orkestrasyonu.</p></div><button class="primary" id="openSaasFactory">SaaS otomasyonunu aç</button></article></div>`;
    document.querySelector('#overview').before(hub);
    nav.onclick = showHub;
    document.querySelector('#openYoutubeFactory').onclick = () => document.querySelector('.nav[data-view="overview"]').click();
    document.querySelector('#openSaasFactory').onclick = () => document.querySelector('.nav[data-view="softwareFactory"]').click();
    showHub();
  });
})();
