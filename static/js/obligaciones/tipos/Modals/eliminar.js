const tipoDeleteModal = document.querySelector('#tipo-delete-modal');
const tipoDeleteForm = tipoDeleteModal?.querySelector('[data-tipo-delete-form]');
let activeTipoDeleteTrigger = null;

function closeTipoDeleteModal() {
	if (!tipoDeleteModal || tipoDeleteModal.hidden) return;
	tipoDeleteModal.hidden = true;
	activeTipoDeleteTrigger?.setAttribute('aria-expanded', 'false');
	activeTipoDeleteTrigger?.focus();
	activeTipoDeleteTrigger = null;
}

document.querySelectorAll('[data-open-tipo-delete]:not(:disabled)').forEach((trigger) => {
	trigger.addEventListener('click', () => {
		if (!tipoDeleteModal || !tipoDeleteForm) return;
		tipoDeleteForm.action = trigger.dataset.url;
		tipoDeleteModal.querySelector('[data-tipo-delete-name]').textContent = trigger.dataset.name;
		activeTipoDeleteTrigger = trigger;
		trigger.setAttribute('aria-expanded', 'true');
		tipoDeleteModal.hidden = false;
		tipoDeleteModal.querySelector('button[data-close-tipo-delete]')?.focus();
	});
});

tipoDeleteModal?.addEventListener('click', (event) => {
	if (event.target.closest('[data-close-tipo-delete]')) closeTipoDeleteModal();
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') closeTipoDeleteModal();
});
