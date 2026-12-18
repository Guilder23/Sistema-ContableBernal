let previousConsolidatedTrigger = null;

function closeConsolidatedModal(modal) {
	if (!modal) return;
	modal.hidden = true;
	previousConsolidatedTrigger?.focus();
	previousConsolidatedTrigger = null;
}

document.addEventListener('click', (event) => {
	const trigger = event.target.closest('[data-open-consolidated-modal]');
	if (trigger) {
		const modal = document.getElementById(trigger.dataset.modalId);
		if (modal) {
			previousConsolidatedTrigger = trigger;
			modal.hidden = false;
			modal.querySelector('input:not([type="hidden"]):not(:disabled), select, button')?.focus();
		}
		return;
	}
	const closer = event.target.closest('[data-close-consolidated-modal]');
	if (closer) closeConsolidatedModal(closer.closest('.consolidated-payment-modal'));
});

document.addEventListener('keydown', (event) => {
	const modal = document.querySelector('.consolidated-payment-modal:not([hidden])');
	if (event.key === 'Escape') closeConsolidatedModal(modal);
});

document.querySelectorAll('[data-consolidated-payment-form]').forEach((form) => {
	const rows = [...form.querySelectorAll('[data-allocation-row]')];
	const totalOutput = form.querySelector('[data-allocation-total]');
	const errorMessage = form.querySelector('[data-allocation-error]');

	const updateTotal = () => {
		const total = rows.reduce((sum, row) => {
			const toggle = row.querySelector('[data-allocation-toggle]');
			const amount = row.querySelector('[data-allocation-amount]');
			const value = Number(amount.value);
			return toggle.checked && Number.isFinite(value) ? sum + value : sum;
		}, 0);
		if (totalOutput) totalOutput.textContent = total.toFixed(2);
		if (errorMessage && rows.some((row) => row.querySelector('[data-allocation-toggle]').checked)) {
			errorMessage.hidden = true;
		}
	};

	rows.forEach((row) => {
		const toggle = row.querySelector('[data-allocation-toggle]');
		const amount = row.querySelector('[data-allocation-amount]');
		toggle.addEventListener('change', () => {
			amount.disabled = !toggle.checked;
			updateTotal();
		});
		amount.addEventListener('input', updateTotal);
	});

	form.addEventListener('submit', (event) => {
		const selectedRows = rows.filter((row) => row.querySelector('[data-allocation-toggle]').checked);
		if (!selectedRows.length) {
			event.preventDefault();
			if (errorMessage) {
				errorMessage.textContent = 'Selecciona al menos una cuenta para cobrar.';
				errorMessage.hidden = false;
			}
			return;
		}
		for (const row of selectedRows) {
			if (!row.querySelector('[data-allocation-amount]').reportValidity()) {
				event.preventDefault();
				return;
			}
		}
	});

	updateTotal();
});
