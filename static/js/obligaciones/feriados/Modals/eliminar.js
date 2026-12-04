const feriadoDeleteModal = document.querySelector('#feriado-delete-modal');
const feriadoDeleteForm = feriadoDeleteModal?.querySelector('[data-feriado-delete-form]');
let activeFeriadoDeleteTrigger = null;

function closeFeriadoDeleteModal() {
	if (!feriadoDeleteModal || feriadoDeleteModal.hidden) return;
	feriadoDeleteModal.hidden = true;
	activeFeriadoDeleteTrigger?.setAttribute('aria-expanded', 'false');
	activeFeriadoDeleteTrigger?.focus();
	activeFeriadoDeleteTrigger = null;
}

document.querySelectorAll('[data-open-feriado-delete]').forEach((trigger) => {
	trigger.addEventListener('click', () => {
		if (!feriadoDeleteModal || !feriadoDeleteForm) return;
		feriadoDeleteForm.action = trigger.dataset.url;
		feriadoDeleteModal.querySelector('[data-feriado-delete-date]').textContent = trigger.dataset.date;
		feriadoDeleteModal.querySelector('[data-feriado-delete-description]').textContent = trigger.dataset.description;
		activeFeriadoDeleteTrigger = trigger;
		trigger.setAttribute('aria-expanded', 'true');
		feriadoDeleteModal.hidden = false;
		feriadoDeleteModal.querySelector('button[data-close-feriado-delete]')?.focus();
	});
});

feriadoDeleteModal?.addEventListener('click', (event) => {
	if (event.target.closest('[data-close-feriado-delete]')) closeFeriadoDeleteModal();
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') closeFeriadoDeleteModal();
});
