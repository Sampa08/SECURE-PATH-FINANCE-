/* ============================================================
   Secure Path Finance — main app JS
   ============================================================ */

'use strict';

// Register service worker & trigger update check
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker
      .register('/static/js/sw.js')
      .then(reg => {
        console.log('[SW] Registered:', reg.scope);
        reg.update();
      })
      .catch(err => console.warn('[SW] Registration failed:', err));
  });
}

document.addEventListener('DOMContentLoaded', () => {
  // 1. Auto-dismiss flash alerts after 6 seconds
  document.querySelectorAll('.alert.alert-dismissible[data-autohide="true"]').forEach(el => {
    setTimeout(() => {
      if (window.bootstrap && bootstrap.Alert) {
        bootstrap.Alert.getOrCreateInstance(el).close();
      }
    }, 6000);
  });

  // 2. Password visibility toggles
  document.querySelectorAll('[data-toggle-password]').forEach(btn => {
    btn.addEventListener('click', () => {
      const wrap = btn.closest('.spf-password-wrap');
      const input = wrap ? wrap.querySelector('input') : null;
      if (!input) return;

      const isPassword = input.type === 'password';
      input.type = isPassword ? 'text' : 'password';
      const icon = btn.querySelector('i');
      if (icon) {
        icon.classList.toggle('bi-eye', !isPassword);
        icon.classList.toggle('bi-eye-slash', isPassword);
      }
      btn.setAttribute('aria-label', isPassword ? 'Hide password' : 'Show password');
    });
  });

  // 3. NRC upload dropzones & live image preview
  document.querySelectorAll('.spf-dropzone').forEach(zone => {
    const fileInput = zone.querySelector('input[type="file"]');
    const previewBox = zone.querySelector('.spf-preview-box');
    const previewImg = zone.querySelector('.spf-preview-img');
    const fileMeta = zone.querySelector('.spf-file-meta');
    if (!fileInput) return;

    const handleFile = file => {
      if (!file) {
        zone.classList.remove('has-file');
        if (previewBox) previewBox.classList.remove('is-visible');
        return;
      }
      zone.classList.add('has-file');
      if (fileMeta) {
        const sizeMb = (file.size / (1024 * 1024)).toFixed(2);
        fileMeta.textContent = `${file.name} (${sizeMb} MB)`;
      }
      if (previewBox && previewImg && file.type.startsWith('image/')) {
        const reader = new FileReader();
        reader.onload = e => {
          previewImg.src = e.target.result;
          previewBox.classList.add('is-visible');
        };
        reader.readAsDataURL(file);
      }
    };

    fileInput.addEventListener('change', () => {
      handleFile(fileInput.files && fileInput.files[0]);
    });

    ['dragenter', 'dragover'].forEach(evt => {
      zone.addEventListener(evt, e => {
        e.preventDefault();
        zone.classList.add('is-dragover');
      });
    });

    ['dragleave', 'drop'].forEach(evt => {
      zone.addEventListener(evt, e => {
        e.preventDefault();
        zone.classList.remove('is-dragover');
      });
    });

    zone.addEventListener('drop', e => {
      const files = e.dataTransfer && e.dataTransfer.files;
      if (files && files.length > 0) {
        fileInput.files = files;
        handleFile(files[0]);
      }
    });
  });

  // 4. Client-side search filter for NRC Review Queue table
  const queueSearch = document.getElementById('nrcQueueSearch');
  if (queueSearch) {
    const rows = document.querySelectorAll('#nrcQueueTable tbody tr');
    const emptyNotice = document.getElementById('nrcQueueNoMatch');
    queueSearch.addEventListener('input', () => {
      const q = queueSearch.value.trim().toLowerCase();
      let visible = 0;
      rows.forEach(row => {
        const text = row.textContent.toLowerCase();
        const match = text.includes(q);
        row.style.display = match ? '' : 'none';
        if (match) visible += 1;
      });
      if (emptyNotice) {
        emptyNotice.classList.toggle('d-none', visible > 0);
      }
    });
  }

  // 5. Lightbox modal for NRC inspection
  const lightboxModalEl = document.getElementById('nrcLightboxModal');
  if (lightboxModalEl && window.bootstrap) {
    const lightboxImg = document.getElementById('nrcLightboxImg');
    const lightboxTitle = document.getElementById('nrcLightboxTitle');
    const modal = bootstrap.Modal.getOrCreateInstance(lightboxModalEl);

    document.querySelectorAll('[data-lightbox-src]').forEach(el => {
      el.addEventListener('click', () => {
        if (lightboxImg) lightboxImg.src = el.getAttribute('data-lightbox-src');
        if (lightboxTitle) lightboxTitle.textContent = el.getAttribute('data-lightbox-title') || 'Document Preview';
        modal.show();
      });
    });
  }

  // 6. Quick-fill rejection reason chips
  document.querySelectorAll('[data-reject-reason]').forEach(chip => {
    chip.addEventListener('click', () => {
      const target = document.getElementById('rejectReasonInput');
      if (!target) return;
      target.value = chip.getAttribute('data-reject-reason');
      target.focus();
    });
  });
});
