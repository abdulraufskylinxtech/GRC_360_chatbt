/* ═══════════════════════════════════════════════════════
   GRC360 AI — Enterprise Policy Intelligence
   Frontend Application Logic  (v4.0.0)
   ═══════════════════════════════════════════════════════ */

const API = window.location.origin;

/* ────────── State ────────── */
const state = {
  userId:    null,
  email:     null,
  orgId:     null,
  sessionId: null,
  messages:  [],
  files:     [],          // per-session files
  orgDocs:   [],          // organisation-wide documents
  isLoading: false,
};

/* ────────── DOM Refs ────────── */
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const dom = {
  loginScreen:       $('#login-screen'),
  appScreen:         $('#app-screen'),
  loginForm:         $('#login-form'),
  loginUserId:       $('#login-user-id'),
  loginEmail:        $('#login-email'),
  loginOrgId:        $('#login-org-id'),
  loginBtn:          $('#login-btn'),
  serverDot:         $('#server-status-dot'),
  serverText:        $('#server-status-text'),

  sidebar:           $('.sidebar'),
  sidebarToggle:     $('#sidebar-toggle'),
  newSessionBtn:     $('#new-session-btn'),

  ocrToggle:         $('#ocr-toggle'),
  ocrLangGroup:      $('#ocr-lang-group'),
  ocrLang:           $('#ocr-lang'),
  fileInput:         $('#file-input'),
  dropZone:          $('#drop-zone'),
  fileNameDisplay:   $('#file-name-display'),
  uploadFileBtn:     $('#upload-file-btn'),
  urlInput:          $('#url-input'),
  uploadUrlBtn:      $('#upload-url-btn'),
  uploadProgress:    $('#upload-progress'),
  progressFill:      $('#progress-fill'),
  uploadStatusText:  $('#upload-status-text'),

  categoryFilter:    $('#category-filter'),
  fileCount:         $('#file-count'),
  fileList:          $('#file-list'),

  userAvatar:        $('#user-avatar'),
  userDisplayId:     $('#user-display-id'),
  sessionDisplay:    $('#session-display'),
  orgDisplay:        $('#org-display'),
  logoutBtn:         $('#logout-btn'),

  messagesContainer: $('#messages-container'),
  welcomeMessage:    $('#welcome-message'),
  chatForm:          $('#chat-form'),
  chatInput:         $('#chat-input'),
  sendBtn:           $('#send-btn'),
  clearChatBtn:      $('#clear-chat-btn'),
};

/* ────────── Helpers ────────── */
function toast(message, type = 'info') {
  const container = $('#toast-container');
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; setTimeout(() => el.remove(), 300); }, 4000);
}

function shortId(id) { return id ? id.substring(0, 8) : '—'; }
function getCategoryClass(cat) {
  if (!cat) return 'other';
  const lc = cat.toLowerCase();
  if (lc.includes('polic'))     return 'policies';
  if (lc.includes('law') || lc.includes('regulat')) return 'laws';
  if (lc.includes('standard')) return 'standards';
  if (lc.includes('process') || lc.includes('procedure')) return 'procedures';
  if (lc.includes('guideline'))return 'guidelines';
  return 'other';
}

/* ────────── Server Health ────────── */
async function checkServer() {
  try {
    const res = await fetch(`${API}/`);
    if (res.ok) {
      dom.serverDot.className = 'status-dot online';
      dom.serverText.textContent = 'Server online';
      return true;
    }
  } catch (_) {}
  dom.serverDot.className = 'status-dot offline';
  dom.serverText.textContent = 'Server offline';
  return false;
}

/* ═══════════════ AUTH / SESSION ═══════════════ */

