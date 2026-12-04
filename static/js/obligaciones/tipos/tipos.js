const tipoFilters = document.querySelector('[data-live-filters]');

if (tipoFilters) {
    let searchTimeout;

    tipoFilters.querySelectorAll('input[type="search"]').forEach((input) => {
        input.addEventListener('input', () => {
            window.clearTimeout(searchTimeout);
            searchTimeout = window.setTimeout(() => tipoFilters.requestSubmit(), 300);
        });
    });

    tipoFilters.querySelectorAll('select').forEach((select) => {
        select.addEventListener('change', () => tipoFilters.requestSubmit());
    });
}
