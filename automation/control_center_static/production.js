(() => {
  const baseRenderDashboard = window.renderDashboard;

  window.renderDashboard = function renderDashboardWithProduction() {
    baseRenderDashboard();

    const dashboard = state.dashboard || {};
    const producer = (dashboard.services || []).find(
      service => service.service === 'producer-worker'
    );
    const detail = producer?.detail || '';
    const parts = detail.split(' · ');
    const stage = parts[0] || 'Kuyruk bekleniyor';
    const topic = parts[1] || 'Henüz aktif video yok';
    const jobId = parts[2] || '';
    const updatedAt = producer?.updated_at
      ? new Date(producer.updated_at).getTime()
      : 0;
    const fresh = Boolean(
      producer
      && detail
      && Date.now() - updatedAt < heartbeatWindow('producer-worker')
    );
    const live = document.querySelector('#productionLive');
    const current = document.querySelector('#currentProduction');
    const queueStat = [...document.querySelectorAll('#summaryCards .stat')]
      .find(card => card.textContent.includes('Üretimde'));

    if (queueStat) {
      const label = queueStat.querySelector('span, small, p');
      if (label) label.textContent = 'Üretim kuyruğu';
    }

    live.textContent = fresh ? 'CANLI' : 'BEKLİYOR';
    live.className = `chip ${fresh ? 'approved' : 'pending_review'}`;
    current.innerHTML = fresh
      ? `<div class="production-current"><span class="pulse"></span><div><strong>${esc(topic)}</strong><small>${esc(stage)}${jobId ? ` · İş ${esc(jobId)}` : ''}</small></div><span class="production-queue">${dashboard.pending_pipeline || 0} iş kuyrukta</span></div>`
      : `<p>Üretici şu anda yeni işi bekliyor. Kuyrukta ${dashboard.pending_pipeline || 0} iş var.</p>`;
  };
})();