async function login(userId, email, orgId) {
  const res = await fetch(`${API}/users/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ user_id: userId, email, org_id: orgId }),
  });
  if (!res.ok) throw new Error(`Registration failed (${res.status})`);
  const data = await res.json();
  state.userId    = data.user_id;
  state.email     = email;
  state.orgId     = data.org_id || orgId;
  state.sessionId = data.session_id;

  saveState();
  showApp();
  loadOrgDocuments();
}

function saveState() {
  localStorage.setItem('grc360_state', JSON.stringify({
    userId:    state.userId,
    email:     state.email,
    orgId:     state.orgId,
    sessionId: state.sessionId,
  }));
}

function loadState() {
  try {
    const s = JSON.parse(localStorage.getItem('grc360_state'));
    if (s && s.userId && s.sessionId) {
      state.userId    = s.userId;
      state.email     = s.email;
      state.orgId     = s.orgId || 'default';
      state.sessionId = s.sessionId;
      return true;
    }
  } catch (_) {}
  return false;
}

function logout() {
  localStorage.removeItem('grc360_state');
  state.userId = null; state.email = null; state.orgId = null; state.sessionId = null;
  state.messages = []; state.files = []; state.orgDocs = [];
  showLogin();
}

/* ═══════════════ SCREEN SWITCHING ═══════════════ */

function showLogin() {
  dom.loginScreen.classList.remove('hidden');
  dom.appScreen.classList.add('hidden');
}

function showApp() {
  dom.loginScreen.classList.add('hidden');
  dom.appScreen.classList.remove('hidden');

  dom.userAvatar.textContent = (state.userId || 'U')[0].toUpperCase();
  dom.userDisplayId.textContent = state.userId;
  dom.sessionDisplay.textContent = `Session: ${shortId(state.sessionId)}`;
  dom.orgDisplay.textContent = `Org: ${state.orgId}`;

  renderMessages();
}

/* ═══════════════ FILE UPLOAD ═══════════════ */

let selectedFile = null;

function initUpload() {
  // Tabs
  $$('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      $$('.tab-btn').forEach(b => b.classList.remove('active'));
      $$('.tab-content').forEach(c => c.classList.remove('active'));
      btn.classList.add('active');
      $(`#${btn.dataset.tab}`).classList.add('active');
    });
  });

  // OCR toggle
  dom.ocrToggle.addEventListener('change', () => {
    dom.ocrLangGroup.classList.toggle('hidden', !dom.ocrToggle.checked);
  });

  // Drop zone
  dom.dropZone.addEventListener('click', () => dom.fileInput.click());
  dom.dropZone.addEventListener('dragover', e => { e.preventDefault(); dom.dropZone.classList.add('dragover'); });
  dom.dropZone.addEventListener('dragleave', () => dom.dropZone.classList.remove('dragover'));
  dom.dropZone.addEventListener('drop', e => {
    e.preventDefault(); dom.dropZone.classList.remove('dragover');
    if (e.dataTransfer.files.length) selectFile(e.dataTransfer.files[0]);
  });
  dom.fileInput.addEventListener('change', () => { if (dom.fileInput.files.length) selectFile(dom.fileInput.files[0]); });

  dom.uploadFileBtn.addEventListener('click', () => uploadLocalFile());
  dom.uploadUrlBtn.addEventListener('click', () => uploadFromUrl());
}

function selectFile(file) {
  const ext = file.name.split('.').pop().toLowerCase();
  if (!['pdf','docx','pptx'].includes(ext)) { toast('Unsupported format. Use PDF, DOCX, or PPTX.', 'error'); return; }
  selectedFile = file;
  dom.fileNameDisplay.textContent = file.name;
  dom.fileNameDisplay.classList.remove('hidden');
  dom.uploadFileBtn.disabled = false;
}

async function uploadLocalFile() {
  if (!selectedFile || !state.sessionId) return;
  const fd = new FormData();
  fd.append('file', selectedFile);
  fd.append('user_id', state.userId);
  fd.append('session_id', state.sessionId);
  fd.append('use_ocr', dom.ocrToggle.checked);
  if (dom.ocrToggle.checked) fd.append('ocr_lang', dom.ocrLang.value);

  showUploadProgress('Uploading...');
  try {
    const res = await fetch(`${API}/upload/file`, { method: 'POST', body: fd });
    if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || 'Upload failed'); }
    const data = await res.json();
    setUploadProgress(100, 'Processing complete!');
    toast(`Uploaded: ${data.filename || selectedFile.name}`, 'success');
    selectedFile = null;
    dom.fileNameDisplay.classList.add('hidden');
    dom.uploadFileBtn.disabled = true;
    dom.fileInput.value = '';
    loadOrgDocuments();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    setTimeout(hideUploadProgress, 2000);
  }
}

