const taskTable = document.querySelector('.workspace--tareas');
const taskModal = document.querySelector('#modal-editar-tarea');
const taskModalTriggerSelector = '[data-open-task-modal]';
let activeTaskTrigger = null;
let historyRequestId = 0;

function setTaskReturnUrl(form, url) {
  const returnField = form?.querySelector('input[name="volver"]');
  if (returnField) returnField.value = url;
}

async function loadTaskHistory(url) {
  const requestId = ++historyRequestId;
  const list = taskModal.querySelector('[data-task-history-list]');
  const loading = taskModal.querySelector('[data-task-history-loading]');
  const empty = taskModal.querySelector('[data-task-history-empty]');
  const error = taskModal.querySelector('[data-task-history-error]');
  list.replaceChildren();
  loading.hidden = false;
  empty.hidden = true;
  error.hidden = true;

  try {
    const response = await fetch(url, { headers: { Accept: 'application/json' } });
    if (!response.ok) throw new Error('History request failed');
    const data = await response.json();
    if (requestId !== historyRequestId) return;
    if (!Array.isArray(data.entradas)) throw new Error('Invalid history response');

    loading.hidden = true;
    if (data.entradas.length === 0) {
      empty.hidden = false;
      return;
    }

    data.entradas.forEach((entry) => {
      const item = document.createElement('li');
      const summary = document.createElement('div');
      const status = document.createElement('span');
      const user = document.createElement('strong');
      const date = document.createElement('small');
      summary.className = 'task-history-entry__summary';
      status.className = `task-history-entry__status task-history-entry__status--${entry.estado_clave}`;
      status.textContent = entry.estado;
      user.className = 'task-history-entry__user';
      user.textContent = entry.usuario;
      date.className = 'task-history-entry__date';
      date.textContent = entry.fecha;
      summary.append(status, user, date);
      item.append(summary);
      if (entry.comentario) {
        const comment = document.createElement('p');
        comment.className = 'task-history-entry__comment';
        comment.textContent = entry.comentario;
        item.append(comment);
      }
      list.append(item);
    });
  } catch {
    if (requestId !== historyRequestId) return;
    loading.hidden = true;
    error.hidden = false;
  }
}

function openTaskModal(trigger) {
  if (!taskModal) return;
  activeTaskTrigger = trigger;
  const data = trigger.dataset;

  taskModal.querySelector('#task-modal-title').textContent = data.taskTitle;
  taskModal.querySelector('[data-task-summary-client]').textContent = data.taskClient;
  taskModal.querySelector('[data-task-summary-period]').textContent = `${data.taskFrequency} · ${data.taskPeriod}`;
  taskModal.querySelector('[data-task-summary-due]').textContent = `Vence: ${data.taskDue}`;
  taskModal.querySelector('[data-task-summary-state]').textContent = `Estado actual: ${data.taskStateLabel}`;

  const statusForm = taskModal.querySelector('[data-task-status-form]');
  statusForm.action = data.statusUrl;
  statusForm.elements.estado.value = data.taskState;
  statusForm.elements.comentario.value = '';
  setTaskReturnUrl(statusForm, data.returnUrl);

  loadTaskHistory(data.historyUrl);

  const uploadForm = taskModal.querySelector('[data-task-upload-form]');
  uploadForm.action = data.uploadUrl;
  uploadForm.querySelector('[data-task-file]').value = '';
  setTaskReturnUrl(uploadForm, data.returnUrl);

  const downloadLink = taskModal.querySelector('[data-task-download]');
  const noEvidence = taskModal.querySelector('[data-task-no-evidence]');
  const uploader = taskModal.querySelector('[data-task-evidence-uploader]');
  const deleteForm = taskModal.querySelector('[data-task-delete-form]');
  if (data.taskEvidence) {
    downloadLink.href = data.downloadUrl;
    downloadLink.textContent = `Descargar ${data.taskEvidence}`;
    downloadLink.hidden = false;
    noEvidence.hidden = true;
    uploader.textContent = data.taskEvidenceBy ? `Subida por ${data.taskEvidenceBy}` : '';
    uploader.hidden = !data.taskEvidenceBy;
    deleteForm.action = data.deleteEvidenceUrl;
    deleteForm.hidden = false;
    setTaskReturnUrl(deleteForm, data.returnUrl);
  } else {
    downloadLink.removeAttribute('href');
    downloadLink.hidden = true;
    noEvidence.hidden = false;
    uploader.hidden = true;
    deleteForm.hidden = true;
  }

  taskModal.hidden = false;
  taskModal.querySelector('[data-modal-close-button]')?.focus();
}

function closeTaskModal() {
  if (!taskModal) return;
  historyRequestId += 1;
  taskModal.hidden = true;
  activeTaskTrigger?.focus();
}

taskTable?.addEventListener('click', (event) => {
  const trigger = event.target.closest(taskModalTriggerSelector);
  if (trigger) openTaskModal(trigger);
});

taskModal?.addEventListener('click', (event) => {
  if (event.target.closest('[data-close-task-modal]')) closeTaskModal();
});

document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && taskModal && !taskModal.hidden) closeTaskModal();
});
