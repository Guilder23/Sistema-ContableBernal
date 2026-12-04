const feriadoFilters = document.querySelector('[data-live-filters]');

if (feriadoFilters) {
    let searchTimeout;

    feriadoFilters.querySelectorAll('input[type="search"]').forEach((input) => {
        input.addEventListener('input', () => {
            window.clearTimeout(searchTimeout);
            searchTimeout = window.setTimeout(() => feriadoFilters.requestSubmit(), 300);
        });
    });

    feriadoFilters.querySelectorAll('select').forEach((select) => {
        select.addEventListener('change', () => feriadoFilters.requestSubmit());
    });
}
