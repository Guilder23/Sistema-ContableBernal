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
const obligationDeleteMode = obligationDeleteForm?.querySelector('[data-delete-mode-field]');
const obligationDeleteTitle = obligationDeleteModal?.querySelector('[data-delete-obligation-title]');
const obligationDeleteLabel = obligationDeleteModal?.querySelector('[data-delete-obligation-label]');
const obligationDeleteSingleQuestion = obligationDeleteModal?.querySelector('[data-delete-obligation-single-question]');
const obligationDeleteBulkQuestion = obligationDeleteModal?.querySelector('[data-delete-obligation-bulk-question]');
const obligationDeleteConfirm = obligationDeleteForm?.querySelector('[data-delete-obligation-confirm]');
let activeObligationDeleteTrigger = null;

function closeObligationDeleteModal() {
	if (!obligationDeleteModal || obligationDeleteModal.hidden) return;
	obligationDeleteModal.hidden = true;
	activeObligationDeleteTrigger?.setAttribute('aria-expanded', 'false');
	activeObligationDeleteTrigger?.focus();
	activeObligationDeleteTrigger = null;
}

function showObligationDeleteModal(trigger, mode, label, count, totalCount = count, protectedCount = 0) {
	if (!obligationDeleteModal || !obligationDeleteForm) return;
	obligationDeleteForm.action = trigger.dataset.deleteUrl;
	obligationDeleteMode.value = mode;
	activeObligationDeleteTrigger = trigger;
	trigger.setAttribute('aria-expanded', 'true');

	if (mode === 'individual') {
		obligationDeleteTitle.textContent = 'Eliminar obligación';
		obligationDeleteLabel.textContent = label;
		obligationDeleteSingleQuestion.hidden = false;
		obligationDeleteBulkQuestion.hidden = true;
		obligationDeleteConfirm.textContent = 'Eliminar';
	} else {
		const target = mode === 'filtradas'
			? `Se eliminarán ${count} de ${totalCount} obligaciones que cumplen los filtros. ${protectedCount} quedarán protegidas por tener cobros asociados o actividad en sus tareas.`
			: `Se eliminarán ${count} obligaciones seleccionadas. Las que tengan cobros asociados o actividad en sus tareas no se incluirán.`;
		obligationDeleteTitle.textContent = 'Eliminar obligaciones';
		obligationDeleteSingleQuestion.hidden = true;
		obligationDeleteBulkQuestion.textContent = `${target} Las tareas sin actividad también se eliminarán.`;
		obligationDeleteBulkQuestion.hidden = false;
		obligationDeleteConfirm.textContent = `Eliminar ${count}`;
	}

	obligationDeleteModal.hidden = false;
	obligationDeleteModal.querySelector('[data-close-obligation-delete]')?.focus();
}

document.querySelectorAll('[data-open-obligation-delete]').forEach((trigger) => {
	trigger.addEventListener('click', () => {
		showObligationDeleteModal(trigger, 'individual', trigger.dataset.deleteLabel);
	});
});

document.querySelectorAll('[data-open-obligation-bulk-delete]').forEach((trigger) => {
	trigger.addEventListener('click', () => {
		const mode = trigger.dataset.deleteMode;
		const count = mode === 'seleccionadas'
			? document.querySelectorAll('[data-obligation-select]:checked:not(:disabled)').length
			: Number(trigger.dataset.deleteEligibleCount);
		if (!count) return;
		showObligationDeleteModal(
			trigger,
			mode,
			'',
			count,
			Number(trigger.dataset.deleteCount || count),
			Number(trigger.dataset.deleteProtectedCount || 0),
		);
	});
});

obligationDeleteModal?.addEventListener('click', (event) => {
	if (event.target.closest('[data-close-obligation-delete]')) closeObligationDeleteModal();
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') closeObligationDeleteModal();
});

const obligationSelectAll = document.querySelector('[data-obligation-select-all]');
const obligationSelections = [...document.querySelectorAll('[data-obligation-select]')];
const selectableObligations = obligationSelections.filter((checkbox) => !checkbox.disabled);
const deleteSelectedButton = document.querySelector('[data-delete-mode="seleccionadas"]');
const selectionCountLabel = document.querySelector('[data-obligation-selection-count]');

function updateObligationSelection() {
	const selectedCount = selectableObligations.filter((checkbox) => checkbox.checked).length;
	if (selectionCountLabel) {
		selectionCountLabel.textContent = `${selectedCount} seleccionada${selectedCount === 1 ? '' : 's'}`;
	}
	if (deleteSelectedButton) deleteSelectedButton.disabled = selectedCount === 0;
	if (obligationSelectAll) {
		obligationSelectAll.disabled = selectableObligations.length === 0;
		obligationSelectAll.checked = selectableObligations.length > 0 && selectedCount === selectableObligations.length;
		obligationSelectAll.indeterminate = selectedCount > 0 && selectedCount < selectableObligations.length;
	}
}

obligationSelectAll?.addEventListener('change', () => {
	selectableObligations.forEach((checkbox) => {
		checkbox.checked = obligationSelectAll.checked;
	});
	updateObligationSelection();
});

obligationSelections.forEach((checkbox) => checkbox.addEventListener('change', updateObligationSelection));
updateObligationSelection();
