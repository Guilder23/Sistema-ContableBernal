const moduleRoot = document.querySelector('.workspace--ingresos');
if (moduleRoot) moduleRoot.dataset.module = 'ingresos';

const paymentHistoryModal = document.getElementById('modal-historial-amortizaciones');
let activePaymentHistoryTrigger = null;

const closeIncomeModal = (modal) => {
	if (!modal) return;
	modal.hidden = true;
	if (modal === paymentHistoryModal) {
		activePaymentHistoryTrigger?.focus();
		activePaymentHistoryTrigger = null;
	}
};

document.addEventListener('click', (event) => {
	const closeButton = event.target.closest('[data-close-income-modal]');
	if (closeButton) {
		closeIncomeModal(closeButton.closest('[role="dialog"]'));
		return;
	}
	const historyTrigger = event.target.closest('[data-open-payment-history]');
	if (historyTrigger && paymentHistoryModal) {
		const template = document.getElementById(`payment-history-${historyTrigger.dataset.paymentHistoryId}`);
		const content = paymentHistoryModal.querySelector('[data-payment-history-content]');
		const title = paymentHistoryModal.querySelector('[data-payment-history-title]');
		if (!template || !content || !title) return;
		content.replaceChildren(template.content.cloneNode(true));
		title.textContent = historyTrigger.dataset.paymentHistoryTitle || '';
		activePaymentHistoryTrigger = historyTrigger;
		paymentHistoryModal.hidden = false;
		paymentHistoryModal.querySelector('[data-close-income-modal]')?.focus();
		return;
	}
	const trigger = event.target.closest('[data-open-modal]');
	if (!trigger) return;
	const modal = document.getElementById(trigger.dataset.openModal);
	if (modal) modal.hidden = false;
});

document.addEventListener('keydown', (event) => {
	if (event.key === 'Escape') {
		document.querySelectorAll('.income-modal:not([hidden])').forEach(closeIncomeModal);
	}
});
