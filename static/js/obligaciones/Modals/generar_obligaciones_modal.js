const generationModal = document.querySelector('#modal-obligation-generation');
const generationTrigger = document.querySelector('[data-open-generation]');

function closeGenerationModal() {
	if (!generationModal || generationModal.hidden) return;
	generationModal.hidden = true;
	generationTrigger?.focus();
}

generationTrigger?.addEventListener('click', () => {
	if (!generationModal) return;
	generationModal.hidden = false;
	generationModal.querySelector('[name="periodicidad"]')?.focus();
});

generationModal?.addEventListener('click', (event) => {
	if (event.target.closest('[data-close-generation]')) closeGenerationModal();
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') closeGenerationModal();
});
