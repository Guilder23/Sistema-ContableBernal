const feriadoEditModal = document.querySelector('#feriado-edit-modal');
const feriadoEditForm = feriadoEditModal?.querySelector('[data-feriado-edit-form]');
let activeFeriadoEditTrigger = null;

function closeFeriadoEditModal() {
	if (!feriadoEditModal || feriadoEditModal.hidden) return;
	feriadoEditModal.hidden = true;
	activeFeriadoEditTrigger?.setAttribute('aria-expanded', 'false');
	activeFeriadoEditTrigger?.focus();
	activeFeriadoEditTrigger = null;
}

document.querySelectorAll('[data-open-feriado-edit]').forEach((trigger) => {
	trigger.addEventListener('click', () => {
		if (!feriadoEditModal || !feriadoEditForm) return;
		feriadoEditForm.action = trigger.dataset.url;
		feriadoEditForm.elements.namedItem('fecha').value = trigger.dataset.date;
		feriadoEditForm.elements.namedItem('descripcion').value = trigger.dataset.description;
		activeFeriadoEditTrigger = trigger;
		trigger.setAttribute('aria-expanded', 'true');
		feriadoEditModal.hidden = false;
		feriadoEditForm.elements.namedItem('fecha').focus();
	});
});

feriadoEditModal?.addEventListener('click', (event) => {
	if (event.target.closest('[data-close-feriado-edit]')) closeFeriadoEditModal();
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') closeFeriadoEditModal();
});