async function uploadFromUrl() {
  const url = dom.urlInput.value.trim();
  if (!url || !state.sessionId) return;
  showUploadProgress('Downloading...');
  try {
    const res = await fetch(`${API}/upload`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        user_id: state.userId,
        file_url: url,
        session_id: state.sessionId,
        use_ocr: dom.ocrToggle.checked,
        ocr_lang: dom.ocrToggle.checked ? dom.ocrLang.value : 'en',
      }),
    });
    if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || 'Upload failed'); }
    setUploadProgress(100, 'Done!');
    toast('Document uploaded from URL', 'success');
    dom.urlInput.value = '';
    loadOrgDocuments();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    setTimeout(hideUploadProgress, 2000);
  }
}

function showUploadProgress(text) {
  dom.uploadProgress.classList.remove('hidden');
  dom.uploadStatusText.textContent = text;
  setUploadProgress(30);
}
function setUploadProgress(pct, text) {
  dom.progressFill.style.width = `${pct}%`;
  if (text) dom.uploadStatusText.textContent = text;
}
function hideUploadProgress() {
  dom.uploadProgress.classList.add('hidden');
  dom.progressFill.style.width = '0%';
}

/* ═══════════════ DOCUMENT LIBRARY ═══════════════ */

async function loadOrgDocuments() {
  if (!state.orgId) return;
  try {
    const cat = dom.categoryFilter.value;
    let url = `${API}/org/${encodeURIComponent(state.orgId)}/documents`;
    if (cat) url += `?category=${encodeURIComponent(cat)}`;
    const res = await fetch(url);
    if (!res.ok) {
      // Fallback: try session files endpoint
      await loadSessionFiles();
      return;
    }
    const data = await res.json();
    state.orgDocs = data.documents || [];
    renderDocuments();
  } catch (err) {
    console.warn('Org docs endpoint unavailable, falling back:', err);
    await loadSessionFiles();
  }
}

async function loadSessionFiles() {
  if (!state.sessionId) return;
  try {
    const res = await fetch(`${API}/sessions/${state.sessionId}/files`);
    if (!res.ok) return;
    const data = await res.json();
    state.orgDocs = (data.files || []).map(f => ({
      file_id: f.file_id || f.id,
      filename: f.filename || f.file_name,
      category: f.category || 'General',
      upload_date: f.upload_date || f.uploaded_at,
      total_chunks: f.total_chunks || 0,
    }));
    renderDocuments();
  } catch (err) {
    console.warn('Failed to load session files:', err);
  }
}

function renderDocuments() {
  const docs = state.orgDocs;
  dom.fileCount.textContent = docs.length;

  if (!docs.length) {
    dom.fileList.innerHTML = '<div class="empty-state">No documents uploaded yet</div>';
    return;
  }

  // Group by category
  const groups = {};
  docs.forEach(doc => {
    const cat = doc.category || 'General';
    if (!groups[cat]) groups[cat] = [];
    groups[cat].push(doc);
  });

  let html = '';
  const sortedCats = Object.keys(groups).sort();
  for (const cat of sortedCats) {
    const catClass = getCategoryClass(cat);
    html += `<div class="category-group-header">${escapeHtml(cat)} (${groups[cat].length})</div>`;
    for (const doc of groups[cat]) {
      const date = doc.upload_date ? new Date(doc.upload_date).toLocaleDateString() : '';
      const chunks = doc.total_chunks ? ` · ${doc.total_chunks} chunks` : '';
      html += `
        <div class="file-item" data-file-id="${escapeHtml(String(doc.file_id))}">
          <div class="file-icon">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
              <polyline points="14 2 14 8 20 8"/>
            </svg>
          </div>
          <div class="file-info">
            <div class="file-title" title="${escapeHtml(doc.filename)}">${escapeHtml(doc.filename)}</div>
            <div class="file-meta">
              <span class="category-badge ${catClass}">${escapeHtml(cat)}</span>
              ${date ? `<span>${date}</span>` : ''}
              ${chunks ? `<span>${chunks}</span>` : ''}
            </div>
          </div>
          <div class="file-actions">
            <button class="file-delete-btn" title="Remove document" onclick="deleteDocument('${escapeHtml(String(doc.file_id))}')">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
              </svg>
            </button>
          </div>
        </div>`;
    }
  }
  dom.fileList.innerHTML = html;
}

