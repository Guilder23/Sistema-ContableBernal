const feriadoCreateModal = document.querySelector('#feriado-create-modal');
const feriadoCreateTrigger = document.querySelector('[data-open-feriado-create]');

function closeFeriadoCreateModal() {
	if (!feriadoCreateModal || feriadoCreateModal.hidden) return;
	feriadoCreateModal.hidden = true;
	feriadoCreateTrigger?.setAttribute('aria-expanded', 'false');
	feriadoCreateTrigger?.focus();
}

feriadoCreateTrigger?.addEventListener('click', () => {
	if (!feriadoCreateModal) return;
	feriadoCreateModal.hidden = false;
	feriadoCreateTrigger.setAttribute('aria-expanded', 'true');
	feriadoCreateModal.querySelector('[name="fecha"]')?.focus();
});

feriadoCreateModal?.addEventListener('click', (event) => {
	if (event.target.closest('[data-close-feriado-create]')) closeFeriadoCreateModal();
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') closeFeriadoCreateModal();
});
