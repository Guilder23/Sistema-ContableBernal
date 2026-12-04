const tipoDetailModal = document.querySelector('#tipo-detail-modal');
let activeTipoDetailTrigger = null;

function closeTipoDetailModal() {
	if (!tipoDetailModal || tipoDetailModal.hidden) return;
	tipoDetailModal.hidden = true;
	activeTipoDetailTrigger?.setAttribute('aria-expanded', 'false');
	activeTipoDetailTrigger?.focus();
	activeTipoDetailTrigger = null;
}

document.querySelectorAll('[data-open-tipo-detail]').forEach((trigger) => {
	trigger.addEventListener('click', () => {
		if (!tipoDetailModal) return;
		for (const key of ['name', 'code', 'frequency', 'rule', 'day', 'months', 'status', 'configurations', 'obligations']) {
			tipoDetailModal.querySelector(`[data-tipo-detail="${key}"]`).textContent = trigger.dataset[key] || '—';
		}
		activeTipoDetailTrigger = trigger;
		trigger.setAttribute('aria-expanded', 'true');
		tipoDetailModal.hidden = false;
		tipoDetailModal.querySelector('button[data-close-tipo-detail]')?.focus();
	});
});

tipoDetailModal?.addEventListener('click', (event) => {
	if (event.target.closest('[data-close-tipo-detail]')) closeTipoDetailModal();
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') closeTipoDetailModal();
});
