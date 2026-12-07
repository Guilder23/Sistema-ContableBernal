const generationModal = document.querySelector('#modal-obligation-generation');
const generationTrigger = document.querySelector('[data-open-generation]');
const generationScope = generationModal?.querySelector('[data-generation-scope]');
const generationClient = generationModal?.querySelector('[data-generation-client]');
const generationClientSelect = generationClient?.querySelector('select');

function updateGenerationScope() {
	const selectedClient = generationScope?.value === 'cliente';
	if (generationClient) generationClient.hidden = !selectedClient;
	if (generationClientSelect) {
		generationClientSelect.disabled = !selectedClient;
		generationClientSelect.required = selectedClient;
		if (!selectedClient) generationClientSelect.value = '';
	}
}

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

generationScope?.addEventListener('change', updateGenerationScope);
updateGenerationScope();

generationModal?.addEventListener('click', (event) => {
	if (event.target.closest('[data-close-generation]')) closeGenerationModal();
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') closeGenerationModal();
});

const obligationDeleteModal = document.querySelector('#obligation-delete-modal');
const obligationDeleteForm = obligationDeleteModal?.querySelector('[data-delete-obligation-form]');
let activeObligationDeleteTrigger = null;

function closeObligationDeleteModal() {
	if (!obligationDeleteModal || obligationDeleteModal.hidden) return;
	obligationDeleteModal.hidden = true;
	activeObligationDeleteTrigger?.setAttribute('aria-expanded', 'false');
	activeObligationDeleteTrigger?.focus();
	activeObligationDeleteTrigger = null;
}

document.querySelectorAll('[data-open-obligation-delete]').forEach((trigger) => {
	trigger.addEventListener('click', () => {
		if (!obligationDeleteModal || !obligationDeleteForm) return;
		obligationDeleteForm.action = trigger.dataset.deleteUrl;
		obligationDeleteModal.querySelector('[data-delete-obligation-label]').textContent = trigger.dataset.deleteLabel;
		activeObligationDeleteTrigger = trigger;
		trigger.setAttribute('aria-expanded', 'true');
		obligationDeleteModal.hidden = false;
		obligationDeleteModal.querySelector('[data-close-obligation-delete]')?.focus();
	});
});

obligationDeleteModal?.addEventListener('click', (event) => {
	if (event.target.closest('[data-close-obligation-delete]')) closeObligationDeleteModal();
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') closeObligationDeleteModal();
});
