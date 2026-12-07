const moduleRoot = document.querySelector('.workspace--tareas');
const evidenceForms = moduleRoot?.querySelectorAll('.task-evidence-form');
const filterFrequency = moduleRoot?.querySelector('[data-task-filter-frequency]');
const filterPeriod = moduleRoot?.querySelector('[data-task-filter-period]');

const monthOptions = [
	['1', 'Enero'], ['2', 'Febrero'], ['3', 'Marzo'], ['4', 'Abril'],
	['5', 'Mayo'], ['6', 'Junio'], ['7', 'Julio'], ['8', 'Agosto'],
	['9', 'Septiembre'], ['10', 'Octubre'], ['11', 'Noviembre'], ['12', 'Diciembre'],
];
const periodOptions = {
	bimensual: [
		['1', 'Enero-Febrero'], ['2', 'Marzo-Abril'], ['3', 'Mayo-Junio'],
		['4', 'Julio-Agosto'], ['5', 'Septiembre-Octubre'], ['6', 'Noviembre-Diciembre'],
	],
	trimestral: [
		['1', 'Primer trimestre'], ['2', 'Segundo trimestre'],
		['3', 'Tercer trimestre'], ['4', 'Cuarto trimestre'],
	],
	semestral: [['1', 'Primer semestre'], ['2', 'Segundo semestre']],
	anual: [['0', 'Ejercicio fiscal']],
};

function updateFilterPeriods() {
	if (!filterPeriod) return;
	const selectedPeriod = filterPeriod.value;
	const frequencyPeriods = filterFrequency?.value === 'mensual'
		? monthOptions
		: periodOptions[filterFrequency?.value] || [];
	const options = [['', 'Todos'], ...frequencyPeriods];
	filterPeriod.replaceChildren(...options.map(([value, label]) => {
		const option = document.createElement('option');
		option.value = value;
		option.textContent = label;
		option.selected = value === selectedPeriod;
		return option;
	}));
}

filterFrequency?.addEventListener('change', updateFilterPeriods);

evidenceForms?.forEach((form) => {
	const input = form.querySelector('input[type="file"]');
	const label = form.querySelector('label span');
	const originalLabel = label?.textContent;

	input?.addEventListener('change', () => {
		if (label) label.textContent = input.files?.[0]?.name || originalLabel;
	});
});

moduleRoot?.querySelectorAll('form[action*="evidencia/eliminar/"]').forEach((form) => {
	form.addEventListener('submit', (event) => {
		if (!window.confirm('¿Quitar la evidencia de esta tarea?')) event.preventDefault();
	});
});
