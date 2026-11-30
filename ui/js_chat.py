"""SpeS chat JavaScript fragment; composed in the shared application scope."""

JAVASCRIPT = r"""  // ── Agent Chat & Model Selection Integration ────────────
  let conversationLoaded = false;
  let currentSpace = 'work';  // Sohbet ('chat') or Workspace ('work'); set from the active conversation
  const btnPanels = document.getElementById('btnPanels');
  const agyModelPill = document.getElementById('agyModelPill');
  const codexModelPill = document.getElementById('codexModelPill');
  const agyModelSelect = document.getElementById('agyModelSelect');
  const agyEffortSelect = document.getElementById('agyEffortSelect');
  const codexModelSelect = document.getElementById('codexModelSelect');
  const codexEffortSelect = document.getElementById('codexEffortSelect');
  const claudeModelPill = document.getElementById('claudeModelPill');
  const claudeModelSelect = document.getElementById('claudeModelSelect');
  const claudeEffortSelect = document.getElementById('claudeEffortSelect');
  const btnContinueCollab = document.getElementById('btnContinueCollab');

  if (btnPanels) {
    btnPanels.addEventListener('click', () => {
      const shown = document.body.classList.toggle('show-panels');
      btnPanels.classList.toggle('active', shown);
    });
  }

  function populateSelectOptions(selectEl, items, valueKey='id', labelKey='label') {
    if (!selectEl || !Array.isArray(items) || !items.length) return;
    if (document.activeElement === selectEl) return;
    if (!selectEl.__knownLabels) {
      selectEl.__knownLabels = new Map();
    }
    for (const opt of Array.from(selectEl.options || [])) {
      if (opt.value && opt.textContent && opt.textContent !== opt.value) {
        selectEl.__knownLabels.set(opt.value, opt.textContent);
      }
    }
    const prevValue = selectEl.value;
    const sig = items.map(it => typeof it === 'string' ? it : `${it[valueKey]}:${it[labelKey]}`).join('|');
    if (selectEl.dataset.optionsSig === sig) return;
    selectEl.dataset.optionsSig = sig;
    selectEl.innerHTML = '';
    for (const item of items) {
      const opt = document.createElement('option');
      if (typeof item === 'string') {
        opt.value = item;
        opt.textContent = selectEl.__knownLabels.get(item) || item;
      } else {
        const val = item[valueKey];
        const rawLabel = item[labelKey] || val;
        opt.value = val;
        if (rawLabel && rawLabel !== val) {
          selectEl.__knownLabels.set(val, rawLabel);
          opt.textContent = rawLabel;
        } else {
          opt.textContent = selectEl.__knownLabels.get(val) || rawLabel;
        }
        if (item.description) opt.title = item.description;
      }
      selectEl.appendChild(opt);
    }
    if (prevValue && Array.from(selectEl.options).some(o => o.value === prevValue)) {
      selectEl.value = prevValue;
    }
  }

  function syncModelCatalogAndSelection(modelsCatalog, convModels) {
    if (modelsCatalog) {
      if (modelsCatalog.antigravity) {
        populateSelectOptions(agyModelSelect, modelsCatalog.antigravity.models || []);
        populateSelectOptions(agyEffortSelect, modelsCatalog.antigravity.efforts || []);
      }
      if (modelsCatalog.codex) {
        populateSelectOptions(codexModelSelect, modelsCatalog.codex.models || []);
        populateSelectOptions(codexEffortSelect, modelsCatalog.codex.efforts || []);
      }
      if (modelsCatalog.claude) {
        populateSelectOptions(claudeModelSelect, modelsCatalog.claude.models || []);
        populateSelectOptions(claudeEffortSelect, modelsCatalog.claude.efforts || []);
      }
    }
    if (convModels) {
      if (convModels.antigravity) {
        if (agyModelSelect && document.activeElement !== agyModelSelect && convModels.antigravity.model) {
          if (!Array.from(agyModelSelect.options).some(o => o.value === convModels.antigravity.model)) {
            const extra = document.createElement('option');
            extra.value = convModels.antigravity.model;
            extra.textContent = (agyModelSelect.__knownLabels && agyModelSelect.__knownLabels.get(convModels.antigravity.model)) || convModels.antigravity.model;
            agyModelSelect.appendChild(extra);
          }
          agyModelSelect.value = convModels.antigravity.model;
        }
        if (agyEffortSelect && document.activeElement !== agyEffortSelect && convModels.antigravity.effort) {
          agyEffortSelect.value = convModels.antigravity.effort;
        }
      }
      if (convModels.codex) {
        if (codexModelSelect && document.activeElement !== codexModelSelect && convModels.codex.model) {
          if (!Array.from(codexModelSelect.options).some(o => o.value === convModels.codex.model)) {
            const extra = document.createElement('option');
            extra.value = convModels.codex.model;
            extra.textContent = (codexModelSelect.__knownLabels && codexModelSelect.__knownLabels.get(convModels.codex.model)) || convModels.codex.model;
            codexModelSelect.appendChild(extra);
          }
          codexModelSelect.value = convModels.codex.model;
        }
        if (codexEffortSelect && document.activeElement !== codexEffortSelect && convModels.codex.effort) {
          codexEffortSelect.value = convModels.codex.effort;
        }
      }
      if (convModels.claude) {
        if (claudeModelSelect && document.activeElement !== claudeModelSelect && convModels.claude.model
            && Array.from(claudeModelSelect.options).some(o => o.value === convModels.claude.model)) {
          claudeModelSelect.value = convModels.claude.model;
        }
        if (claudeEffortSelect && document.activeElement !== claudeEffortSelect && convModels.claude.effort) {
          claudeEffortSelect.value = convModels.claude.effort;
        }
      }
    }
  }

  async function saveAgentModelSelection(agent, changedFromModelSelect=false) {
    if (!currentConvId) return;
    let modelVal = '';
    let effortVal = '';
    if (agent === 'antigravity') {
      modelVal = agyModelSelect ? agyModelSelect.value : '';
      if (changedFromModelSelect && agyEffortSelect && modelVal) {
        for (const eff of ['low', 'medium', 'high', 'xhigh', 'max']) {
          if (modelVal.endsWith('-' + eff)) {
            agyEffortSelect.value = eff;
            break;
          }
        }
      }
      effortVal = agyEffortSelect ? agyEffortSelect.value : '';
    } else if (agent === 'codex') {
      modelVal = codexModelSelect ? codexModelSelect.value : '';
      effortVal = codexEffortSelect ? codexEffortSelect.value : '';
    } else if (agent === 'claude') {
      modelVal = claudeModelSelect ? claudeModelSelect.value : '';
      effortVal = claudeEffortSelect ? claudeEffortSelect.value : '';
    }
    try {
      await window.pywebview.api.chat_set_model(currentConvId, agent, modelVal, effortVal);
      logLine(`${agent.toUpperCase()} modeli güncellendi: ${modelVal} (${effortVal})`);
    } catch (e) {
      logLine(`Model kaydetme hatası: ${e}`);
    }
  }

  if (agyModelSelect) agyModelSelect.addEventListener('change', () => saveAgentModelSelection('antigravity', true));
  if (agyEffortSelect) agyEffortSelect.addEventListener('change', () => saveAgentModelSelection('antigravity', false));
  if (codexModelSelect) codexModelSelect.addEventListener('change', () => saveAgentModelSelection('codex', true));
  if (codexEffortSelect) codexEffortSelect.addEventListener('change', () => saveAgentModelSelection('codex', false));
  if (claudeModelSelect) claudeModelSelect.addEventListener('change', () => saveAgentModelSelection('claude', true));
  if (claudeEffortSelect) claudeEffortSelect.addEventListener('change', () => saveAgentModelSelection('claude', false));

  function syncAgentUI(agent) {
    if (!agent) return;
    // Old Notion conversations stay readable; the next turn uses a supported agent.
    if (!['codex', 'antigravity', 'claude', 'collaboration'].includes(agent)) agent = 'codex';
    if (mainAgentSelect) mainAgentSelect.value = agent;
    document.querySelectorAll('.agent-seg-btn[data-agent]').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.agent === agent);
    });
    const isCollab = agent === 'collaboration';
    if (agyModelPill) {
      agyModelPill.classList.toggle('active-agy', agent === 'antigravity' || isCollab);
    }
    if (codexModelPill) {
      codexModelPill.classList.toggle('active-codex', agent === 'codex' || isCollab);
    }
    if (claudeModelPill) {
      claudeModelPill.classList.toggle('active-claude', agent === 'claude');
    }
    if (btnContinueCollab) {
      // "1 tur daha" extends the classic pair debate; the team turn completes itself.
      const claudeSeg = document.querySelector('.agent-seg-btn[data-agent="claude"]');
      const teamMode = !!claudeSeg && !claudeSeg.disabled;
      btnContinueCollab.style.display = isCollab && !teamMode ? 'inline-flex' : 'none';
    }
    renderAgentConnections(undefined, agent);
  }

  document.querySelectorAll('.agent-seg-btn[data-agent]').forEach(btn => {
    btn.addEventListener('click', async () => {
      const agent = btn.dataset.agent;
      syncAgentUI(agent);
      if (currentConvId) {
        await window.pywebview.api.chat_set_agent(currentConvId, agent);
      }
      logLine('Aktif ajan değiştirildi: ' + agent.toUpperCase());
    });
  });

  // Crew band: the lanes mirror the agent picker (kept in the DOM, hidden) and
  // show what each agent is doing. Live text comes from chat_poll agent_progress
  // and the desktop task status: memory only, never evidence.
  const crewEl = document.getElementById('crew');
  const CREW_LANES = {
    codex: {col: 'laneColCodex', card: 'laneCodex', state: 'laneCodexState', trail: 'laneCodexTrail', status: 'laneCodexStatus'},
    antigravity: {col: 'laneColAgy', card: 'laneAgy', state: 'laneAgyState', trail: 'laneAgyTrail', status: 'laneAgyStatus'},
    claude: {col: 'laneColClaude', card: 'laneClaude', state: 'laneClaudeState', trail: 'laneClaudeTrail', status: 'laneClaudeStatus'},
  };
  // Birlikte members of the current conversation; passive agents sit the team turn out (21 Nov).
  const TEAM_ORDER = ['claude', 'codex', 'antigravity'];
  let convTeam = TEAM_ORDER.slice();
  function syncTeamMembers(passive) {
    const off = new Set(Array.isArray(passive) ? passive : []);
    convTeam = TEAM_ORDER.filter(a => !off.has(a));
    if (!convTeam.length) convTeam = TEAM_ORDER.slice();
    if (typeof renderCrew === 'function') renderCrew();
  }
  // Headless test documents have no querySelectorAll; the real page always does.
  (typeof document.querySelectorAll === 'function' ? Array.from(document.querySelectorAll('.team-toggle')) : []).forEach(btn => btn.addEventListener('click', async () => {
    const agent = btn.dataset.teamAgent;
    const active = !convTeam.includes(agent);
    if (!currentConvId || btn.disabled) return;
    btn.disabled = true;
    try {
      const res = await window.pywebview.api.chat_set_team_member(currentConvId, agent, active);
      if (res && res.status === 'ok' && res.data && Array.isArray(res.data.team)) {
        convTeam = TEAM_ORDER.filter(a => res.data.team.includes(a));
        logLine(`${CREW_NAMES[agent] || agent} ${active ? 'ekibe döndü' : 'pasif yapıldı'}.`);
      } else {
        logLine(`Ekip güncellenemedi: ${(res && res.data) || 'bilinmeyen hata'}`);
      }
    } catch (e) {
      logLine(`Ekip güncellenemedi: ${e}`);
    } finally {
      btn.disabled = false;
      renderCrew();
    }
  }));
  const CREW_NAMES = {claude: 'Fatum', codex: 'Fides', antigravity: 'Eos'};
  let crewProgress = {};
  let crewTrail = {};  // Last run's steps per agent; kept after the run so the column is not blank.
  let crewDesktop = null;
  let crewResult = {};  // Latest host outcome badge per agent in this conversation (from message metadata).
  const CREW_TOOL_LABELS = {desktop_observe: 'Ekranı okudu', desktop_act: 'Girdi verdi', desktop_focus: 'Pencereye odaklandı',
    desktop_switch: 'Pencere değiştirdi', desktop_launch: 'Uygulama başlattı', jarvis_open_app: 'Uygulama açtı',
    jarvis_input: 'Klavye/fare girdisi', jarvis_system_info: 'Sistem bilgisi okudu', jarvis_media_web: 'Medya/web işlemi'};
  function crewEvidenceBadge(verification) {
    const status = String(verification?.status || 'NOT VERIFIED');
    if (status === 'OBSERVED UI CRITERION VERIFIED') return ['ok', 'Ekranda doğrulandı'];
    if (status === 'VERIFIED') return ['ok', 'Doğrulandı'];
    if (status === 'LIVE OBSERVED') return ['warn', 'Gözlendi, doğrulanmadı'];
    return ['warn', 'Doğrulanmadı'];
  }
  function crewStatusRows(agent) {
    const job = crewDesktop && crewDesktop.operator === agent ? crewDesktop.job : null;
    if (job) {
      const rows = [['Görev', String(job.scope || '').trim().slice(0, 90) || 'Masaüstü görevi']];
      const tool = job.last_step?.tool;
      if (tool) rows.push(['Son adım', CREW_TOOL_LABELS[tool] || String(tool)]);
      rows.push(['Kanıt', crewEvidenceBadge(job.verification)]);
      if (job.error) rows.push(['Hata', String(job.error).slice(0, 140)]);
      return rows;
    }
    const last = crewResult[agent];
    return last ? [['Son sonuç', [last.tone, last.label], last.note]] : [];
  }
  function renderLaneStatus(agent, lane) {
    const box = document.getElementById(lane.status);
    if (!box) return;
    const rows = crewStatusRows(agent);
    const key = JSON.stringify(rows);
    if (box.dataset.key === key) return;
    box.dataset.key = key;
    box.replaceChildren(...rows.map(([name, value, note]) => {
      const row = document.createElement('div'); row.className = 'lane-status-row';
      const term = document.createElement('dt'); term.textContent = name;
      const desc = document.createElement('dd');
      if (Array.isArray(value)) {
        const badge = document.createElement('span'); badge.className = 'msg-badge'; badge.dataset.tone = value[0];
        const icon = document.createElement('i'); icon.className = 'msg-badge-icon'; icon.setAttribute('aria-hidden', 'true');
        const word = document.createElement('span'); word.textContent = value[1];
        badge.append(icon, word); desc.append(badge);
        if (note) badge.title = note;
      } else {
        desc.textContent = value;
      }
      row.append(term, desc);
      return row;
    }));
    box.hidden = rows.length === 0;
    box.closest?.('.lane-col')?.classList.toggle('has-status', rows.length > 0);
  }
  function setCrewResults(messages, replaceAll) {
    // Claim the conversation first so renderCrew does not wipe what this call stores.
    if (crewTrailConversation !== currentConvId) { crewTrail = {}; crewResult = {}; crewTrailConversation = currentConvId; }
    if (replaceAll) crewResult = {};
    for (const m of messages || []) {
      if (!m || m.role === 'user' || typeof agentMessageView !== 'function') continue;
      let agent = String(m.sender || '').toLowerCase();
      if (agent === 'gemini') agent = 'antigravity';
      if (!CREW_LANES[agent]) continue;
      const view = agentMessageView(m.content, m, 'short');
      const at = Number(m.timestamp || 0);
      if (view.label && (!crewResult[agent] || at >= crewResult[agent].at))
        crewResult[agent] = {tone: view.tone, label: view.label, note: view.state, at};
    }
    renderCrew();
  }
  const crewSeg = agent => document.querySelector(`.agent-seg-btn[data-agent="${agent}"]`);
  function renderCrewTrail(lane, steps, live) {
    const list = document.getElementById(lane.trail);
    if (!list) return;
    const key = JSON.stringify([steps, live]);
    if (list.dataset.key === key) return;
    list.dataset.key = key;
    list.replaceChildren(...steps.map((step, index) => {
      const item = document.createElement('li');
      item.textContent = step;
      if (live && index === steps.length - 1) item.className = 'now';
      return item;
    }));
    list.closest('.lane-col')?.classList.toggle('has-trail', steps.length > 0);
  }
  function crewLaneView(agent, unavailable, control) {
    const live = crewProgress[agent];
    const desk = crewDesktop;
    let state = 'idle', prefix = '', text = unavailable ? 'Bağlı değil' : 'Hazır';
    if (desk && desk.operator === agent) { state = control ? 'keyboard' : 'working'; prefix = control ? 'Klavyede' : 'Görevde'; text = prefix; }
    else if (desk && desk.observer === agent) { state = 'review'; prefix = 'İnceliyor'; text = prefix; }
    // Fatum orchestrates desktop tasks: it divides the work and gives the verdict (14 Nov).
    else if (desk && desk.orchestrator === agent) { state = 'working'; prefix = 'Yönetiyor'; text = prefix; }
    if (live && live.status === 'running') {
      if (state === 'idle') state = 'working';
      const activity = live.activity || 'Çalışıyor';
      text = prefix ? `${prefix} · ${activity}` : activity;
    }
    return {state, text: text.slice(0, 140)};
  }
  let crewTrailConversation = null;
  function renderCrew() {
    if (!crewEl) return;
    // Steps belong to the conversation they came from (live exam 8 Nov: a code
    // task's steps stayed in the columns of the next, unrelated conversation).
    if (crewTrailConversation !== currentConvId) { crewTrail = {}; crewResult = {}; crewTrailConversation = currentConvId; }
    const focus = ['codex', 'antigravity', 'claude', 'collaboration'].find(a => crewSeg(a)?.classList.contains('active')) || 'antigravity';
    const control = document.body.classList.contains('screen-control-active');
    const flow = [];
    for (const [agent, lane] of Object.entries(CREW_LANES)) {
      const card = document.getElementById(lane.card);
      if (!card) continue;
      const unavailable = !!crewSeg(agent)?.disabled;
      const view = crewLaneView(agent, unavailable, control);
      card.disabled = unavailable;
      card.setAttribute('aria-pressed', focus === agent ? 'true' : 'false');
      // Birlikte is Codex + Antigravity; Claude joins only when selected on its own.
      // Birlikte is the team: Fatum leads when Claude is connected, else the Codex + Antigravity pair.
      const inTeam = convTeam.includes(agent);
      card.dataset.included = focus === agent || (focus === 'collaboration' && inTeam && (agent !== 'claude' || !unavailable)) ? 'true' : 'false';
      const teamBtn = document.querySelector(`.team-toggle[data-team-agent="${agent}"]`);
      if (teamBtn) {
        teamBtn.setAttribute('aria-pressed', inTeam ? 'true' : 'false');
        teamBtn.textContent = inTeam ? 'Ekipte' : 'Pasif';
        const who = CREW_NAMES[agent] || agent;
        teamBtn.title = inTeam ? `Birlikte modunda ${who} ekipte; tıklayınca pasif olur`
          : `${who} pasif: Birlikte turlarına katılmaz; tıklayınca ekibe döner`;
      }
      card.dataset.state = view.state;
      if (view.state !== 'idle') flow.push(agent);
      const stateEl = document.getElementById(lane.state);
      if (stateEl && stateEl.textContent !== view.text) stateEl.textContent = view.text;
      const col = document.getElementById(lane.col);
      if (col) { col.dataset.state = view.state; col.dataset.included = card.dataset.included; col.dataset.team = inTeam ? 'on' : 'off'; }
      renderCrewTrail(lane, crewTrail[agent] || [], crewProgress[agent]?.status === 'running');
      renderLaneStatus(agent, lane);
    }
    const flowText = flow.join(' ');
    crewEl.dataset.focus = focus;
    crewEl.dataset.flow = flowText;
    crewEl.dataset.control = control ? 'true' : 'false';
    document.querySelector('.chat-stage')?.setAttribute('data-flow', flowText);
    const core = document.getElementById('crewCore');
    if (core) {
      core.setAttribute('aria-pressed', focus === 'collaboration' ? 'true' : 'false');
      core.disabled = !!crewSeg('collaboration')?.disabled;
    }
    const label = document.getElementById('crewCoreLabel');
    // Idle, the crystal names the selected mode (live exam 9 Nov: it said "Birlikte" while
    // only Antigravity was selected, and a two-agent exam ran with one agent).
    const idleText = focus === 'collaboration' ? 'Birlikte' : focus === 'codex' ? 'Yalnız Codex'
      : focus === 'claude' ? 'Yalnız Claude' : 'Yalnız Antigravity';
    const coreText = control ? 'Kontrolde' : flow.length === 2 ? 'İkisi çalışıyor' : flow.length ? 'Yönlendiriyor' : idleText;
    if (label && label.textContent !== coreText) label.textContent = coreText;
    // The label is upper-cased by CSS; in Turkish "Antigravity" would become "ANTİGRAVİTY".
    if (label) label.lang = coreText.includes('Antigravity') ? 'en' : 'tr';
    if (core) {
      const teamAgents = convTeam.filter(a => a !== 'claude' || !crewSeg('claude')?.disabled).map(a => CREW_NAMES[a]);
      const teamText = teamAgents.length > 1 ? teamAgents.slice(0, -1).join(', ') + ' ve ' + teamAgents[teamAgents.length - 1]
        : (teamAgents[0] || 'Fides ve Eos');
      const coreTitle = focus === 'collaboration' ? `Birlikte: ${teamText} planlayıp birlikte çalışıyor`
        : `Birlikte moduna geç: ${teamText} planlayıp birlikte çalışır`;
      if (core.getAttribute?.('title') !== coreTitle) core.setAttribute('title', coreTitle);
    }
  }
  function setCrewProgress(progress) {
    const next = {};
    for (const [agent, entry] of Object.entries(progress || {})) {
      if (!CREW_LANES[agent] || !entry || typeof entry !== 'object') continue;
      next[agent] = {status: String(entry.status || ''), activity: String(entry.activity || '')};
      const steps = (Array.isArray(entry.activity_trail) ? entry.activity_trail : [])
        .concat(entry.activity ? [entry.activity] : []).map(s => String(s).slice(0, 140))
        .filter((s, i, all) => s && s !== all[i - 1]);
      if (steps.length) crewTrail[agent] = steps.slice(-6);
    }
    crewProgress = next;
    renderCrew();
  }
  function setCrewDesktop(state) {
    const job = state && state.active ? state.job : null;
    const operator = job?.roles?.operator;
    if (!job || job.conversation_id !== currentConvId || !CREW_LANES[operator]) crewDesktop = null;
    else crewDesktop = {operator, observer: operator === 'codex' ? 'antigravity' : 'codex', orchestrator: job.orchestrator || null, job};
    renderCrew();
  }
  for (const id of ['laneCodex', 'laneAgy', 'laneClaude', 'crewCore']) {
    document.getElementById(id)?.addEventListener('click', event => {
      const button = crewSeg(event.currentTarget.dataset.agent);
      if (button && !button.disabled) button.click();
      renderCrew();
    });
  }
  const crewSegGroup = document.getElementById('agentSegGroup');
  if (crewSegGroup && typeof MutationObserver === 'function') {
    new MutationObserver(() => renderCrew()).observe(crewSegGroup, {subtree: true, attributes: true, attributeFilter: ['class', 'disabled']});
  }
  renderCrew();

  if (btnContinueCollab) {
    btnContinueCollab.addEventListener('click', async () => {
      if (thinking || !currentConvId) return;
      try {
        setThinking(true);
        thinkingText.textContent = 'Ajanlar tartışmayı 1 tur daha sürdürüyor...';
        const resp = await window.pywebview.api.chat_continue(currentConvId);
        if (resp.status !== 'ok') {
          setThinking(false);
          appendMsg('err', 'HATA', resp.data || 'Tartışma sürdürülemedi');
          return;
        }
        await pollAgentTurn();
        if (chatPollInterval) clearInterval(chatPollInterval);
        chatPollInterval = setInterval(pollAgentTurn, 120);
      } catch (e) {
        setThinking(false);
        logLine('Tartışma sürdürme hatası: ' + String(e));
      }
    });
  }

  let writerRecoveryKey = '';
  // Environment health card. The host decides ok/warn/blocked (Gemini's environment_health,
  // wired by Codex); this only shows it. Live exam 9 Nov: a Store Python alias and an
  // unconnected Squad broke tasks without telling the user why.
  const securityBanner = document.getElementById('securityBanner');
  const securityBannerTitle = document.getElementById('securityBannerTitle');
  const securityBannerOpen = document.getElementById('securityBannerOpen');
  let securityBannerKey = '';
  let securityBannerConvId = null;
  function renderSecurityBanner(data) {
    if (!securityBanner) return;
    const visible = Boolean(data && data.visible && data.conversation_id && data.conversation_id !== currentConvId);
    const title = String(data?.latest?.title || 'Yüksek güvenlik uyarısı');
    const count = Number(data?.count || 0);
    const key = JSON.stringify([visible, data?.conversation_id || '', count, title]);
    if (key === securityBannerKey) return;
    securityBannerKey = key;
    securityBannerConvId = visible ? data.conversation_id : null;
    securityBanner.hidden = !visible;
    if (visible && securityBannerTitle) {
      securityBannerTitle.textContent = `Güvenlik uyarısı (Yüksek): ${title}` + (count > 1 ? ` (+${count - 1})` : '');
    }
  }
  securityBannerOpen?.addEventListener('click', async () => {
    if (!securityBannerConvId || thinking || deletionPending) return;
    const result = await window.pywebview.api.chat_select(securityBannerConvId);
    if (result.status === 'ok') await loadActiveConversation();
  });

  // Faz 3: "Kaldığım yerden devam et" card — read-only summary until user clicks.
  const resumeCard = document.getElementById('resumeCard');
  const resumeCardScope = document.getElementById('resumeCardScope');
  const resumeCardGoal = document.getElementById('resumeCardGoal');
  const resumeCardMeta = document.getElementById('resumeCardMeta');
  const resumeCardNote = document.getElementById('resumeCardNote');
  const resumeCardPrimary = document.getElementById('resumeCardPrimary');
  const resumeCardOpenChat = document.getElementById('resumeCardOpenChat');
  const resumeCardOpenFolder = document.getElementById('resumeCardOpenFolder');
  const resumeCardDismiss = document.getElementById('resumeCardDismiss');
  let resumeCardState = null;
  let resumeCardDismissedId = '';
  let resumeCardActionSeq = 0;

  function setResumeCardNote(text) {
    if (!resumeCardNote) return;
    resumeCardNote.textContent = text || '';
    resumeCardNote.hidden = !text;
  }

  function renderResumeCard(card) {
    if (!resumeCard) return;
    const prevId = resumeCardState?.job_id || '';
    const nextId = card && card.job_id ? String(card.job_id) : '';
    if (!nextId || nextId === resumeCardDismissedId) {
      resumeCardState = null;
      resumeCard.hidden = true;
      return;
    }
    if (prevId && prevId !== nextId) {
      resumeCardActionSeq++;
      setResumeCardNote('');
    }
    resumeCardState = card;
    resumeCard.hidden = false;
    if (resumeCardScope) {
      const parts = [card.project_name, card.conversation_title].filter(Boolean);
      resumeCardScope.textContent = parts.join(' · ');
    }
    if (resumeCardGoal) resumeCardGoal.textContent = String(card.goal || '');
    if (resumeCardMeta) {
      const bits = [];
      if (card.last_verified_step?.title) {
        bits.push(`Son doğrulanan: ${card.last_verified_step.title} (${card.done_count || 0}/${card.total_count || 0})`);
      } else {
        bits.push(`İlerleme: ${card.done_count || 0}/${card.total_count || 0}`);
      }
      if (card.next_step?.title) bits.push(`Sıradaki: ${card.next_step.title}`);
      if (card.artifact) bits.push(`Ürün: ${card.artifact}`);
      resumeCardMeta.textContent = bits.join(' · ');
    }
    if (resumeCardPrimary) {
      resumeCardPrimary.hidden = !card.can_resume;
      resumeCardPrimary.textContent = card.next_safe_label || 'Kaldığı yerden devam et';
    }
    if (resumeCardOpenChat) resumeCardOpenChat.hidden = !card.conversation_id;
  }

  async function runResumeCardAction(button, fn, { refreshAfter = true } = {}) {
    if (!resumeCardState || !resumeCardState.job_id) return;
    const jobId = resumeCardState.job_id;
    const seq = ++resumeCardActionSeq;
    const isStale = () => seq !== resumeCardActionSeq || !resumeCardState || resumeCardState.job_id !== jobId;
    if (button) button.disabled = true;
    setResumeCardNote('');
    try {
      const res = await fn(resumeCardState);
      if (isStale()) return;
      if (!res || res.status !== 'ok') {
        const raw = res && (res.data || res.message);
        const isTransport = typeof isTransportError === 'function' && isTransportError(raw);
        if (isTransport && !refreshAfter) {
          setResumeCardNote('Yanıt alınamadı. İşlem sonucu doğrulanamadı.');
        } else {
          setResumeCardNote(isTransport ? 'Bağlantı kesildi; durum yeniden okunuyor…' : String(raw || 'İşlem tamamlanamadı.'));
        }
      }
    } catch (err) {
      if (isStale()) return;
      setResumeCardNote(refreshAfter ? 'Bağlantı kesildi; durum yeniden okunuyor…' : 'Yanıt alınamadı. İşlem sonucu doğrulanamadı.');
    } finally {
      if (button) button.disabled = false;
    }
    if (refreshAfter && !isStale() && typeof loadActiveConversation === 'function') {
      try { await loadActiveConversation(); } catch (_) {}
    }
  }

  resumeCardPrimary?.addEventListener('click', () => runResumeCardAction(
    resumeCardPrimary,
    (card) => window.pywebview.api.job_control(String(card.job_id), 'resume'),
    { refreshAfter: true },
  ));
  resumeCardOpenChat?.addEventListener('click', () => runResumeCardAction(
    resumeCardOpenChat,
    (card) => window.pywebview.api.chat_select(String(card.conversation_id)),
    { refreshAfter: true },
  ));
  resumeCardOpenFolder?.addEventListener('click', () => runResumeCardAction(
    resumeCardOpenFolder,
    (card) => window.pywebview.api.job_control(String(card.job_id), 'open_folder'),
    { refreshAfter: false },
  ));
  resumeCardDismiss?.addEventListener('click', () => {
    if (resumeCardState?.job_id) resumeCardDismissedId = resumeCardState.job_id;
    resumeCardActionSeq++;
    if (resumeCard) resumeCard.hidden = true;
  });

  const envHealth = document.getElementById('envHealth');
  const envHealthList = document.getElementById('envHealthList');
  const envHealthToggle = document.getElementById('envHealthToggle');
  const envHealthRecheck = document.getElementById('envHealthRecheck');
  let envHealthKey = '';
  function setEnvHealthOpen(open) {
    if (!envHealthList || !envHealthToggle) return;
    envHealthList.hidden = !open;
    envHealthToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    envHealthToggle.textContent = open ? 'Gizle' : 'Ayrıntılar';
  }
  function renderEnvironmentHealth(result) {
    if (!envHealth) return;
    // Codex's snapshot answers with a placeholder until the first real check lands
    // (diagnostics.age_seconds null). That is not a warning: keep the current view.
    // A failed load with no result yet says so instead of "kontrol ediliyor" forever.
    const diag = result?.diagnostics;
    if (diag && diag.age_seconds == null) {
      if (!diag.error) return;
      result = {status: 'warn', checks: [{id: 'environment_health', status: 'unknown',
        summary_tr: 'Ortam kontrolü yapılamadı.', fix_tr: "'Yeniden kontrol et' ile tekrar deneyin.",
        detail: String(diag.error)}]};
    }
    const checks = Array.isArray(result?.checks) ? result.checks : [];
    const problems = checks.filter(c => c && c.status && c.status !== 'ok');
    const status = result?.status === 'blocked' ? 'blocked' : problems.length ? 'warn' : 'ok';
    const key = JSON.stringify([status, problems.map(c => [c.id, c.status, c.summary_tr, c.fix_tr, c.detail])]);
    if (key === envHealthKey) return;
    envHealthKey = key;
    envHealth.dataset.status = status;
    envHealth.hidden = status === 'ok';
    if (status === 'ok') return;
    const blocked = problems.filter(c => c.status === 'blocked').length;
    document.getElementById('envHealthBadge').dataset.tone = status === 'blocked' ? 'fail' : 'warn';
    document.getElementById('envHealthTitle').textContent = status === 'blocked'
      ? `Görev başlatılamaz: ${blocked} engel${problems.length > blocked ? `, ${problems.length - blocked} uyarı` : ''}`
      : `Ortamda ${problems.length} uyarı var`;
    envHealthList.replaceChildren(...problems.map(c => {
      const item = document.createElement('li');
      item.dataset.status = String(c.status);
      const summary = document.createElement('strong');
      summary.textContent = String(c.summary_tr || c.id || 'Bilinmeyen kontrol');
      item.append(summary);
      if (c.fix_tr) {
        const fix = document.createElement('span');
        fix.className = 'env-health-fix';
        fix.textContent = String(c.fix_tr);
        item.append(fix);
      }
      if (c.detail) {
        const more = document.createElement('details');
        const label = document.createElement('summary');
        label.textContent = 'Teknik ayrıntılar';
        const text = document.createElement('code');
        text.textContent = String(c.detail);
        more.append(label, text);
        item.append(more);
      }
      return item;
    }));
    setEnvHealthOpen(status === 'blocked');  // a blocked task explains itself without a click
  }
  envHealthToggle?.addEventListener('click', () => setEnvHealthOpen(envHealthList.hidden));
  envHealthRecheck?.addEventListener('click', async () => {
    if (envHealthRecheck.disabled) return;
    envHealthRecheck.disabled = true;
    envHealthRecheck.textContent = 'Kontrol ediliyor…';
    try {
      const resp = await window.pywebview.api.environment_health(true);
      if (resp?.status === 'ok') renderEnvironmentHealth(resp.data);
      else logLine('Ortam kontrolü yapılamadı: ' + String(resp?.data || 'bilinmeyen hata'));
    } catch (error) {
      logLine('Ortam kontrolü yapılamadı: ' + String(error?.message || error));
    } finally {
      envHealthRecheck.disabled = false;
      envHealthRecheck.textContent = 'Yeniden kontrol et';
    }
  });

  function renderWriterRecovery(data) {
    data = data || {};
    const key = JSON.stringify(data); if (key === writerRecoveryKey) return;
    writerRecoveryKey = key;
    const panel = document.getElementById('writerRecoveryPanel');
    const body = document.getElementById('writerRecoveryBody');
    panel.hidden = !data.blocked; body.replaceChildren();
    if (data.error) { const text=document.createElement('p'); text.textContent='Yazıcı kaydı okunamıyor: '+data.error; body.append(text); }
    for (const claim of data.claims || []) {
      const row=document.createElement('div'); const label=document.createElement('p');
      label.textContent=`${claim.provider || 'Ajan'} · ${claim.project} · ${claim.stage}`;
      const inspect=document.createElement('button'); inspect.className='control-btn'; inspect.textContent='Süreç durumunu incele';
      const details=document.createElement('pre'); details.style.whiteSpace='pre-wrap';
      const confirmation=document.createElement('label'); const check=document.createElement('input'); check.type='checkbox';
      confirmation.append(check,document.createTextNode('Harici süreçleri ve dosya durumunu kontrol ettim.'));
      const ack=document.createElement('button'); ack.className='control-btn'; ack.textContent='İncelemeyi onayla; engeli kaldır'; ack.disabled=true;
      let inspected=false; check.onchange=()=>{ ack.disabled=!inspected || !check.checked; };
      inspect.onclick=async()=>{
        const result=await window.pywebview.api.writer_recovery_inspect(claim.id);
        details.textContent=JSON.stringify(result.data,null,2); inspected=result.status==='ok';
        ack.disabled=!inspected || !check.checked;
      };
      ack.onclick=async()=>{
        if (!inspected || !check.checked) return;
        const confirmed = await requestUiConfirm(
          'Eski görev yeniden çalıştırılmayacak; izin verilmeyecek. Harici etkinliği kontrol ettiyseniz yalnız engel kaydını kaldırın.',
          {title: 'Yazıcı engelini kaldır', confirmLabel: 'Engeli kaldır'}
        );
        if (!confirmed) return;
        const result=await window.pywebview.api.writer_recovery_acknowledge(claim.id,true,true);
        if (result.status!=='ok') { details.textContent=String(result.data); return; }
        await loadActiveConversation();
      };
      row.append(label,inspect,details,confirmation,ack); body.append(row);
    }
  }

  function agentProgressText(progress) {
    const names={codex:'Codex',antigravity:'Antigravity'};
    const states={running:'çalışıyor',completed:'tamamlandı',failed:'başarısız',cancelling:'durduruluyor',cancelled:'durduruldu'};
    return Object.entries(progress || {}).filter(([key])=>key in names)
      .map(([key,value])=>`${names[key]}: ${states[value.status] || 'hazırlanıyor'}${value.status==='running' && (value.activity || value.step) ? ' — '+(value.activity || value.step) : ''}`).join(' | ');
  }

  async function loadActiveConversation() {
    try {
      const resp = await window.pywebview.api.chat_status();
      if (resp.status !== 'ok') return false;
      const data = resp.data;
      renderWriterRecovery(data.writer_recovery);
      if ('environment_health' in data) renderEnvironmentHealth(data.environment_health);
      if ('repair_plan' in data) renderRepairPlanChip(data.repair_plan, data.active_conversation?.id);
      document.getElementById('responseDetail').value = data.preferences?.response_detail || 'short';
      savedResponseDetail = document.getElementById('responseDetail').value;
      updateAntigravitySafety(data.agents?.antigravity);
      if (data.squad) updateSquadBadge(data.squad, data.active_conversation?.id);
      const conv = data.active_conversation;
      const projects = Array.isArray(data.projects) ? data.projects : [];
      mainProjectSelect.replaceChildren();
      for (const project of projects) {
        const option = document.createElement('option');
        option.value = project.id;
        option.textContent = project.name;
        option.title = project.path;
        mainProjectSelect.append(option);
      }
      if (!conv) return false;
      conversationLoaded = true;
      currentConvId = conv.id;
      if ('security_banner' in data) renderSecurityBanner(data.security_banner);
      if ('resume_card' in data) renderResumeCard(data.resume_card);
      applySpace(conv.space);
      if (typeof refreshAttachChips === 'function') refreshAttachChips();
      chatConvTitle.textContent = conv.title || 'Yeni Sohbet';
      // Ücretsiz sohbet (27 Nov): its speakers are the free channels, not an agent of the picker.
      if (conv.agent && !conv.free) syncAgentUI(conv.agent);
      if (typeof window.applyFreeChat === 'function') window.applyFreeChat(conv);
      syncModelCatalogAndSelection(data.models, conv.models);
      syncTeamMembers(conv.team_passive);
      const activeProjectId = conv.project_id || 'squad-pilot';
      // A log (Eos · Güvenlik) has no project of its own: keep the project the user picked.
      if (!conv.kind || !mainProjectSelect.value) mainProjectSelect.value = activeProjectId;
      renderConversationNavigation(data.conversations || []);
      if (chatProjectTag) chatProjectTag.textContent = projects.find(p => p.id === activeProjectId)?.name || activeProjectId;
      const permSelect = document.getElementById('mainPermissionLevel');
      if (permSelect) {
        permSelect.value = conv.permission_level || data.preferences?.permission_level || 'full';
        updatePermissionSelectionHint();
        window.__writeConfirmed = true;
      }
      const writer = data.single_writer || {};
      writerBadge.style.display = writer.locked ? 'inline-block' : 'none';
      writerBadge.textContent = writer.locked ? `Yazıcı: ${writer.agent || 'ajan'}` : '';

      // Sohbet mesajlarını render et
      chatEl.innerHTML = '';
      userPinnedToBottom = true;
      unreadWhileScrolledUp = 0;
      updateJumpBottomBtn();
      if ((!conv.messages || !conv.messages.length) && conv.free) {
        // 27 Nov (live): an empty free conversation opens its own chat, not the first screen again.
        appendMsg('bot', 'SPES', 'Ücretsiz sohbet açıldı. Bağladığın ücretsiz hesaplarla konuşuyorsun; dosyalarına ve programlarına dokunulmaz.\nAklındakini yaz: sohbet edelim, fikir verelim, birlikte çözelim.', '', 'quartz');
      } else if (!conv.messages || !conv.messages.length) {
        const welcome = appendMsg('bot', 'SPES', 'Merhaba! Ben SpeS. Doğrudan Antigravity ve Codex ajanlarıyla çalışıyorum.\nÜstteki seçiciden Antigravity, Codex veya Birlikte modunu seçip mesaj gönderebilirsin.', '', 'quartz');
        welcome.dataset.welcome = '1';
      } else {
        syncConversationMessages(conv.messages, true);
      }
      return true;
    } catch (e) {
      logLine('Sohbet yüklenemedi: ' + String(e));
      return false;
    }
  }

  let chatStopReceipt = null;
  let chatSubmissionBusy = false;
  let chatControlEpoch = 0;
  let activeConfirmResolver = null;
  let confirmReturnFocus = null;
  function resolveActiveConfirm(accepted, restoreFocus = true) {
    const modal = typeof document !== 'undefined' && typeof document.getElementById === 'function'
      ? document.getElementById('confirmModal')
      : null;
    if (modal) modal.hidden = true;
    const resolver = activeConfirmResolver;
    activeConfirmResolver = null;
    const prevFocus = confirmReturnFocus;
    confirmReturnFocus = null;
    if (restoreFocus && prevFocus && typeof prevFocus.focus === 'function' && prevFocus.isConnected !== false) {
      prevFocus.focus();
    }
    if (typeof resolver === 'function') resolver(!!accepted);
  }
  function requestUiConfirm(message, options = {}) {
    const promptText = String(message ?? '');
    const modal = typeof document !== 'undefined' && typeof document.getElementById === 'function'
      ? document.getElementById('confirmModal')
      : null;
    const msgEl = modal && typeof document.getElementById === 'function'
      ? document.getElementById('confirmMessage')
      : null;
    const titleEl = modal && typeof document.getElementById === 'function'
      ? document.getElementById('confirmTitle')
      : null;
    const cancelEl = modal && typeof document.getElementById === 'function'
      ? document.getElementById('confirmCancel')
      : null;
    const acceptEl = modal && typeof document.getElementById === 'function'
      ? document.getElementById('confirmAccept')
      : null;
    if (!modal || !msgEl || !cancelEl || !acceptEl) {
      return Promise.resolve(false);
    }
    if (activeConfirmResolver) resolveActiveConfirm(false, false);
    confirmReturnFocus = typeof document !== 'undefined' ? document.activeElement : null;
    if (titleEl) titleEl.textContent = options.title || 'İşlemi onayla';
    msgEl.textContent = promptText;
    cancelEl.textContent = options.cancelLabel || 'Vazgeç';
    acceptEl.textContent = options.confirmLabel || 'Onayla';
    acceptEl.classList?.toggle('danger', !!options.danger);
    cancelEl.onclick = () => resolveActiveConfirm(false);
    acceptEl.onclick = () => resolveActiveConfirm(true);
    const scrimEl = typeof document.getElementById === 'function' ? document.getElementById('confirmScrim') : null;
    if (scrimEl) scrimEl.onclick = () => resolveActiveConfirm(false);
    modal.hidden = false;
    const initialTarget = options.initialFocus === 'accept' ? acceptEl : cancelEl;
    if (typeof initialTarget.focus === 'function') initialTarget.focus();
    return new Promise(resolve => {
      activeConfirmResolver = resolve;
    });
  }
  function chatCleanupUnconfirmed(receipt = chatStopReceipt) {
    return !!receipt && (receipt.status === 'pending' || receipt.status === 'failed');
  }
  function ensureChatPolling() {
    if (!chatPollInterval) chatPollInterval = setInterval(pollAgentTurn, 120);
  }
  function renderChatStopReceipt(receipt) {
    if (!receipt) return false;
    chatStopReceipt = receipt;
    if (!chatCleanupUnconfirmed()) return false;
    if (!thinking) setThinking(true);
    clearInterval(requestTimer);
    thinkingText.textContent = receipt.status === 'failed'
      ? 'Durdurma kaydı tamamlanamadı. Yeniden Durdur’a basın; yeni görev başlatılmadı.'
      : 'Durdurma istendi; süreçlerin kapanışı doğrulanıyor...';
    cancelBtn.disabled = false;
    cancelBtn.title = 'Durdurmayı yeniden dene';
    ensureChatPolling();
    return true;
  }
  let chatPollBusy = false;
  async function pollAgentTurn() {
    if (chatPollBusy) return;
    chatPollBusy = true;
    try {
      const poll = await window.pywebview.api.chat_poll();
      if (poll.status !== 'ok') return;
      const data = poll.data;
      if (!data) return;
      const writer = data.single_writer || {};
      writerBadge.style.display = writer.locked ? 'inline-block' : 'none';
      writerBadge.textContent = writer.locked ? `Yazıcı: ${writer.agent || 'ajan'}` : '';

      if (Array.isArray(data.messages) && data.messages.length > 0) {
        syncConversationMessages(data.messages, false);
      } else if (activeBotBubble && data.content) {
        const prevScrollTop = chatEl.scrollTop;
        renderMessageBody(activeBotBubble, data.content, {metadata:data.metadata});
        if (userPinnedToBottom) scrollToBottom(true);
        else chatEl.scrollTop = prevScrollTop;
      }

      if (typeof renderAgentLive === 'function') renderAgentLive(data.active ? data.agent_progress : null);
      if (typeof setCrewProgress === 'function') setCrewProgress(data.active ? data.agent_progress : null);
      if (data.metadata) {
        if (Object.keys(data.agent_progress || {}).length) {
          thinkingText.textContent = agentProgressText(data.agent_progress);
        } else if (data.metadata.progress_step) {
          thinkingText.textContent = data.metadata.progress_step;
        } else if (Array.isArray(data.metadata.progress) && data.metadata.progress.length > 0) {
          thinkingText.textContent = data.metadata.progress[data.metadata.progress.length - 1];
        }
      }

      // Local cancellation is not proof that provider processes or writers exited.
      if (renderChatStopReceipt(data.stop_receipt) || chatCleanupUnconfirmed()) return;
      if (data.active) {
        if (!thinking) setThinking(true);
        ensureChatPolling();
        if (data.queued_instructions) thinkingText.textContent = `${data.queued_instructions} ek talimat sırada; mevcut adım sürüyor...`;
      }
      if (!data.active) {
        if (chatPollInterval) {
          clearInterval(chatPollInterval);
          chatPollInterval = null;
        }
        setThinking(false);
        activeBotBubble = null;
      }
    } catch (_) {}
    finally { chatPollBusy = false; }
  }

  let savedResponseDetail = 'short';
  document.getElementById('responseDetail').addEventListener('change', async (event) => {
    const selected = event.target.value;
    try {
      const result = await window.pywebview.api.chat_response_detail(selected);
      if (result.status !== 'ok') throw new Error(result.data || 'Ayar kaydedilemedi');
      savedResponseDetail = selected;
      document.querySelectorAll('.technical-details').forEach(item => { item.open = selected === 'technical'; });
    } catch (error) {
      event.target.value = savedResponseDetail;
      logLine('Yanıt ayrıntısı kaydedilemedi: ' + String(error));
    }
  });

  function applySpace(space) {
    currentSpace = space === 'chat' ? 'chat' : 'work';
    document.documentElement.dataset.space = currentSpace;
    for (const tab of document.querySelectorAll('.space-tab')) {
      tab.setAttribute('aria-selected', String(tab.dataset.space === currentSpace));
    }
    const title = document.getElementById('conversationListTitle');
    if (title) title.textContent = currentSpace === 'chat' ? 'Sohbetler' : 'Görevler';
    // Sohbet has no projects: its cleanup covers every Sohbet, Workspace's only the project's tasks.
    const cleanup = document.getElementById('btnDeleteProjectChats');
    if (cleanup) cleanup.textContent = currentSpace === 'chat' ? 'Bütün sohbetleri temizle' : 'Bu projenin görevlerini temizle';
    const input = document.getElementById('msgInput');
    if (input) input.placeholder = currentSpace === 'chat' ? 'Ekiple sohbet et…' : 'Bir görev ver veya ekibe sor…';
  }
  async function switchSpace(space) {
    if (space === currentSpace || thinking || chatCleanupUnconfirmed()) return;
    try {
      if (chatPollInterval) { clearInterval(chatPollInterval); chatPollInterval = null; }
      activeBotBubble = null;
      const resp = await window.pywebview.api.chat_open_space(space);
      if (resp.status !== 'ok') { logLine('Alan değiştirilemedi: ' + resp.data); return; }
      await loadActiveConversation();
    } catch (e) { logLine('Alan değiştirilemedi: ' + String(e)); }
  }
  for (const tab of document.querySelectorAll('.space-tab')) {
    tab.addEventListener('click', () => switchSpace(tab.dataset.space));
    tab.addEventListener('keydown', event => {
      if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
        event.preventDefault();
        const next = tab.dataset.space === 'chat' ? 'work' : 'chat';
        switchSpace(next).then(() => document.querySelector(`.space-tab[data-space="${next}"]`)?.focus());
      }
    });
  }
  // From a Sohbet bubble: a new Workspace task with the text ready to review and send.
  window.spesOpenInWorkspace = async (text) => {
    if (thinking || chatCleanupUnconfirmed()) return;
    try {
      if (chatPollInterval) { clearInterval(chatPollInterval); chatPollInterval = null; }
      activeBotBubble = null;
      const resp = await window.pywebview.api.chat_new('Yeni Görev', 'collaboration', mainProjectSelect.value, 'work');
      if (resp.status !== 'ok') { logLine('Workspace açılamadı: ' + resp.data); return; }
      await loadActiveConversation();
      const input = document.getElementById('msgInput');
      if (input) { input.value = String(text || ''); input.dispatchEvent(new Event('input')); input.focus(); }
    } catch (e) { logLine('Workspace açılamadı: ' + String(e)); }
  };


  // ── Attachments (14 Nov): files, photos and zips for the next message ─────
  let stagedAttachments = [];
  const ATTACH_KIND = {image: 'Görsel', zip: 'Zip', text: 'Metin', pdf: 'PDF', file: 'Dosya'};
  function renderAttachChips(staged) {
    stagedAttachments = (staged && Array.isArray(staged.items)) ? staged.items : [];
    const box = document.getElementById('attachChips');
    if (!box) return;
    box.replaceChildren();
    for (const item of stagedAttachments) {
      const chip = document.createElement('span');
      chip.className = 'attach-chip';
      chip.dataset.kind = item.kind || 'file';
      const label = document.createElement('span');
      label.className = 'attach-name';
      label.textContent = item.name;
      label.title = `${ATTACH_KIND[item.kind] || 'Dosya'} · ${Math.max(1, Math.round((item.size || 0) / 1024))} KB`
        + (item.files != null ? ` · ${item.files} dosya` : '');
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'attach-remove';
      remove.textContent = '×';
      remove.setAttribute('aria-label', `${item.name} ekini kaldır`);
      remove.onclick = async () => {
        const result = await window.pywebview.api.chat_attach_remove(currentConvId || '', item.id);
        if (result.status === 'ok') renderAttachChips(result.data);
      };
      chip.append(label, remove);
      box.append(chip);
    }
    box.hidden = stagedAttachments.length === 0;
  }
  async function refreshAttachChips() {
    try {
      const result = await window.pywebview.api.chat_attach_list(currentConvId || '');
      if (result.status === 'ok') renderAttachChips(result.data);
    } catch (_) {}
  }
  function attachResult(result) {
    if (!result) return;
    if (result.status === 'ok') renderAttachChips(result.data);
    else if (result.status !== 'cancelled') {
      if (result.staged) renderAttachChips(result.staged);
      appendMsg('err', 'SPES', 'Dosya eklenemedi: ' + String(result.data || 'bilinmeyen hata'));
    }
  }
  const MAX_INLINE_ATTACH = 10 * 1024 * 1024;
  async function attachBrowserFiles(files) {
    for (const file of Array.from(files || []).slice(0, 10)) {
      if (file.size > MAX_INLINE_ATTACH) {
        appendMsg('err', 'SPES', `${file.name} çok büyük; ataç düğmesiyle ekleyin (en çok 25 MB).`);
        continue;
      }
      const data = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(file);
      });
      attachResult(await window.pywebview.api.chat_attach_data(currentConvId || '', file.name || 'yapistirilan.png', data));
    }
  }
  // Typing the word "skill" lists the shelf; a click puts the skill's name in the sentence (no command, 25 Nov).
  let skillShelfCache = null;
  async function updateSkillHint() {
    const box = document.getElementById('skillHint');
    const input = document.getElementById('msgInput');
    if (!box || !input) return;
    const value = input.value;
    const match = /(^|\s)skill\S*$/i.exec(value);
    if (!match) { box.hidden = true; return; }
    if (!skillShelfCache) {
      try { const r = await window.pywebview.api.skills_list(); skillShelfCache = r.status === 'ok' ? r.data : []; }
      catch (_) { skillShelfCache = []; }
    }
    const items = skillShelfCache.slice(0, 8);
    box.replaceChildren();
    if (!items.length) {
      const empty = document.createElement('span'); empty.className = 'skill-empty';
      empty.textContent = skillShelfCache.length ? 'Bu adla bir skill yok.' : "Rafta skill yok. Kurmak için: \"şu skill'i kur: https://github.com/…\"";
      box.append(empty);
    }
    for (const skill of items) {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'skill-option'; b.setAttribute('role', 'option');
      const name = document.createElement('strong'); name.textContent = skill.name;
      const desc = document.createElement('span'); desc.textContent = skill.description || '';
      b.append(name, desc);
      b.onclick = () => { input.value = input.value.replace(/(^|\s)skill\S*$/i, `$1${skill.name} ile `); box.hidden = true; input.focus(); };
      box.append(b);
    }
    box.hidden = false;
  }
  document.getElementById('msgInput')?.addEventListener('input', () => {
    if (!/(^|\s)skill\S*$/i.test(document.getElementById('msgInput').value)) skillShelfCache = null;
    updateSkillHint();
  });

  document.getElementById('btnAttach')?.addEventListener('click', async () => {
    attachResult(await window.pywebview.api.chat_attach_pick(currentConvId || ''));
  });
  const composerEl = document.getElementById('composer');
  if (composerEl) {
    composerEl.addEventListener('dragover', event => { event.preventDefault(); composerEl.classList.add('dropping'); });
    composerEl.addEventListener('dragleave', () => composerEl.classList.remove('dropping'));
    composerEl.addEventListener('drop', event => {
      event.preventDefault();
      composerEl.classList.remove('dropping');
      if (event.dataTransfer?.files?.length) attachBrowserFiles(event.dataTransfer.files);
    });
  }
  document.getElementById('msgInput')?.addEventListener('paste', event => {
    const files = Array.from(event.clipboardData?.files || []);
    if (files.length) { event.preventDefault(); attachBrowserFiles(files); }
  });

  btnNewChat.addEventListener('click', async () => {
    if (thinking || chatCleanupUnconfirmed()) return;
    try {
      if (chatPollInterval) {
        clearInterval(chatPollInterval);
        chatPollInterval = null;
      }
      setThinking(false);
      activeBotBubble = null;
      const agent = currentSpace === 'chat' ? 'collaboration' : (mainAgentSelect.value || 'antigravity');
      const resp = await window.pywebview.api.chat_new(currentSpace === 'chat' ? 'Yeni Sohbet' : 'Yeni Görev', agent,
        mainProjectSelect.value, currentSpace);
      if (resp.status === 'ok') {
        await loadActiveConversation();
        logLine('Yeni sohbet başlatıldı.');
      }
    } catch (e) { logLine('Hata: ' + String(e)); }
  });

  mainProjectSelect.addEventListener('change', async () => {
    const response = await window.pywebview.api.project_select(mainProjectSelect.value);
    if (response.status !== 'ok') {
      logLine('Proje değiştirilemedi: ' + response.data);
    }
    await loadActiveConversation();
  });

  btnAddProject.addEventListener('click', async () => {
    btnAddProject.disabled = true;
    try {
      const response = await window.pywebview.api.project_pick_add();
      if (response.status === 'ok') await loadActiveConversation();
      else if (response.status !== 'cancelled') logLine('Proje eklenemedi: ' + response.data);
    } catch (error) { logLine('Proje eklenemedi: ' + String(error)); }
    finally { btnAddProject.disabled = false; }
  });

  mainAgentSelect.addEventListener('change', async () => {
    const agent = mainAgentSelect.value;
    syncAgentUI(agent);
    if (!currentConvId) return;
    await window.pywebview.api.chat_set_agent(currentConvId, agent);
    logLine('Aktif ajan değiştirildi: ' + agent.toUpperCase());
  });

  cancelBtn.addEventListener('click', async () => {
    chatControlEpoch++;
    if (activeConfirmResolver) resolveActiveConfirm(false);
    cancelBtn.disabled = true;
    renderChatStopReceipt({status:'pending'});
    try {
      const [chatResult] = await Promise.allSettled([
        // Ücretsiz sohbet: Stop ends that conversation's free round only (27 Nov).
        Promise.resolve().then(() => window.pywebview.api.chat_cancel(document.body?.classList?.contains?.('free-chat') ? currentConvId : '')),
        Promise.resolve().then(() => window.pywebview.api.cancel_request())
      ]);
      if (chatResult.status === 'fulfilled' && chatResult.value?.status === 'ok') {
        renderChatStopReceipt(chatResult.value.data?.stop_receipt);
      }
      await pollAgentTurn();
    } finally {
      cancelBtn.disabled = false;
      if (thinking || chatCleanupUnconfirmed()) ensureChatPolling();
    }
  });

  function updatePermissionSelectionHint() {
    const select=document.getElementById('mainPermissionLevel');
    const hint=document.getElementById('permissionSelectionHint');
    const labels={'read-only':'Tam Yetki',project:'Proje Yetkisi',full:'Tam Yetki'};
    const level=select?.value || 'full';
    if(hint){hint.textContent=`${labels[level] || labels['full']}`;
      hint.title='Tek Yetki Sistemi (Tam Yetki) kalıcı olarak aktiftir.';}
    window.__writeConfirmed=false;
  }
  const permissionSelect=document.getElementById('mainPermissionLevel');
  if(permissionSelect){permissionSelect.addEventListener('change',updatePermissionSelectionHint);updatePermissionSelectionHint();}

  let coordinationRouting = false;
  window.__writeConfirmed = true;
  async function sendAgentMessage() {
    let text = inputEl.value.trim();
    // Files alone are a message too: the team is asked to look at them.
    if (!text && typeof stagedAttachments !== 'undefined' && stagedAttachments.length) {
      text = 'Eklediğim dosyaları inceleyin.';
      inputEl.value = text;
    }
    if (!text || coordinationRouting || chatSubmissionBusy) return;
    const submitEpoch = chatControlEpoch;
    // Freeze the selected mode for THIS submitted message, not a later poll
    // or a dropdown edit while routing is awaiting the backend.
    const selectedPermissionLevel=document.getElementById('mainPermissionLevel')?.value || 'read-only';
    coordinationRouting = true;
    const wasThinking = typeof thinking !== 'undefined' ? thinking : false;
    if (!wasThinking && typeof setThinking === 'function') {
      setThinking(true);
      if (typeof thinkingText !== 'undefined' && thinkingText) thinkingText.textContent = 'Görev hazırlanıyor...';
    }
    const submittedAgent = mainAgentSelect?.value || 'antigravity';
    let coordinated;
    // Fatum orchestrates desktop tasks; its model choice travels with the others.
    const routeModels = {codex:{model:codexModelSelect.value,effort:codexEffortSelect.value},antigravity:{model:agyModelSelect.value,effort:agyEffortSelect.value}};
    if (typeof claudeModelSelect !== 'undefined' && claudeModelSelect && claudeModelSelect.value)
      routeModels.claude = {model:claudeModelSelect.value,effort:(claudeEffortSelect && claudeEffortSelect.value) || ''};
    // Sohbet never starts desktop, diagnostics or file work: the message goes straight to the chat.
    const chatSpace = typeof currentSpace !== 'undefined' && currentSpace === 'chat';
    // A big build request ("baştan sona bir oyun yap") is recognised by the host router,
    // which keeps it away from the desktop path and lets the chat plan the job (25 Nov).
    try { coordinated = chatSpace ? {status:'ok',data:{handled:false,intent:'conversation'}}
      : await window.pywebview.api.coordination_route(text, currentConvId, mainProjectSelect.value,
      routeModels,selectedPermissionLevel, submittedAgent); }
    catch(e) { appendMsg('err','SPES',String(e)); return; }
    finally {
      coordinationRouting = false;
      if (!wasThinking && submitEpoch === chatControlEpoch && !chatCleanupUnconfirmed() && typeof setThinking === 'function') setThinking(false);
    }
    if (submitEpoch !== chatControlEpoch) return;
    if (coordinated.status !== 'ok') { appendMsg('err','SPES',coordinated.data); return; }
    if (coordinated.data?.handled) {
      if (inputEl.value.trim() === text) inputEl.value = '';
      if (coordinated.data.diagnostics_repair) {
        appendMsg('user', 'SEN', coordinated.data.user_text, '', 'user', null, false, true);
        renderRepairPlan(coordinated.data.repair_plan);
        return;
      }
      if (coordinated.data.diagnostics_knowledge) {
        appendMsg('user', 'SEN', coordinated.data.user_text, '', 'user', null, false, true);
        if (typeof renderLearnedApplicationsCard === 'function') {
          renderLearnedApplicationsCard(coordinated.data.learned_items || []);
        }
        return;
      }
      if (coordinated.data.diagnostics_started || coordinated.data.diagnostics_cancelled || coordinated.data.diagnostics_status) {
        if (coordinated.data.user_text && typeof appendMsg === 'function') appendMsg('user', 'SEN', coordinated.data.user_text, '', 'user', null, false, true);
        const diagJob = coordinated.data.diagnostics || coordinated.data.diagnostics_status;
        if (!diagJob) appendMsg('bot', 'SPES', 'Dosya seçimi iptal edildi; inceleme başlatılmadı.');
        if (typeof renderSelfDiagnosticsCard === 'function' && diagJob) renderSelfDiagnosticsCard(diagJob);
        if (typeof scheduleSelfDiagnosticsPoll === 'function' && diagJob?.state === 'running' && diagJob?.id) scheduleSelfDiagnosticsPoll(diagJob.id);
        return;
      }
      if(coordinated.data.permission_status || coordinated.data.desktop_help || coordinated.data.continuation_status) await loadActiveConversation();
      else if(!coordinated.data.natural_started) appendMsg('bot','SPES',coordinated.data.stopped ? 'Durdurma isteği iletildi.' : 'Talimat iletildi; yetki kapsamı değişmedi.');
      await refreshDesktopTaskState();
      await pollNaturalTask();
      return;
    }
    if (chatCleanupUnconfirmed()) {
      appendMsg('err', 'SPES', 'Önceki görevin durdurulması henüz doğrulanmadı. Durdurmayı yeniden deneyin.');
      return;
    }

    const writeSelect = document.getElementById('mainPermissionLevel');
    const conversationOnly = coordinated.data?.intent === 'conversation';
    const permissionLevel = conversationOnly ? 'read-only' : selectedPermissionLevel;
    const isWrite = permissionLevel === 'full' || permissionLevel === 'project';
    const confirmWrite = isWrite;
    const agent = submittedAgent;
    if (isWrite && !window.__writeConfirmed) {
      const ok = await requestUiConfirm(
        permissionLevel === 'full'
          ? 'Bu görev için TAM sistem erişimi verilsin mi? Ajan proje dışındaki dosyalara da erişebilir. Yazma öncesi proje checkpoint’i alınır; bu tüm bilgisayarın yedeği değildir.'
          : 'Bu görev için proje dosyalarını değiştirme yetkisi verilsin mi? Önce checkpoint alınır. Birlikte modunda Codex yazar, Antigravity inceleme yapar.',
        {title: 'Yetki onayı', confirmLabel: 'Yetki ver'}
      );
      if (!ok || submitEpoch !== chatControlEpoch) return;
      window.__writeConfirmed = true;
    }
    if (submitEpoch !== chatControlEpoch) return;

    chatSubmissionBusy = true;
    if (!wasThinking) setThinking(true);
    try {
      const resp = await window.pywebview.api.chat_send(text, agent, currentConvId, isWrite, confirmWrite, permissionLevel, selectedPermissionLevel);
      if (submitEpoch !== chatControlEpoch) return;
      if (resp.status !== 'ok') {
        appendMsg('err', 'SPES', 'Talimat kabul edilmedi: ' + (resp.data || 'Bilinmeyen hata'));
        if (!wasThinking) setThinking(false);
        return;
      }
      const data = resp.data || {};
      if (inputEl.value.trim() === text) inputEl.value = '';
      if (typeof renderAttachChips === 'function') renderAttachChips({items: []});  // sent with this message
      inpHistory.push(text);
      histCursor = -1;
      msgCount++;
      document.getElementById('sessMsgs').textContent = msgCount;
      chatEl.querySelectorAll('[data-welcome="1"]').forEach(el => el.remove());
      // Live exam 7 Nov: a fast reply can reach the chat through polling before
      // chat_send returns. Reuse those bubbles instead of adding a second user
      // bubble below the reply and an empty "..." twin that never updates.
      const rendered = id => (id && /^[\w-]{1,80}$/.test(id) && typeof chatEl.querySelector === 'function')
        ? chatEl.querySelector(`.msg[data-msg-id="${id}"]`) : null;
      const firstMsg = data.assistant_message;
      const earlyBot = rendered(firstMsg?.id);
      let userWrap = rendered(data.user_message?.id);
      if (!userWrap) {
        userWrap = appendMsg('user', 'SEN', text, data.user_message?.id || '', 'user', null, false, true);
        if (earlyBot && userWrap && userWrap.parentNode === chatEl && typeof chatEl.insertBefore === 'function') chatEl.insertBefore(userWrap, earlyBot);
      }
      if (data.conversation_id) currentConvId = data.conversation_id;
      const initialSender = firstMsg?.sender || (agent === 'collaboration' ? 'codex' : agent);
      const initialLabel = firstMsg ? formatMessageLabel(firstMsg) : agent.toUpperCase();
      const botWrap = earlyBot || appendMsg('bot', initialLabel, data.queued ? 'Ek talimat sırada; mevcut adımın ardından uygulanacak.' : '...', firstMsg?.id || '', initialSender, firstMsg, false, true);
      if (data.queued) {
        thinkingText.textContent = `Ek talimat sıraya alındı (${data.queue_position || 1}); mevcut görev sürüyor...`;
        logLine('Ek talimat aynı göreve iletildi; yetki kapsamı değişmedi.');
      } else {
        chatStopReceipt = null;
        activeBotBubble = botWrap.querySelector('.bubble');
        logLine(`Ajan (${agent.toUpperCase()}) göreve başladı...`);
      }
      ensureChatPolling();
      await pollAgentTurn();
    } catch (e) {
      appendMsg('err', 'SPES', 'Talimat gönderilemedi: ' + String(e));
      if (!wasThinking && submitEpoch === chatControlEpoch && !chatCleanupUnconfirmed()) setThinking(false);
    } finally {
      chatSubmissionBusy = false;
    }
  }

  async function sendMessage() {
    const text = inputEl.value.trim();
    if (!text || thinking) return;
    inputEl.value = '';
    inpHistory.push(text);
    histCursor = -1;
    msgCount++;
    document.getElementById('sessMsgs').textContent = msgCount;
    appendMsg('user', 'SEN', text);
    setThinking(true);
    logLine('Gönderildi: ' + text.slice(0, 50));
    try {
      const resp = await window.pywebview.api.send_chat(text);
      setThinking(false);
      if (resp.status === 'ok') {
        renderResponse(resp);
        logLine('Yanıt alındı (' + resp.data.length + ' karakter)');
      } else {
        appendMsg('err', 'HATA', resp.data || 'Bilinmeyen hata');
        setOrb('error');
        logLine('HATA: ' + (resp.data || '').slice(0, 50));
        setTimeout(() => setOrb('idle'), 2000);
      }
    } catch (e) {
      setThinking(false);
      appendMsg('err', 'HATA', String(e));
    }
  }

  sendBtn.addEventListener('click', sendAgentMessage);

  let navigationConversations = [];
  let deletionPending = false;
  async function requestChatDeletion(conversations, projectId = null) {
    if (deletionPending || thinking || !conversations.length) return;
    const projectName = mainProjectSelect.selectedOptions[0]?.textContent || 'Seçili proje';
    const allChats = projectId === '*chat';
    const message = allChats
      ? `Sohbet alanındaki ${conversations.length} sohbetin hepsi silinsin mi?`
      : projectId
      ? `“${projectName}” projesinin ${conversations.length} görevi silinsin mi?`
      : `“${conversations[0].title || 'Yeni sohbet'}” sohbeti silinsin mi?`;
    const confirmed = await requestUiConfirm(
      message + (currentSpace === 'chat' ? '' : '\nProje dosyaları silinmez.') + '\nYerel kurtarma yedeği tutulur.',
      {title: 'Sohbet silme onayı', confirmLabel: 'Sil', danger: true}
    );
    if (!confirmed) return;
    deletionPending = true;
    try {
      const ids = conversations.map(c => c.id);
      const result = allChats
        ? await window.pywebview.api.chat_delete_space('chat', ids, true)
        : projectId
        ? await window.pywebview.api.chat_delete_project(projectId, ids, true, currentSpace)
        : await window.pywebview.api.chat_delete(conversations[0].id, true);
      if (result.status !== 'ok') throw new Error(result.data || 'Sohbet silinemedi');
      if (chatPollInterval) { clearInterval(chatPollInterval); chatPollInterval = null; }
      activeBotBubble = null;
      await loadActiveConversation();
      logLine(`${result.data.deleted_count} sohbet silindi; yerel kurtarma yedeği oluşturuldu.`);
    } catch (error) {
      appendMsg('err', 'SPES', String(error));
    } finally { deletionPending = false; }
  }

  // Short time beside a list entry: today's hour, 'dün', or the day (24 Nov: six identical
  // 'Yeni Görev' rows could not be told apart).
  function conversationWhen(seconds) {
    const at = new Date(Number(seconds || 0) * 1000);
    if (!seconds || isNaN(at)) return '';
    const now = new Date();
    const day = d => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const days = Math.round((day(now) - day(at)) / 86400000);
    if (days <= 0) return at.toLocaleTimeString('tr-TR', {hour: '2-digit', minute: '2-digit'});
    if (days === 1) return 'dün';
    return at.toLocaleDateString('tr-TR', {day: 'numeric', month: 'short'});
  }
  function renderConversationNavigation(items) {
    const list=document.getElementById('conversationList'); if(!list)return;
    // Each space lists only its own conversations. Workspace lists the selected project's tasks;
    // SpeS's own logs (Eos · Güvenlik) stay pinned on top whatever the project (24 Nov).
    items = (items || []).filter(c => (c.space || 'work') === currentSpace);
    const project = mainProjectSelect.value || 'squad-pilot';
    const pinned = currentSpace === 'work' ? items.filter(c => c.kind) : [];
    items = currentSpace === 'work'
      ? items.filter(c => !c.kind && ((c.project_id || 'squad-pilot') === project || c.id === currentConvId))
      : items;
    navigationConversations = items;
    const key=JSON.stringify([currentSpace,currentConvId,project,[...pinned,...items].map(c=>[c.id,c.title,c.project_id,c.updated_at])]);
    if(list.dataset.key===key)return;list.dataset.key=key;
    const top=list.scrollTop;list.replaceChildren();
    if (!pinned.length && !items.length) {
      const empty=document.createElement('p');empty.className='conversation-empty';
      empty.textContent=currentSpace==='chat'?'Henüz sohbet yok. + ile başla.':'Bu projede görev yok. + ile yeni görev aç.';
      list.append(empty);
    }
    for(const conv of [...pinned, ...items]){
      const row=document.createElement('div');row.className='conversation-row'+(conv.kind?' pinned':'');
      if (conv.kind) row.dataset.kind = conv.kind;
      const button=document.createElement('button');button.className='conversation-entry'+(conv.id===currentConvId?' active':'');
      const name=document.createElement('span');name.className='conversation-name';name.textContent=conv.title||'Yeni sohbet';
      const when=document.createElement('span');when.className='conversation-when';when.textContent=conversationWhen(conv.updated_at);
      button.append(name, when);button.title=name.textContent;
      button.onclick=async()=>{if(thinking||deletionPending)return;const result=await window.pywebview.api.chat_select(conv.id);if(result.status==='ok')await loadActiveConversation();};
      const remove=document.createElement('button');remove.className='conversation-delete';remove.textContent='×';
      remove.title='Sohbeti sil';remove.setAttribute('aria-label',`${name.textContent} sohbetini sil`);
      remove.onclick=()=>requestChatDeletion([conv]);row.append(button,remove);list.append(row);
    }
    list.scrollTop=top;
  }


"""
