const API = '';

// ── State ──

let sites = [];
let notifications = [];

// ── Init ──

document.addEventListener('DOMContentLoaded', () => {
  loadSites();
  loadNotifications();
  loadSettings();
  setInterval(pollUnreadCount, 15000);
});

// ── Page Navigation ──

function showPage(page) {
  document.querySelectorAll('.page').forEach(p => p.style.display = 'none');
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));

  const pageEl = document.getElementById(`page-${page}`);
  if (pageEl) pageEl.style.display = 'block';

  const navEl = document.querySelector(`.nav-item[data-page="${page}"]`);
  if (navEl) navEl.classList.add('active');

  if (page === 'dashboard') loadSites();
  if (page === 'notifications') loadNotifications();
  if (page === 'settings') loadSettings();
}

// ── Sites ──

async function loadSites() {
  try {
    const res = await fetch(`${API}/api/sites`);
    sites = await res.json();
    renderSites();
  } catch (err) {
    showToast('Failed to load sites', 'error');
  }
}

function renderSites() {
  const container = document.getElementById('sites-container');
  if (sites.length === 0) {
    container.innerHTML = `
      <div class="empty-state" style="grid-column: 1/-1">
        <div class="icon">&#x1F310;</div>
        <p>No websites being monitored yet</p>
        <button class="btn btn-primary" onclick="openAddModal()">+ Add Your First Site</button>
      </div>
    `;
    return;
  }

  container.innerHTML = sites.map(site => `
    <div class="card site-card">
      <div class="site-card-header">
        <div>
          <div class="site-name">${esc(site.name)}</div>
          <div class="site-url">${esc(site.url)}</div>
        </div>
        <span class="site-status ${site.status === 'active' ? 'status-active' : 'status-paused'}">
          ${site.status}
        </span>
      </div>
      <div class="site-meta">
        <div class="meta-item">
          <span class="meta-label">Check Interval</span>
          <span class="meta-value">${formatInterval(site.check_interval)}</span>
        </div>
        <div class="meta-item">
          <span class="meta-label">Last Checked</span>
          <span class="meta-value">${site.last_checked ? timeAgo(site.last_checked) : 'Never'}</span>
        </div>
        <div class="meta-item">
          <span class="meta-label">Last Changed</span>
          <span class="meta-value">${site.last_changed ? timeAgo(site.last_changed) : 'No changes'}</span>
        </div>
        <div class="meta-item">
          <span class="meta-label">Content Hash</span>
          <span class="meta-value" style="font-family:monospace;font-size:0.75rem">${site.last_hash ? site.last_hash.substring(0, 12) + '...' : 'N/A'}</span>
        </div>
      </div>
      <div class="site-actions">
        <button class="btn btn-sm btn-secondary" onclick="checkNow(${site.id})">
          &#x1F504; Check Now
        </button>
        <button class="btn btn-sm btn-secondary" onclick="viewHistory(${site.id}, '${esc(site.name)}')">
          &#x1F4C3; History
        </button>
        <button class="btn btn-sm btn-secondary" onclick="toggleSite(${site.id}, '${site.status}')">
          ${site.status === 'active' ? '&#x23F8; Pause' : '&#x25B6; Resume'}
        </button>
        <button class="btn btn-sm btn-danger" onclick="deleteSite(${site.id}, '${esc(site.name)}')">
          &#x1F5D1;
        </button>
      </div>
    </div>
  `).join('');
}

async function addSite() {
  const name = document.getElementById('site-name').value.trim();
  const url = document.getElementById('site-url').value.trim();
  const interval = parseInt(document.getElementById('site-interval').value);

  if (!name || !url) {
    showToast('Please fill in all fields', 'error');
    return;
  }

  const btn = document.getElementById('add-site-btn');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Adding...';

  try {
    const res = await fetch(`${API}/api/sites`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, name, check_interval: interval }),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Failed to add site');
    }

    closeAddModal();
    loadSites();
    showToast(`Now monitoring ${name}`, 'success');
  } catch (err) {
    showToast(err.message, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = 'Add Site';
  }
}

async function checkNow(siteId) {
  showToast('Checking site...', 'info');
  try {
    const res = await fetch(`${API}/api/sites/${siteId}/check`, { method: 'POST' });
    const result = await res.json();
    if (result.changed) {
      showToast('Change detected!', 'success');
    } else if (result.error) {
      showToast(`Check failed: ${result.error}`, 'error');
    } else {
      showToast('No changes detected', 'info');
    }
    loadSites();
  } catch (err) {
    showToast('Check failed', 'error');
  }
}

