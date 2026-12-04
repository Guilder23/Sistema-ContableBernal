const tipoEditModal = document.querySelector('#tipo-edit-modal');
const tipoEditForm = tipoEditModal?.querySelector('[data-tipo-edit-form]');
let activeTipoEditTrigger = null;

function closeTipoEditModal() {
	if (!tipoEditModal || tipoEditModal.hidden) return;
	tipoEditModal.hidden = true;
	activeTipoEditTrigger?.setAttribute('aria-expanded', 'false');
	activeTipoEditTrigger?.focus();
	activeTipoEditTrigger = null;
}

document.querySelectorAll('[data-open-tipo-edit]').forEach((trigger) => {
	trigger.addEventListener('click', () => {
		if (!tipoEditModal || !tipoEditForm) return;
		tipoEditForm.action = trigger.dataset.url;
		tipoEditForm.elements.namedItem('codigo').value = trigger.dataset.code;
		tipoEditForm.elements.namedItem('nombre').value = trigger.dataset.name;
		tipoEditForm.elements.namedItem('periodicidad').value = trigger.dataset.frequency;
		tipoEditForm.elements.namedItem('regla_vencimiento').value = trigger.dataset.rule;
		tipoEditForm.elements.namedItem('dia_vencimiento').value = trigger.dataset.day;
		tipoEditForm.elements.namedItem('meses_despues_periodo').value = trigger.dataset.months;
		tipoEditForm.elements.namedItem('activa').checked = trigger.dataset.active === 'true';
		tipoEditModal.querySelector('[data-tipo-edit="configurations"]').textContent = trigger.dataset.configurations || '0';
		tipoEditModal.querySelector('[data-tipo-edit="obligations"]').textContent = trigger.dataset.obligations || '0';
		activeTipoEditTrigger = trigger;
		trigger.setAttribute('aria-expanded', 'true');
		tipoEditModal.hidden = false;
		tipoEditForm.elements.namedItem('nombre').focus();
	});
});

tipoEditModal?.addEventListener('click', (event) => {
	if (event.target.closest('[data-close-tipo-edit]')) closeTipoEditModal();
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') closeTipoEditModal();
});
