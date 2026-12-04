const feriadoDetailModal = document.querySelector('#feriado-detail-modal');
let activeFeriadoDetailTrigger = null;

function closeFeriadoDetailModal() {
	if (!feriadoDetailModal || feriadoDetailModal.hidden) return;
	feriadoDetailModal.hidden = true;
	activeFeriadoDetailTrigger?.setAttribute('aria-expanded', 'false');
	activeFeriadoDetailTrigger?.focus();
	activeFeriadoDetailTrigger = null;
}

document.querySelectorAll('[data-open-feriado-detail]').forEach((trigger) => {
	trigger.addEventListener('click', () => {
		if (!feriadoDetailModal) return;
		feriadoDetailModal.querySelector('[data-feriado-detail="date"]').textContent = trigger.dataset.date;
		feriadoDetailModal.querySelector('[data-feriado-detail="description"]').textContent = trigger.dataset.description;
		activeFeriadoDetailTrigger = trigger;
		trigger.setAttribute('aria-expanded', 'true');
		feriadoDetailModal.hidden = false;
		feriadoDetailModal.querySelector('button[data-close-feriado-detail]')?.focus();
	});
});

feriadoDetailModal?.addEventListener('click', (event) => {
	if (event.target.closest('[data-close-feriado-detail]')) closeFeriadoDetailModal();
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') closeFeriadoDetailModal();
});
