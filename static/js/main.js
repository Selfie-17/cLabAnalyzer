/* C Lab Automated Evaluation & Viva System - UI System Script */

function openModal(modalId) {
  const modal = document.getElementById(modalId);
  if (modal) {
    modal.classList.add('active');
  }
}

function closeModal(modalId) {
  const modal = document.getElementById(modalId);
  if (modal) {
    modal.classList.remove('active');
  }
}

function dismissFlash(btnElement) {
  const alert = btnElement.closest('.flash-alert');
  if (alert) {
    alert.style.opacity = '0';
    setTimeout(() => alert.remove(), 200);
  }
}

function switchTab(containerId, activeTabId) {
  const container = document.getElementById(containerId);
  if (!container) return;

  const buttons = container.querySelectorAll('.tab-btn');
  const contents = container.querySelectorAll('.tab-content');

  buttons.forEach(btn => {
    if (btn.getAttribute('data-tab') === activeTabId) {
      btn.classList.add('active');
    } else {
      btn.classList.remove('active');
    }
  });

  contents.forEach(content => {
    if (content.id === activeTabId) {
      content.classList.add('active');
    } else {
      content.classList.remove('active');
    }
  });
}

document.addEventListener('DOMContentLoaded', () => {
  // Bind escape key to close modals
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      document.querySelectorAll('.modal-backdrop.active').forEach(modal => {
        modal.classList.remove('active');
      });
    }
  });
});
