document.addEventListener('DOMContentLoaded', () => {
  const form = document.querySelector('[data-recurring-charge-form]');
  if (!form) return;

  const periodicity = form.querySelector('[data-periodicity]');
  const updatePeriodFields = () => {
    const selectedPeriod = periodicity.value;
    form.querySelectorAll('[data-period-fields]').forEach((group) => {
      const active = group.dataset.periodFields === selectedPeriod;
      group.hidden = !active;
      group.querySelectorAll('input, select').forEach((control) => {
        control.disabled = !active;
      });
    });
    form.querySelectorAll('[data-modality-fields]').forEach((group) => {
      const active = group.dataset.modalityFields === selectedPeriod;
      group.hidden = !active;
      group.querySelectorAll('input, select').forEach((control) => {
        control.disabled = !active;
      });
    });
  };

  periodicity.addEventListener('change', updatePeriodFields);
  updatePeriodFields();
});
