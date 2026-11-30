"""SpeS setup JavaScript fragment; composed in the shared application scope."""

JAVASCRIPT = r"""
  const chatEl      = document.getElementById('chat');
  const inputEl     = document.getElementById('msgInput');
  const sendBtn     = document.getElementById('btnSend');
  const micBtn      = document.getElementById('btnMic');
  const wakeBtn     = document.getElementById('btnWake');
  const ttsBtn      = document.getElementById('btnTts');
  const thinkingRow = document.getElementById('thinkingRow');
  const orbCore     = document.getElementById('orbCore');
  const statusPill  = document.getElementById('statusPill');
  const statusText  = document.getElementById('statusText');
  const clockEl     = document.getElementById('clock');
  const logBox      = document.getElementById('logBox');
  const safeBtn     = document.getElementById('btnSafe');
  const cancelBtn   = document.getElementById('btnCancel');
  const thinkingText= document.getElementById('thinkingText');
  const taskList     = document.getElementById('taskList');
  const operationStatus = document.getElementById('operationStatus');
  const providerStatus = document.getElementById('providerStatus');
  const providerProbeBtn = document.getElementById('btnProviderProbe');
  const learnOperationBtn = document.getElementById('btnLearnOperation');
  const finishOperationBtn = document.getElementById('btnFinishOperation');
  const signatureIntro = document.getElementById('signatureIntro');
  const apiSetup = document.getElementById('apiSetup');
  const apiKey = document.getElementById('apiKey');
  const apiSubmit = document.getElementById('apiSubmit');
  const apiError = document.getElementById('apiError');
  const agentOverlay = document.getElementById('agentOverlay');
  const agentProject = document.getElementById('agentProject');
  const agentPrompt = document.getElementById('agentPrompt');
  const agentWrite = document.getElementById('agentWrite');
  const agentProvider = document.getElementById('agentProvider');
  const agentError = document.getElementById('agentError');
  const mainAgentSelect = document.getElementById('mainAgentSelect');
  const chatConvTitle = document.getElementById('chatConvTitle');
  const chatProjectTag = document.getElementById('chatProjectTag');
  const mainProjectSelect = document.getElementById('mainProjectSelect');
  const btnAddProject = document.getElementById('btnAddProject');
  const writerBadge = document.getElementById('writerBadge');
  const btnNewChat = document.getElementById('btnNewChat');
  let currentConvId = null;
  let chatPollInterval = null;
  let activeBotBubble = null;
  let antigravitySafetyWarning = '';
  let antigravityWarningAccepted = false;

  let agentPollToken = 0;
  const modalReturnFocus = new Map();

  function openModalOverlay(el, initialFocusId = '') {
    if (!el) return;
    if (!el.classList.contains('show')) {
      modalReturnFocus.set(el.id, document.activeElement);
      el.classList.add('show');
    }
    const preferred = initialFocusId ? document.getElementById(initialFocusId) : null;
    const target = (preferred && !preferred.disabled) ? preferred : el.querySelector('button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled])');
    if (target && typeof target.focus === 'function') target.focus();
  }

  function closeModalOverlay(el, restoreFocus = true) {
    if (!el || !el.classList.contains('show')) return;
    el.classList.remove('show');
    const prev = modalReturnFocus.get(el.id);
    modalReturnFocus.delete(el.id);
    if (restoreFocus && prev && typeof prev.focus === 'function' && prev.isConnected !== false) {
      prev.focus();
    }
  }

  function updateAntigravitySafety(status) {
    antigravitySafetyWarning = String(status?.safety_warning || '');
    for (const [agent, label] of [['antigravity', 'Antigravity'], ['collaboration', 'Birlikte']]) {
      const button = document.querySelector(`.agent-seg-btn[data-agent="${agent}"]`);
      if (!button) continue;
      button.textContent = label + (antigravitySafetyWarning ? ' ⚠' : '');
      button.title = antigravitySafetyWarning;
    }
  }

  async function confirmAntigravitySafety() {
    if (!antigravitySafetyWarning || antigravityWarningAccepted) return true;
    const accepted = await requestUiConfirm(
      'ANTIGRAVITY WINDOWS UYARISI\n\n' + antigravitySafetyWarning +
      '\n\nBu oturumda inceleme görevlerine devam etmek istiyor musun?',
      {title: 'Antigravity güvenlik uyarısı', confirmLabel: 'Devam et'}
    );
    if (accepted) antigravityWarningAccepted = true;
    return accepted;
  }


  async function checkApiSetup() {
    try {
      const response = await window.pywebview.api.onboarding_status();
      if (response.status !== 'ok') return;
      renderCliStatus(response.data);
      if (response.data.needs_setup) openModalOverlay(document.getElementById('cliSetup'), 'cliProvider');
    } catch (_) {}
  }

  let cliPollTimer = null;
  let autoContinueAsked = false;
  let autoContinueError = '';
  let cliState = null;
  function renderCliStatus(data) {
    cliState = data;
    const providers = data.providers || {};
    document.getElementById('cliProviderState').textContent = ['codex','gemini','claude'].filter(p => p !== 'claude' || providers.claude).map(p => {
      const state = providers[p] || {};
      const label = state.ready ? 'Bağlı' : !state.installed ? 'CLI kurulacak' : state.configured ? 'Bağlantı doğrulanmalı' : 'Hesap bağlantısı bekleniyor';
      const name = p === 'codex' ? 'Codex' : p === 'claude' ? 'Claude Code CLI' : state.backend === 'agy' ? 'Gemini · Antigravity CLI' : 'Gemini CLI';
      return `${name}: ${label}${state.auth_message ? '\n' + state.auth_message : ''}`;
    }).join('\n');
    document.getElementById('cliMessage').textContent = data.job?.message || '';
    // 27 Nov: SpeS sets up its own tools in the background; say what it is doing, in plain words.
    const auto = data.auto_setup || {};
    const hasAutoContinueErr = typeof autoContinueError !== 'undefined';
    if (auto.state && auto.state !== 'idle' && hasAutoContinueErr) autoContinueError = '';
    if (!data.job?.message && hasAutoContinueErr && autoContinueError) {
      document.getElementById('cliMessage').textContent = autoContinueError;
    }
    const autoLine = document.getElementById('autoSetupLine');
    const autoActions = document.getElementById('autoSetupActions');
    if (autoLine) {
      // Fides FS6: one clear choice with the download said first; nothing starts by itself.
      const text = auto.state === 'needs_choice'
        ? `Abonelikli hesaplarla (ChatGPT, Claude, Google) çalışmak için SpeS geliştirme araçlarını kendisi kurar: ${auto.download || 'birkaç yüz MB indirir'}. Yalnız ücretsiz sohbet için hiçbir şey indirilmez.`
        : auto.state === 'running'
        ? `SpeS araçlarını kuruyor${auto.current_label ? ': ' + auto.current_label : ''}… Bu birkaç dakika sürebilir; beklerken hesabınla giriş yapabilirsin.`
        : auto.state === 'stopping' ? 'Kurulum duruyor: şu an kurulan araç bitince başka bir şey indirilmeyecek.'
        : auto.state === 'stopped' ? 'Kurulum durduruldu. İstediğin zaman "Araçları hazırla" ile devam edebilirsin.'
        : auto.state === 'partial' ? 'Bazı araçlar kurulamadı; SpeS birkaç saat sonra yeniden dener ya da "Araçları hazırla" ile hemen yeniden deneyebilirsin.'
        : auto.state === 'done' ? 'Araçlar kuruldu. Şimdi hesabınla giriş yap.' : '';
      autoLine.textContent = text; autoLine.hidden = !text;
    }
    if (autoActions) {
      const choose = ['needs_choice', 'stopped', 'partial'].includes(auto.state) || (auto.state === 'idle' && hasAutoContinueErr && Boolean(autoContinueError));
      autoActions.hidden = !(choose || auto.state === 'running' || auto.state === 'stopping');
      document.getElementById('cliPrepare').hidden = !choose;
      document.getElementById('cliAutoStop').hidden = auto.state !== 'running';
    }
    // A choice made on an earlier start: SpeS finishes the missing tools by itself.
    if (auto.state === 'idle' && !autoContinueAsked) {
      autoContinueAsked = true;
      window.pywebview.api.onboarding_auto('continue').then((res) => {
        if (!res || res.status !== 'ok') {
          throw new Error(String((res && res.data) || 'Otomatik kurulum devam ettirilemedi'));
        }
        autoContinueError = '';
        return refreshCliStatus(false);
      }).catch((err) => {
        // Never auto-retry on periodic status redraws; retry only via the user's Prepare button (A4).
        const msg = 'Otomatik kurulum devam ettirilemedi: ' + String((err && err.message) || err || 'bağlantı hatası');
        autoContinueError = msg;
        document.getElementById('cliMessage').textContent = msg;
        if (autoActions) {
          autoActions.hidden = false;
          document.getElementById('cliPrepare').hidden = false;
        }
      });
    }
    const busy = data.job?.state === 'running';
    ['cliValidate','cliAccount','cliInstall'].forEach(id => document.getElementById(id).disabled = busy);
    document.getElementById('cliContinue').disabled = !Object.values(providers).some(p=>p.ready);
    document.querySelectorAll('.agent-seg-btn[data-agent]').forEach(button => {
      const agent = button.dataset.agent;
      const ready = ['codex','antigravity','claude','collaboration'].includes(agent) && (agent === 'collaboration' ? providers.codex?.ready && providers.gemini?.ready : providers[agent === 'antigravity' ? 'gemini' : agent]?.ready);
      button.disabled = !ready;
      button.setAttribute('aria-disabled', ready ? 'false' : 'true');
      button.title = ready ? '' : 'Hesaplar ve CLI kurulumu bölümünden bu ajanı bağlayabilirsiniz';
    });
    renderAgentConnections(providers);
    clearTimeout(cliPollTimer);
    if ((busy || ['running','stopping'].includes(auto.state) || Object.values(providers).some(p=>p.login_pending)) && document.getElementById('cliSetup').classList.contains('show')) cliPollTimer = setTimeout(()=>refreshCliStatus(false), 1500);
  }
  // Sidebar connection list. Readiness comes from authenticated backend checks.
  let agentConnectionView = {providers: null, active: ''};
  function renderAgentConnections(providers, activeAgent) {
    if (providers !== undefined) agentConnectionView.providers = providers;
    if (activeAgent !== undefined) agentConnectionView.active = activeAgent;
    const box = document.getElementById('agentConnections');
    if (!box) return;
    const known = agentConnectionView.providers;
    const describe = state => {
      if (!known) return ['unknown', 'Kontrol ediliyor'];
      if (!state) return ['missing', 'Bağlı değil'];
      if (state.checking && !state.ready) return ['unknown', 'Kontrol ediliyor'];
      if (state.ready) return ['ready', 'Bağlı'];
      if (state.login_pending) return ['pending', 'Giriş bekleniyor'];
      if (!state.installed) return ['missing', 'CLI kurulmamış'];
      return ['pending', state.configured ? 'Bağlantı doğrulanmalı' : 'Hesap bağlantısı bekleniyor'];
    };
    const active = agentConnectionView.active;
    // Persona names in the team's order, as everywhere else in SpeS (24 Nov).
    const rows = [
      // Shown once the backend reports Claude (older payloads keep two rows).
      ...(known?.claude ? [['claude', 'Fatum · Claude', describe(known.claude), active === 'claude' || active === 'collaboration']] : []),
      ['codex', 'Fides · Codex', describe(known?.codex), active === 'codex' || active === 'collaboration'],
      ['antigravity', 'Eos · Antigravity', describe(known?.gemini), active === 'antigravity' || active === 'collaboration'],
    ];
    box.replaceChildren();
    for (const [id, name, [state, text], current] of rows) {
      const row = document.createElement('div');
      row.className = 'agent-conn'; row.setAttribute('role', 'listitem');
      row.dataset.agentId = id; row.dataset.state = state;
      row.setAttribute('aria-current', current ? 'true' : 'false');
      const dot = document.createElement('span'); dot.className = 'conn-dot'; dot.setAttribute('aria-hidden', 'true');
      const label = document.createElement('span'); label.className = 'conn-name'; label.textContent = name;
      const detail = document.createElement('span'); detail.className = 'conn-state'; detail.textContent = text;
      row.append(dot, label, detail);
      box.append(row);
    }
  }
  async function refreshCliStatus(force=true) {
    try {
      const response = await window.pywebview.api.onboarding_status(force);
      if (response.status !== 'ok') throw Error(response.data);
      renderCliStatus(response.data);
    } catch (e) { document.getElementById('cliMessage').textContent = String(e.message || e); }
  }
  async function beginCli(operation) {
    const input = document.getElementById('cliKey');
    const key = operation === 'key' ? input.value.trim() : '';
    input.value = '';
    try {
      const response = await window.pywebview.api.onboarding_begin(operation, document.getElementById('cliProvider').value, key);
      if (response.status !== 'ok') throw Error(response.data);
      await refreshCliStatus(false);
    } catch (e) { document.getElementById('cliMessage').textContent = String(e.message || e); }
  }
  document.getElementById('cliAccount').onclick = ()=>beginCli(document.getElementById('cliProvider').value === 'gemini' ? 'account_agy' : 'account');
  document.getElementById('cliValidate').onclick = ()=>beginCli('key');
  document.getElementById('cliInstall').onclick = ()=>beginCli(document.getElementById('cliProvider').value === 'gemini' ? 'install_agy' : 'install');
  document.getElementById('cliCheck').onclick = ()=>refreshCliStatus(true);
  document.getElementById('btnCliConnections').onclick = async()=>{ openModalOverlay(document.getElementById('cliSetup'), 'cliProvider'); await refreshCliStatus(true); };
  document.getElementById('cliLater').onclick = ()=>{ clearTimeout(cliPollTimer); closeModalOverlay(document.getElementById('cliSetup')); };
  function setAutoActionNote(text) {
    const actions = document.getElementById('autoSetupActions');
    if (!actions) return;
    let note = document.getElementById('cliAutoNote');
    if (!note) {
      note = document.createElement('span');
      note.id = 'cliAutoNote';
      note.className = 'security-note';
      actions.appendChild(note);
    }
    note.textContent = text || '';
    note.hidden = !text;
  }
  async function runAutoSetupAction(button, action, failLabel) {
    if (button) button.disabled = true;
    setAutoActionNote('');
    let errText = '';
    try {
      const res = await window.pywebview.api.onboarding_auto(action);
      if (!res || res.status !== 'ok') {
        errText = String((res && res.data) || failLabel);
      }
    } catch (err) {
      errText = String((err && err.message) || failLabel);
    } finally {
      if (button) button.disabled = false;
    }
    try { await refreshCliStatus(false); } catch (_) {}
    if (errText) {
      setAutoActionNote(errText);
      document.getElementById('cliMessage').textContent = errText;
    }
  }
  document.getElementById('cliPrepare').onclick = () => runAutoSetupAction(document.getElementById('cliPrepare'), 'prepare', 'Kurulum başlatılamadı');
  document.getElementById('cliAutoStop').onclick = () => runAutoSetupAction(document.getElementById('cliAutoStop'), 'stop', 'Kurulum durdurulamadı');
  // 27 Nov: no subscription? Talk for free with official free keys (Ücretsiz sohbet).
  document.getElementById('cliFree').onclick = async () => {
    const btn = document.getElementById('cliFree');
    btn.disabled = true;
    try {
      const res = await window.pywebview.api.onboarding_auto('free_only');
      if (!res || res.status !== 'ok') {
        throw new Error(String((res && res.data) || 'Ücretsiz sohbet tercihi kaydedilemedi'));
      }
      clearTimeout(cliPollTimer);
      closeModalOverlay(document.getElementById('cliSetup'));
      document.getElementById('btnFreeChatManage')?.click();
    } catch (err) {
      document.getElementById('cliMessage').textContent =
        String((err && err.message) || 'Ücretsiz sohbet tercihi kaydedilemedi') + ' — tekrar deneyebilirsiniz.';
    } finally {
      btn.disabled = false;
    }
  };
  function pickReadyAgent(providers) {
    if (providers?.gemini?.ready) return 'antigravity';
    if (providers?.codex?.ready) return 'codex';
    if (providers?.claude?.ready) return 'claude';
    return null;
  }
  document.getElementById('cliContinue').onclick = async () => {
    const btn = document.getElementById('cliContinue');
    btn.disabled = true;
    try {
      const result = await window.pywebview.api.onboarding_refresh();
      if (!result || result.status !== 'ok') {
        document.getElementById('cliMessage').textContent = String((result && result.data) || 'Durum yenilenemedi');
        return;
      }
      const providers = (result.data && result.data.providers) || cliState?.providers || {};
      const provider = pickReadyAgent(providers);
      if (!provider) {
        document.getElementById('cliMessage').textContent = 'Devam etmek için en az bir hazır ajan gerekli.';
        return;
      }
      if (currentConvId) {
        const setRes = await window.pywebview.api.chat_set_agent(currentConvId, provider);
        if (!setRes || setRes.status !== 'ok') {
          document.getElementById('cliMessage').textContent = String((setRes && setRes.data) || 'Ajan seçilemedi');
          return;
        }
      }
      closeModalOverlay(document.getElementById('cliSetup'));
      syncAgentUI(provider);
      await loadActiveConversation();
    } catch (err) {
      document.getElementById('cliMessage').textContent = String((err && err.message) || 'Devam edilemedi');
    } finally {
      btn.disabled = !Object.values(cliState?.providers || {}).some(p => p && p.ready);
    }
  };

  apiSubmit.addEventListener('click', async () => {
    const key = apiKey.value.trim();
    if (!key) { apiError.textContent = 'Lütfen API anahtarını gir.'; return; }
    apiSubmit.disabled = true;
    apiSubmit.textContent = 'DOĞRULANIYOR...';
    apiError.textContent = '';
    try {
      const result = await window.pywebview.api.configure_api(
        document.getElementById('apiProvider').value, key);
      apiKey.value = '';
      if (result.status !== 'ok') throw new Error(result.data || 'Anahtar doğrulanamadı');
      closeModalOverlay(apiSetup);
      appendMsg('bot', 'SPES', 'API bağlantısı doğrulandı. SpeS kullanıma hazır.');
    } catch (error) {
      apiError.textContent = 'Doğrulama başarısız: ' + String(error.message || error);
    } finally {
      apiSubmit.disabled = false;
      apiSubmit.textContent = 'DOĞRULA VE BAŞLAT';
    }
  });
  apiKey.addEventListener('keydown', event => {
    if (event.key === 'Enter') apiSubmit.click();
  });

"""
