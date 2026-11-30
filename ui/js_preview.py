"""App preview JavaScript fragment; composed in the shared application scope.

The pane frames a web app running on this computer. Python decides which
addresses are allowed (``core/preview_url.py``); this script only asks, shows
and refuses the SpeS page's own origin. Reply text is never parsed as HTML.
"""

JAVASCRIPT = r"""
  // ── App preview (loopback web apps) ─────────────────────
  const previewPane = document.getElementById('previewPane');
  const previewFrame = document.getElementById('previewFrame');
  const previewAddress = document.getElementById('previewAddress');
  const previewNote = document.getElementById('previewNote');
  const btnPreview = document.getElementById('btnPreview');
  const PREVIEW_LINK_RE = /\bhttps?:\/\/(?:localhost|127\.0\.0\.1|\[::1\]|[a-z0-9-]+\.localhost)(?::\d{1,5})?(?:\/[^\s<>"'`)\]\\]*)?/gi;
  // A backslash ends the address: technical details carry escaped "\r\n" text
  // (live 13 Nov: "localhost:18431/login\r\nalembic.ini..." became one link).
  const PREVIEW_HINT = 'Sayfa boş kalırsa uygulama çerçeve içinde gösterilmeyi engelliyor olabilir; ayrı pencerede açın.';
  let previewUrl = '';
  let previewReqSeq = 0;

  function setPreviewNote(text, tone) {
    previewNote.textContent = text || '';
    if (tone) previewNote.dataset.tone = tone; else delete previewNote.dataset.tone;
  }

  function showPreviewPane(shown) {
    document.body.classList.toggle('show-preview', shown);
    btnPreview?.classList.toggle('active', shown);
    btnPreview?.setAttribute('aria-expanded', shown ? 'true' : 'false');
  }

  function encodeUrlPath(path) {
    return String(path || '').replace(/\\/g, '/').split('/').map(encodeURIComponent).join('/');
  }

  async function checkPreviewUrl(raw) {
    const result = await window.pywebview.api.preview_check_url(String(raw ?? ''));
    if (result.status !== 'ok') throw new Error(String(result.data || 'Adres açılamadı'));
    // The previewed page must never share the SpeS page's origin.
    if (location.origin && location.origin !== 'null' && new URL(result.data).origin === location.origin) {
      throw new Error('SpeS arayüzünün kendi adresi önizlenemez');
    }
    return result.data;
  }

  async function openPreview(raw) {
    showPreviewPane(true);
    const reqSeq = ++previewReqSeq;
    const convId = currentConvId || '';
    const isStale = () => reqSeq !== previewReqSeq || (currentConvId || '') !== convId;
    const requested = String(raw ?? '').trim();
    try {
      const url = await checkPreviewUrl(requested);
      if (isStale()) return;
      previewUrl = url;
      previewAddress.value = url;
      setPreviewNote('Uygulama yoklanıyor…');
      const probe = await window.pywebview.api.preview_frame_policy(url);
      if (isStale()) return;
      const policy = probe.status === 'ok' ? probe.data : 'allowed';
      if (policy === 'unreachable') {
        previewFrame.removeAttribute('src'); previewFrame.hidden = true;
        setPreviewNote('Bu adreste yanıt veren bir uygulama yok. Sunucunun çalıştığından ve portun doğru olduğundan emin olun.', 'error');
        return;
      }
      if (policy === 'blocked') {
        previewFrame.removeAttribute('src'); previewFrame.hidden = true;
        setPreviewNote('Bu uygulama güvenlik ayarı gereği başka bir sayfanın içinde gösterilmiyor; ayrı önizleme penceresinde açıldı.');
        await openPreviewWindow(url);
        return;
      }
      previewFrame.hidden = false;
      previewFrame.src = url;
      setPreviewNote(PREVIEW_HINT);
    } catch (err) {
      if (isStale()) return;
      // Clear any previous working page so the failed target is never confused with an old iframe (B5).
      previewUrl = '';
      previewFrame.removeAttribute('src');
      previewFrame.hidden = true;
      setPreviewNote(err.message || 'Adres açılamadı', 'error');
    }
  }

  async function openPreviewWindow(raw) {
    const target = raw || previewAddress.value || previewUrl;
    if (!target) { setPreviewNote('Önce bir adres yazın.', 'error'); return; }
    const result = await window.pywebview.api.preview_open_window(String(target));
    if (result.status !== 'ok') setPreviewNote(String(result.data || 'Pencere açılamadı'), 'error');
  }

  function clearPreviewFrame() {
    previewReqSeq++;
    previewUrl = '';
    if (previewAddress) previewAddress.value = '';
    previewFrame.removeAttribute('src');
    previewFrame.hidden = true;
    setPreviewNote('');
  }

  function cancelPendingPanelOpens() {
    panelOpenSeq++;
    panelWorkResultSeq++;
    previewReqSeq++;
  }

  function closePreview() {
    showPreviewPane(false);
    cancelPendingPanelOpens();
    clearPreviewFrame();
  }

  btnPreview?.addEventListener('click', () => {
    if (document.body.classList.contains('show-preview')) {
      cancelPendingPanelOpens();
      showPreviewPane(false);
      return;
    }
    showPreviewPane(true);
    if (!previewUrl) previewAddress.focus();
  });
  document.getElementById('previewBar').addEventListener('submit', (event) => { event.preventDefault(); openPreview(previewAddress.value); });
  document.getElementById('btnPreviewReload').addEventListener('click', () => { if (previewUrl) openPreview(previewUrl); });
  document.getElementById('btnPreviewWindow').addEventListener('click', () => openPreviewWindow());
  document.getElementById('btnPreviewClose').addEventListener('click', closePreview);
  document.addEventListener('keydown', (event) => {
    if ((event.ctrlKey || event.metaKey) && event.shiftKey && !event.altKey && String(event.key).toLowerCase() === 'p') {
      event.preventDefault(); btnPreview?.click();
    }
  });

  function localPreviewLinks(text) {
    const found = [];
    for (const match of String(text ?? '').matchAll(PREVIEW_LINK_RE)) {
      const url = match[0].replace(/[.,;:!?]+$/, '');
      if (!found.includes(url)) found.push(url);
      if (found.length >= 3) break;
    }
    return found;
  }

  // Adds "Önizle" buttons under an agent reply for each loopback address in it.
  function decoratePreviewLinks(bubble, text) {
    bubble.querySelector(':scope > .preview-links')?.remove();
    const links = localPreviewLinks(text);
    if (!links.length) return;
    const row = document.createElement('div'); row.className = 'preview-links';
    for (const url of links) {
      const button = document.createElement('button');
      button.type = 'button'; button.className = 'control-btn preview-link-btn';
      button.textContent = 'Önizle · ' + url.replace(/^https?:\/\//i, '');
      button.title = url;
      button.addEventListener('click', () => openPreview(url));
      row.append(button);
    }
    bubble.append(row);
  }
  // Work panel tabs: preview, host-observed file changes and host checks for this conversation.
  // Only host evidence (metadata.host_evidence) is listed; agent text never adds a row.
  const workEvidence = new Map();
  const WORK_AGENT = {codex: 'Fides', claude: 'Fatum', antigravity: 'Eos', gemini: 'Eos'};
  function setWorkTab(tab) {
    previewPane.dataset.workTab = tab;
    previewPane.querySelectorAll('.work-tab').forEach(b => b.setAttribute('aria-selected', b.dataset.tab === tab ? 'true' : 'false'));
  }
  function workCheckLabel(ev, meta) {
    const status = ev?.source_validation?.status;
    const tests = ev?.agent_tests?.status;  // core.test_evidence.evidence_label is the Python twin
    if (meta?.outcome?.goal_verdict === 'VERIFIED') return ['ok', 'Hedef doğrulandı'];
    if (status === 'FAILED') return ['fail', 'Kontrol başarısız'];
    if (tests === 'FAILED') return ['fail', 'Test başarısız'];
    if (tests === 'PASSED') return ['ok', 'Testler geçti (ajan çalıştırdı)'];
    if (tests === 'RAN') return ['warn', 'Test çalıştı; sonucu ayırt edilemedi'];
    if (status === 'VERIFIED') return ['warn', 'Sözdizimi doğrulandı; test kanıtı yok'];
    return ['warn', 'Bağımsız kanıt yok'];
  }
  function renderWorkEvidence() {
    const changes = new Map();
    const checks = [];
    for (const item of workEvidence.values()) {
      for (const file of item.files) changes.set(file, item);
      if (item.check) checks.push(item);
    }
    const fill = (id, rows, build) => {
      const list = document.getElementById(id);
      if (!list) return;
      list.replaceChildren(...rows.map(build));
      list.closest('.work-list')?.classList.toggle('has-items', rows.length > 0);
    };
    fill('workChangesList', [...changes.entries()], ([file, item]) => {
      const li = document.createElement('li');
      const code = document.createElement('code'); code.textContent = file;
      const who = document.createElement('span'); who.className = 'work-who'; who.textContent = `${item.agent} · #${item.seq || '?'}`;
      li.append(code, who); return li;
    });
    fill('workChecksList', checks, (item) => {
      const li = document.createElement('li'); li.dataset.tone = item.check[0];
      const label = document.createElement('span'); label.className = 'work-check'; label.textContent = item.check[1];
      const who = document.createElement('span'); who.className = 'work-who'; who.textContent = `${item.agent} · #${item.seq || '?'} · ${item.files.length} dosya`;
      li.append(label, who); return li;
    });
    const setCount = (id, n) => { const el = document.getElementById(id); if (el) el.textContent = n ? String(n) : ''; };
    setCount('workChangesCount', changes.size);
    setCount('workChecksCount', checks.length);
  }
  let workEvidenceSeeded = false;
  function setWorkEvidence(messages, replaceAll) {
    if (replaceAll) { workEvidence.clear(); workEvidenceSeeded = false; }
    const before = new Set(workEvidence.keys());
    for (const m of messages || []) {
      const meta = (m && m.metadata) || {};
      const ev = meta.host_evidence;
      if (!m || !m.id || !ev || typeof ev !== 'object') continue;
      const files = Array.isArray(ev.files_changed) ? ev.files_changed.map(String) : [];
      const hasCheck = !!(ev.source_validation || meta.outcome?.goal_verdict);
      workEvidence.set(m.id, {files, seq: m.sequence || meta.sequence, agent: WORK_AGENT[String(m.sender || '').toLowerCase()] || 'SpeS',
                              check: hasCheck ? workCheckLabel(ev, meta) : null});
    }
    renderWorkEvidence();
    // A build that finished while SpeS is open shows its result in the panel by itself.
    const fresh = [...workEvidence.entries()].some(([id, item]) => !before.has(id) && item.files.length);
    if (workEvidenceSeeded && fresh && typeof showWorkResult === 'function') showWorkResult();
    else if (typeof refreshPanelFiles === 'function' && !workEvidenceSeeded) refreshPanelFiles();
    workEvidenceSeeded = true;
  }
  previewPane?.querySelectorAll('.work-tab').forEach(b => b.addEventListener('click', () => setWorkTab(b.dataset.tab)));

  // Agent limits: a small read-only indicator (core.agent_limits); refreshed every minute.
  const LIMIT_CHIPS = {codex: 'limitCodex', claude: 'limitClaude', antigravity: 'limitAgy'};
  function renderAgentLimits(data) {
    for (const [agent, id] of Object.entries(LIMIT_CHIPS)) {
      const chip = document.getElementById(id);
      if (!chip) continue;
      const entry = (data || {})[agent] || {};
      const values = [entry.five_hour, entry.week].filter(v => typeof v === 'number');
      const worst = values.length ? Math.max(...values) : null;
      chip.dataset.state = entry.state || 'unknown';
      chip.querySelector('.limit-value').textContent = worst === null ? '—' : `%${Math.round(worst)}`;
      chip.querySelector('.limit-meter b').style.width = worst === null ? '0' : `${Math.min(100, worst)}%`;
      const name = chip.querySelector('.limit-name').textContent;
      const reset = entry.resets_at ? new Date(entry.resets_at * 1000).toLocaleTimeString('tr-TR', {hour: '2-digit', minute: '2-digit'}) : '';
      chip.title = worst === null
        ? `${name}: ${entry.source === 'unavailable' ? 'bu CLI limit bilgisi vermiyor' : 'henüz ölçülmedi'}`
        : `${name}: 5 saatlik %${Math.round(entry.five_hour ?? 0)} · haftalık %${Math.round(entry.week ?? 0)}${reset ? ` · sıfırlanma ${reset}` : ''}`;
      chip.setAttribute('aria-label', chip.title);
    }
  }
  async function refreshAgentLimits() {
    try {
      const result = await window.pywebview.api.agent_limits();
      if (result && result.status === 'ok') renderAgentLimits(result.data);
    } catch (_) {}
  }
  if (typeof window !== 'undefined' && window.addEventListener) {
    window.addEventListener('pywebviewready', () => { refreshAgentLimits(); setInterval(refreshAgentLimits, 60000); });
  }

  // ── Work panel as a general side view (14 Nov): live page, files, attachments ──
  const workFilesList = document.getElementById('workFilesList');
  const workViewer = document.getElementById('workViewer');
  let panelFiles = {project: [], attachments: []};
  function viewerMessage(text) {
    const p = document.createElement('p'); p.className = 'work-empty-view'; p.textContent = text;
    workViewer.replaceChildren(p);
  }
  function showFileView(data, label, ctx) {
    const head = document.createElement('div'); head.className = 'viewer-head';
    head.textContent = label + (data.kind === 'text' && data.truncated ? ' (ilk 400 KB)' : '');
    if (data.kind === 'archive') {
      const entries = Array.isArray(data.entries) ? data.entries : [];
      if (!entries.length) { viewerMessage(`${label}: bu arşivde gösterilebilecek dosya yok.`); return; }
      const prefix = String(data.prefix || '');
      const nodes = [head];
      for (const entry of entries) {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'work-file';
        const shortName = prefix && String(entry.path || '').startsWith(prefix)
          ? String(entry.path).slice(prefix.length) : String(entry.path || '');
        b.textContent = shortName;
        b.title = String(entry.path || '');
        b.onclick = () => openPanelFile('attachment', entry.path, (ctx && ctx.batch) || '', shortName, ctx);
        nodes.push(b);
      }
      if (data.truncated) {
        const note = document.createElement('p'); note.className = 'work-empty-view';
        note.textContent = 'İlk 200 dosya listelendi.';
        nodes.push(note);
      }
      workViewer.replaceChildren(...nodes);
      return;
    }
    const headerNodes = [head];
    if (ctx && ctx.archivePath) {
      const back = document.createElement('button');
      back.type = 'button'; back.className = 'control-btn';
      back.textContent = '← Arşive dön';
      back.onclick = () => openPanelFile('attachment', ctx.archivePath, ctx.batch || '', ctx.archiveLabel || ctx.archivePath);
      headerNodes.push(back);
    }
    if (data.kind === 'image') {
      const img = document.createElement('img'); img.className = 'viewer-image'; img.alt = data.name;
      img.src = `data:${data.mime};base64,${data.data}`;
      workViewer.replaceChildren(...headerNodes, img);
    } else if (data.kind === 'text' && data.language === 'md') {
      const body = document.createElement('div'); body.className = 'viewer-markdown';
      appendMessageText(body, data.text);
      workViewer.replaceChildren(...headerNodes, body);
    } else if (data.kind === 'text') {
      const pre = document.createElement('pre'); pre.className = 'viewer-code'; pre.dataset.language = data.language || '';
      const lines = String(data.text).split('\n');
      pre.textContent = lines.map((line, i) => String(i + 1).padStart(4, ' ') + '  ' + line).join('\n');
      workViewer.replaceChildren(...headerNodes, pre);
    } else {
      viewerMessage(`${data.name}: bu dosya türü panelde gösterilemiyor (${Math.round((data.size || 0) / 1024)} KB).`);
    }
  }
  let panelOpenSeq = 0;
  async function openPanelFile(scope, path, batch, label, archiveCtx) {
    showPreviewPane(true); setWorkTab('files');
    const convId = currentConvId || '';
    const openSeq = ++panelOpenSeq;
    const isStale = () => openSeq !== panelOpenSeq || (currentConvId || '') !== convId;
    if (scope === 'project' && /\.html?$/i.test(path)) {   // pages are shown live
      try {
        const result = await window.pywebview.api.panel_result(convId);
        if (isStale()) return;
        const base = (result && result.status === 'ok' && result.data)
          ? (result.data.preview_base || (result.data.open && result.data.open.kind === 'web'
            ? new URL('/', result.data.open.url).href : ''))
          : '';
        if (base) {
          setWorkTab('preview');
          openPreview(base + encodeUrlPath(path));
          return;
        }
      } catch (_) {
        if (isStale()) return;
      }
    }
    try {
      const result = await window.pywebview.api.panel_read(convId, scope, path, batch || '');
      if (isStale()) return;
      if (!result || result.status !== 'ok') { viewerMessage(String((result && result.data) || 'Dosya açılamadı')); return; }
      const nextCtx = result.data && result.data.kind === 'archive'
        ? { batch: batch || '', archivePath: path, archiveLabel: label }
        : archiveCtx || null;
      showFileView(result.data, label, nextCtx);
    } catch (err) {
      if (isStale()) return;
      viewerMessage(String((err && err.message) || 'Dosya açılamadı'));
    }
  }
  function renderPanelFiles(errorText) {
    if (!workFilesList) return;
    const rows = [];
    const group = (title) => { const h = document.createElement('div'); h.className = 'work-files-title'; h.textContent = title; return h; };
    if (panelFiles.project.length) rows.push(group(`Ekibin yazdıkları${panelFiles.project_name ? ' · ' + panelFiles.project_name : ''}`));
    for (const path of panelFiles.project) {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'work-file'; b.textContent = path;
      b.onclick = () => openPanelFile('project', path, '', path); rows.push(b);
    }
    if (panelFiles.attachments.length) rows.push(group('Gönderdiğin ekler'));
    for (const item of panelFiles.attachments) {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'work-file'; b.dataset.kind = item.kind || 'file';
      b.textContent = item.name || item.path;
      b.onclick = () => openPanelFile('attachment', item.path, item.batch, item.name || item.path); rows.push(b);
    }
    if (!rows.length) {
      const p = document.createElement('p'); p.className = 'work-empty-view';
      p.textContent = errorText || 'Bu sohbette henüz sonuç dosyası ya da ek yok.';
      rows.push(p);
    }
    workFilesList.replaceChildren(...rows);
    const count = document.getElementById('workFilesCount');
    if (count) count.textContent = (panelFiles.project.length + panelFiles.attachments.length) || '';
  }
  let panelConvId = null;
  let panelFilesReqSeq = 0;
  let panelWorkResultSeq = 0;
  function syncPanelConversation(convId) {
    if (panelConvId === convId) return false;
    // Another conversation: immediately clear stale file buttons, preview iframe, and in-flight opens (B1/B2/B3).
    panelConvId = convId;
    cancelPendingPanelOpens();
    clearPreviewFrame();
    panelFiles = {project: [], attachments: []};
    renderPanelFiles();
    viewerMessage('Ekibin yazdığı bir dosyayı ya da gönderdiğin bir eki seç.');
    return true;
  }
  async function refreshPanelFiles() {
    const convId = currentConvId || '';
    const reqSeq = ++panelFilesReqSeq;
    syncPanelConversation(convId);
    try {
      const result = await window.pywebview.api.panel_result(convId);
      if (reqSeq !== panelFilesReqSeq || (currentConvId || '') !== convId) return null;
      if (result && result.status === 'ok') { panelFiles = result.data; renderPanelFiles(); return result.data; }
      panelFiles = {project: [], attachments: []};
      renderPanelFiles('Dosya listesi okunamadı: ' + String((result && result.data) || 'bilinmeyen hata'));
    } catch (err) {
      if (reqSeq !== panelFilesReqSeq || (currentConvId || '') !== convId) return null;
      panelFiles = {project: [], attachments: []};
      renderPanelFiles('Dosya listesi okunamadı: ' + String((err && err.message) || 'bağlantı hatası'));
    }
    return null;
  }
  // After a build: open the result by itself (a page live, otherwise the best file).
  async function showWorkResult() {
    const convId = currentConvId || '';
    syncPanelConversation(convId);
    const resSeq = ++panelWorkResultSeq;
    const data = await refreshPanelFiles();
    if (resSeq !== panelWorkResultSeq || (currentConvId || '') !== convId) return false;
    if (!data || !data.open) return false;
    showPreviewPane(true);
    if (data.open.kind === 'web') { setWorkTab('preview'); openPreview(data.open.url); }
    else openPanelFile(data.open.scope, data.open.path, '', data.open.path);
    return true;
  }
  window.spesShowResult = showWorkResult;
  window.spesOpenAttachment = (batch, item) => openPanelFile('attachment', item.path, batch, item.name || item.path);
  previewPane?.querySelectorAll('.device-btn').forEach(button => button.addEventListener('click', () => {
    previewPane.dataset.device = button.dataset.device;
    previewPane.querySelectorAll('.device-btn').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
  }));
  window.QuartzPreview = Object.freeze({ open: openPreview, openWindow: openPreviewWindow, decorate: decoratePreviewLinks, links: localPreviewLinks });
"""