async function deleteDocument(fileId) {
  if (!confirm('Remove this document from the library?')) return;
  try {
    const res = await fetch(`${API}/documents/${fileId}`, { method: 'DELETE' });
    if (!res.ok) {
      const e = await res.json().catch(() => ({}));
      throw new Error(e.detail || 'Delete failed');
    }
    toast('Document removed', 'success');
    loadOrgDocuments();
  } catch (err) {
    toast(err.message, 'error');
  }
}

/* ═══════════════ CHAT ═══════════════ */

function renderMessages() {
  if (!state.messages.length) {
    dom.welcomeMessage.classList.remove('hidden');
    return;
  }
  dom.welcomeMessage.classList.add('hidden');

  // Only re-render if needed
  const existingCount = dom.messagesContainer.querySelectorAll('.message').length;
  if (existingCount === state.messages.length) return;

  // Render new messages
  for (let i = existingCount; i < state.messages.length; i++) {
    const msg = state.messages[i];
    appendMessageEl(msg.role, msg.content);
  }
  scrollToBottom();
}

function appendMessageEl(role, content) {
  dom.welcomeMessage.classList.add('hidden');
  const div = document.createElement('div');
  div.className = `message ${role}`;

  const avatarLetter = role === 'user' ? (state.userId || 'U')[0].toUpperCase() : 'AI';
  const avatarHtml = `<div class="message-avatar">${avatarLetter}</div>`;

  let bodyHtml;
  if (role === 'user') {
    bodyHtml = `<div class="message-content">${escapeHtml(content)}</div>`;
  } else {
    bodyHtml = `<div class="message-content">${formatAssistantMessage(content)}</div>`;
  }

  div.innerHTML = avatarHtml + bodyHtml;
  dom.messagesContainer.appendChild(div);
}

function formatAssistantMessage(text) {
  // Extract unique citations for summary
  const citationRegex = /\[([^\[\]]*?,\s*Page\s*\d+[^\[\]]*?)\]/g;
  const citations = [];
  let match;
  while ((match = citationRegex.exec(text)) !== null) {
    citations.push(match[1].trim());
  }
  const uniqueSources = [...new Set(citations.map(c => c.split(',')[0].trim()))];

  // Replace inline citations with styled pills
  let formatted = escapeHtml(text).replace(
    /\[([^\[\]]*?,\s*Page\s*\d+[^\[\]]*?)\]/g,
    (_, citation) => {
      return `<span class="citation-pill">
        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
          <polyline points="14 2 14 8 20 8"/>
        </svg>
        ${citation}
      </span>`;
    }
  );

  // Convert newlines to paragraphs
  formatted = formatted
    .split(/\n{2,}/)
    .map(p => `<p>${p.replace(/\n/g, '<br>')}</p>`)
    .join('');

  // Add sources summary if citations found
  if (uniqueSources.length > 0) {
    formatted += `
      <div class="sources-summary">
        <div class="sources-summary-title">Sources Referenced</div>
        <div class="sources-list">
          ${uniqueSources.map(s => `<span class="source-tag">${s}</span>`).join('')}
        </div>
      </div>`;
  }

  return formatted;
}

function showTypingIndicator() {
  const div = document.createElement('div');
  div.className = 'message assistant';
  div.id = 'typing-indicator';
  div.innerHTML = `
    <div class="message-avatar">AI</div>
    <div class="message-content">
      <div class="typing-indicator">
        <div class="typing-dot"></div>
        <div class="typing-dot"></div>
        <div class="typing-dot"></div>
      </div>
    </div>`;
  dom.messagesContainer.appendChild(div);
  scrollToBottom();
}

function removeTypingIndicator() {
  const el = $('#typing-indicator');
  if (el) el.remove();
}

