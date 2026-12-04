const sidebar = document.querySelector('#sidebar');
const sidebarBackdrop = document.querySelector('.sidebar-backdrop');
const currentPath = window.location.pathname.replace(/\/$/, '') || '/';

sidebar?.querySelectorAll('a.nav-link').forEach((link) => {
    const linkPath = new URL(link.href).pathname.replace(/\/$/, '') || '/';
    if (linkPath === currentPath) link.setAttribute('aria-current', 'page');
    link.addEventListener('click', () => document.dispatchEvent(new CustomEvent('contable:close-sidebar')));
});

sidebar?.querySelectorAll('[data-nav-group-toggle]').forEach((toggle) => {
    const submenu = document.getElementById(toggle.getAttribute('aria-controls'));
    if (!submenu) return;

    toggle.addEventListener('click', () => {
        const expanded = toggle.getAttribute('aria-expanded') === 'true';
        toggle.setAttribute('aria-expanded', String(!expanded));
        submenu.hidden = expanded;
        toggle.closest('.nav-group')?.classList.toggle('nav-group--expanded', !expanded);
    });
});

sidebarBackdrop?.addEventListener('click', () => document.dispatchEvent(new CustomEvent('contable:close-sidebar')));
