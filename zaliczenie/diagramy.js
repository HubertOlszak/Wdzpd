// Kliknięcie diagramu przełącza między dopasowaniem do kolumny a naturalnym rozmiarem.
function toggleSize(event) {
  const container = event.target.closest('.docusaurus-mermaid-container');
  const svg = container?.querySelector('svg');
  if (!svg) return;

  // Kliknięte miejsce ma zostać pod kursorem.
  const before = svg.getBoundingClientRect();
  const x = (event.clientX - before.left) / before.width;
  const y = (event.clientY - before.top) / before.height;
  container.classList.toggle('powiekszony');
  const after = svg.getBoundingClientRect();
  container.scrollLeft += after.left + x * after.width - event.clientX;
  window.scrollBy({ top: after.top + y * after.height - event.clientY, behavior: 'instant' });
}

if (typeof document !== 'undefined') {
  document.addEventListener('click', toggleSize);
}