async function sendMessage(question) {
  if (state.isLoading || !question.trim()) return;
  state.isLoading = true;
  dom.sendBtn.disabled = true;

  // Add user message
  state.messages.push({ role: 'user', content: question });
  appendMessageEl('user', question);
  dom.chatInput.value = '';
  autoResize(dom.chatInput);
  showTypingIndicator();

  try {
    const body = {
      user_id: state.userId,
      question,
      session_id: state.sessionId,
    };

    // Prefer /chat/smart if available, fall back to /chat
    let endpoint = '/chat/smart';
    let res = await fetch(`${API}${endpoint}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });

    if (res.status === 404) {
      endpoint = '/chat';
      res = await fetch(`${API}${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
    }

    if (!res.ok) {
      const e = await res.json().catch(() => ({}));
      throw new Error(e.detail || `Chat error (${res.status})`);
    }

    const data = await res.json();
    
    // Handle answer format: can be a list of {answer, reference} or a plain string
    let answer;
    if (Array.isArray(data.answer)) {
      answer = data.answer.map(item => {
        if (typeof item === 'object' && item.answer) {
          let text = item.answer;
          if (item.reference) text += `\n\nReference: ${item.reference}`;
          return text;
        }
        return String(item);
      }).join('\n\n');
    } else {
      answer = data.answer || data.response || 'No response received.';
    }

    state.messages.push({ role: 'assistant', content: answer });
    removeTypingIndicator();
    appendMessageEl('assistant', answer);
    scrollToBottom();

  } catch (err) {
    removeTypingIndicator();
    state.messages.push({ role: 'assistant', content: `Error: ${err.message}` });
    appendMessageEl('assistant', `Error: ${err.message}`);
    toast(err.message, 'error');
  } finally {
    state.isLoading = false;
    dom.sendBtn.disabled = false;
  }
}

function scrollToBottom() {
  dom.messagesContainer.scrollTop = dom.messagesContainer.scrollHeight;
}

/* ────────── Text area auto-resize ────────── */
function autoResize(el) {
  el.style.height = 'auto';
  el.style.height = Math.min(el.scrollHeight, 140) + 'px';
}

/* ────────── Escape HTML ────────── */
function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

/* ═══════════════ EVENT LISTENERS ═══════════════ */

function initEventListeners() {
  // Login form
  dom.loginForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const uid   = dom.loginUserId.value.trim();
    const email = dom.loginEmail.value.trim();
    const orgId = dom.loginOrgId.value.trim() || 'default';
    if (!uid || !email) return;
    dom.loginBtn.disabled = true;
    dom.loginBtn.innerHTML = '<span>Connecting...</span>';
    try {
      await login(uid, email, orgId);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      dom.loginBtn.disabled = false;
      dom.loginBtn.innerHTML = '<span>Get Started</span><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12h14M12 5l7 7-7 7"/></svg>';
    }
  });

  // Chat form
  dom.chatForm.addEventListener('submit', (e) => {
    e.preventDefault();
    sendMessage(dom.chatInput.value);
  });

  // Auto-resize
  dom.chatInput.addEventListener('input', () => {
    autoResize(dom.chatInput);
    dom.sendBtn.disabled = !dom.chatInput.value.trim();
  });

  // Enter to send (shift+enter for newline)
  dom.chatInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (dom.chatInput.value.trim()) sendMessage(dom.chatInput.value);
    }
  });

  // Quick actions
  $$('.quick-action').forEach(btn => {
    btn.addEventListener('click', () => {
      const q = btn.dataset.question;
      if (q) sendMessage(q);
    });
  });

  // Clear chat
  dom.clearChatBtn.addEventListener('click', () => {
    state.messages = [];
    dom.messagesContainer.querySelectorAll('.message').forEach(el => el.remove());
    dom.welcomeMessage.classList.remove('hidden');
  });

  // New session
  dom.newSessionBtn.addEventListener('click', async () => {
    try {
      await login(state.userId, state.email, state.orgId);
      state.messages = [];
      dom.messagesContainer.querySelectorAll('.message').forEach(el => el.remove());
      dom.welcomeMessage.classList.remove('hidden');
      toast('New session started', 'success');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  // Sidebar toggle (mobile)
  dom.sidebarToggle.addEventListener('click', () => {
    dom.sidebar.classList.toggle('open');
  });

  // Logout
  dom.logoutBtn.addEventListener('click', logout);

  // Category filter
  dom.categoryFilter.addEventListener('change', () => loadOrgDocuments());
}

/* ═══════════════ INIT ═══════════════ */

async function init() {
  initUpload();
  initEventListeners();

  const online = await checkServer();

  if (loadState()) {
    showApp();
    if (online) loadOrgDocuments();
  } else {
    showLogin();
  }
}

document.addEventListener('DOMContentLoaded', init);
