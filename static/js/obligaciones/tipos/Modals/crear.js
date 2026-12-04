const tipoCreateModal = document.querySelector('#tipo-create-modal');
const tipoCreateTrigger = document.querySelector('[data-open-tipo-create]');

function closeTipoCreateModal() {
	if (!tipoCreateModal || tipoCreateModal.hidden) return;
	tipoCreateModal.hidden = true;
	tipoCreateTrigger?.setAttribute('aria-expanded', 'false');
	tipoCreateTrigger?.focus();
}

tipoCreateTrigger?.addEventListener('click', () => {
	if (!tipoCreateModal) return;
	tipoCreateModal.hidden = false;
	tipoCreateTrigger.setAttribute('aria-expanded', 'true');
	tipoCreateModal.querySelector('[name="nombre"]')?.focus();
});

tipoCreateModal?.addEventListener('click', (event) => {
	if (event.target.closest('[data-close-tipo-create]')) closeTipoCreateModal();
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') closeTipoCreateModal();
});