async function toggleSite(siteId, currentStatus) {
  const newStatus = currentStatus === 'active' ? 'paused' : 'active';
  try {
    await fetch(`${API}/api/sites/${siteId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: newStatus }),
    });
    loadSites();
    showToast(`Site ${newStatus}`, 'success');
  } catch (err) {
    showToast('Failed to update site', 'error');
  }
}

async function deleteSite(siteId, name) {
  if (!confirm(`Delete "${name}" from monitoring?`)) return;
  try {
    await fetch(`${API}/api/sites/${siteId}`, { method: 'DELETE' });
    loadSites();
    showToast('Site removed', 'success');
  } catch (err) {
    showToast('Failed to delete site', 'error');
  }
}

// ── History ──

async function viewHistory(siteId, siteName) {
  document.getElementById('history-title').textContent = `History: ${siteName}`;
  showPage('history');

  const container = document.getElementById('history-container');
  container.innerHTML = '<div style="text-align:center;padding:32px"><span class="spinner"></span></div>';

  try {
    const res = await fetch(`${API}/api/sites/${siteId}/snapshots?limit=50`);
    const snapshots = await res.json();

    if (snapshots.length === 0) {
      container.innerHTML = `
        <div class="empty-state">
          <div class="icon">&#x1F4C2;</div>
          <p>No check history yet</p>
        </div>
      `;
      return;
    }

    container.innerHTML = snapshots.map(snap => `
      <div class="history-item ${snap.changed ? 'changed' : ''}">
        <div class="history-header">
          <span class="history-time">${formatDate(snap.checked_at)}</span>
          <span class="change-badge ${snap.changed ? 'changed' : 'no-change'}">
            ${snap.changed ? 'Changed' : 'No Change'}
          </span>
        </div>
        <div style="font-size:0.82rem;color:var(--text-secondary);font-family:monospace">
          Hash: ${snap.content_hash.substring(0, 16)}...
        </div>
        ${snap.changed && snap.diff_html ? `
          <details style="margin-top:12px">
            <summary style="cursor:pointer;color:var(--accent);font-size:0.9rem">View Changes</summary>
            <div class="diff-container">${snap.diff_html}</div>
          </details>
        ` : ''}
      </div>
    `).join('');
  } catch (err) {
    container.innerHTML = '<p style="color:var(--danger)">Failed to load history</p>';
  }
}

// ── Notifications ──

async function loadNotifications() {
  try {
    const res = await fetch(`${API}/api/notifications?limit=50`);
    notifications = await res.json();
    renderNotifications();
    updateBadge();
  } catch (err) {
    console.error('Failed to load notifications', err);
  }
}

function renderNotifications() {
  const container = document.getElementById('notifications-container');
  if (notifications.length === 0) {
    container.innerHTML = `
      <div class="empty-state">
        <div class="icon">&#x1F514;</div>
        <p>No notifications yet</p>
      </div>
    `;
    return;
  }

  container.innerHTML = notifications.map(n => `
    <div class="notification-item ${n.read ? '' : 'unread'}">
      <span class="notification-icon">
        ${n.notification_type === 'error' ? '&#x26A0;' : '&#x1F504;'}
      </span>
      <div class="notification-body">
        <div class="notification-message">${esc(n.message)}</div>
        <div class="notification-time">${timeAgo(n.created_at)}</div>
      </div>
      <div class="notification-actions">
        ${!n.read ? `<button class="btn-icon" onclick="markRead(${n.id})" title="Mark read">&#x2713;</button>` : ''}
      </div>
    </div>
  `).join('');
}

async function markRead(id) {
  await fetch(`${API}/api/notifications/${id}/read`, { method: 'PUT' });
  loadNotifications();
}

async function markAllRead() {
  await fetch(`${API}/api/notifications/read-all`, { method: 'PUT' });
  loadNotifications();
  showToast('All notifications marked as read', 'success');
}

async function pollUnreadCount() {
  try {
    const res = await fetch(`${API}/api/notifications/unread-count`);
    const data = await res.json();
    updateBadgeCount(data.count);
  } catch (_) {}
}

function updateBadge() {
  const unread = notifications.filter(n => !n.read).length;
  updateBadgeCount(unread);
}

function updateBadgeCount(count) {
  const badge = document.getElementById('notif-badge');
  if (count > 0) {
    badge.style.display = 'inline';
    badge.textContent = count > 99 ? '99+' : count;
  } else {
    badge.style.display = 'none';
  }
}

// ── Settings ──

async function loadSettings() {
  try {
    const res = await fetch(`${API}/api/settings/smtp`);
    const s = await res.json();
    document.getElementById('email-enabled').checked = s.email_enabled === 'true' || s.email_enabled === true;
    document.getElementById('smtp-host').value = s.smtp_host || '';
    document.getElementById('smtp-port').value = s.smtp_port || 587;
    document.getElementById('smtp-user').value = s.smtp_user || '';
    document.getElementById('smtp-password').value = s.smtp_password || '';
    document.getElementById('smtp-from').value = s.smtp_from || '';
    document.getElementById('notify-email').value = s.notify_email || '';
  } catch (err) {
    console.error('Failed to load settings', err);
  }
}

async function saveSettings() {
  const settings = {
    email_enabled: document.getElementById('email-enabled').checked,
    smtp_host: document.getElementById('smtp-host').value,
    smtp_port: parseInt(document.getElementById('smtp-port').value) || 587,
    smtp_user: document.getElementById('smtp-user').value,
    smtp_password: document.getElementById('smtp-password').value,
    smtp_from: document.getElementById('smtp-from').value,
    notify_email: document.getElementById('notify-email').value,
  };

  try {
    await fetch(`${API}/api/settings/smtp`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(settings),
    });
    showToast('Settings saved', 'success');
  } catch (err) {
    showToast('Failed to save settings', 'error');
  }
}

// ── Modal ──

function openAddModal() {
  document.getElementById('site-name').value = '';
  document.getElementById('site-url').value = '';
  document.getElementById('site-interval').value = '300';
  document.getElementById('add-modal').classList.add('active');
}

function closeAddModal() {
  document.getElementById('add-modal').classList.remove('active');
}

document.getElementById('add-modal').addEventListener('click', (e) => {
  if (e.target === e.currentTarget) closeAddModal();
});

// ── Helpers ──

function esc(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

function formatInterval(seconds) {
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} hr`;
  return `${Math.floor(seconds / 86400)} day`;
}

function formatDate(dateStr) {
  const d = new Date(dateStr + 'Z');
  return d.toLocaleString();
}

function timeAgo(dateStr) {
  const now = new Date();
  const d = new Date(dateStr + 'Z');
  const diff = Math.floor((now - d) / 1000);

  if (diff < 60) return 'Just now';
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
}

function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.innerHTML = `<span>${esc(message)}</span>`;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 4000);
}
