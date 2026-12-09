const menuButton = document.querySelector('.menu-toggle');
const nav = document.querySelector('.header__nav');
menuButton?.addEventListener('click', () => {
  const isOpen = nav.classList.toggle('is-open');
  menuButton.setAttribute('aria-expanded', String(isOpen));
});
nav?.querySelectorAll('a').forEach((link) => link.addEventListener('click', () => nav.classList.remove('is-open')));
const dateInputs = document.querySelectorAll('input[type="date"]');
const today = new Date().toISOString().split('T')[0];
dateInputs.forEach((input) => input.min = today);
const startDate = document.querySelector('input[name="date_start"]');
const finishDate = document.querySelector('input[name="date_finish"]');
startDate?.addEventListener('change', () => { if (finishDate) finishDate.min = startDate.value; });
