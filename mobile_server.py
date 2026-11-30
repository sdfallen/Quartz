"""Authenticated mobile gateway, exposed only through Tailscale Serve.

Serves the small web page and the JSON API that the SpeS Android app uses:
team state with long polling, read-only messages and Stop. The device key
travels only in the Authorization header, never in a URL. Work started from
the phone is always read-only; writing to a project still needs the desktop.
"""

import json
import secrets
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from config import BASE_DIR
from core.atomic_json import atomic_write_json, load_json
from logger import get_logger

log = get_logger(__name__)
MOBILE_PORT = 8765
MAX_MESSAGES = 40
PAIR_TTL = 300          # a pairing code lives five minutes
PAIR_MAX_FAILURES = 5  # and dies after five wrong guesses
PERSONA = {"claude": "Fatum", "codex": "Fides", "antigravity": "Eos", "gemini": "Eos"}
ACCESS_FILE = Path(BASE_DIR) / "mobile_access.json"


_HTML = r"""<!doctype html><html lang="tr"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#030608"><title>SpeS Mobile</title>
<style>
:root{--cyan:#34eaff;--text:#eaf6ff;--dim:#6d8ea3;--glass:rgba(12,27,37,.78)}
*{box-sizing:border-box}body{margin:0;min-height:100vh;background:radial-gradient(circle at 50% -10%,#0b1a24,#020405 62%);color:var(--text);font:14px Inter,Segoe UI,sans-serif}
header{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:10px;padding:14px 16px;background:rgba(3,8,12,.88);border-bottom:1px solid rgba(52,234,255,.14);backdrop-filter:blur(16px)}
.orb{width:23px;height:23px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#8ff6ff,#17b7d6 48%,#063a47);box-shadow:0 0 18px rgba(52,234,255,.55)}
.brand{font-weight:750;letter-spacing:.18em}.status{margin-left:auto;color:var(--dim);font-size:11px}.status.on{color:#34ffc0}
main{max-width:720px;margin:auto;padding:13px 13px 104px}.card{background:var(--glass);border:1px solid rgba(52,234,255,.12);border-radius:15px;padding:13px;margin-bottom:11px;backdrop-filter:blur(14px)}
.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.metric{text-align:center}.metric b{display:block;color:var(--cyan);font-size:16px}.metric span{color:var(--dim);font-size:10px}
#chat{display:flex;flex-direction:column;gap:9px;min-height:48vh}.msg{max-width:88%;padding:10px 12px;border-radius:13px;white-space:pre-wrap;line-height:1.45}.user{align-self:flex-end;background:rgba(52,234,255,.11);border:1px solid rgba(52,234,255,.2)}.bot{align-self:flex-start;background:rgba(20,38,50,.65);border-left:2px solid var(--cyan)}
.confirm{border:1px solid rgba(255,180,84,.5);background:rgba(70,45,12,.5)}button{border:0;border-radius:10px;padding:10px 13px;background:var(--cyan);color:#032028;font-weight:700}.danger{background:#ff5c72}.row{display:flex;gap:8px;margin-top:9px}
.composer{position:fixed;left:0;right:0;bottom:0;padding:10px max(12px,env(safe-area-inset-right)) calc(10px + env(safe-area-inset-bottom));background:rgba(3,8,12,.94);border-top:1px solid rgba(52,234,255,.14)}.composer>div{max-width:720px;margin:auto;display:flex;gap:8px}input{flex:1;min-width:0;border:1px solid rgba(52,234,255,.18);border-radius:22px;background:#0b171f;color:var(--text);padding:12px 15px;outline:none}
#login{position:fixed;inset:0;z-index:9;display:flex;align-items:center;padding:22px;background:#020405}#login .card{width:min(420px,100%);margin:auto}label{display:block;color:var(--dim);font-size:11px;margin:12px 0 6px}#login input{width:100%}.hidden{display:none!important}.error{color:#ffc2ca;font-size:11px;margin-top:8px}
</style></head><body>
<div id="login"><div class="card"><div class="brand">SpeS MOBİL</div><p style="color:var(--dim)">Bilgisayarındaki SpeS cihaz anahtarını gir.</p><label>CİHAZ ANAHTARI</label><input id="token" type="password" autocomplete="off"><button id="connect" type="button" style="width:100%;margin-top:12px">BAĞLAN</button><div id="loginError" class="error"></div></div></div>
<header><div class="orb"></div><div class="brand">SpeS</div><div id="status" class="status">BAĞLANIYOR</div></header>
<main><div class="card metrics"><div class="metric"><b id="provider">—</b><span>MODEL</span></div><div class="metric"><b id="safe">—</b><span>GÜVENLİ MOD</span></div><div class="metric"><b id="tasks">—</b><span>GÖREV</span></div></div><div id="chat"></div></main>
<div class="composer"><div><input id="message" placeholder="SpeS'e bir şey söyle..."><button id="send">➤</button></div></div>
<script>
let key=localStorage.getItem('quartz_mobile_token')||'',refreshTimer=null;const $=id=>document.getElementById(id);
if(location.search)history.replaceState({},'',location.pathname);
async function api(path,options={}){const headers={'Authorization':'Bearer '+key,'Content-Type':'application/json',...(options.headers||{})};const r=await fetch('/api/'+path,{...options,headers,cache:'no-store'});let data={};try{data=await r.json()}catch(_e){}if(r.status===401){$('login').classList.remove('hidden');throw Error('Cihaz anahtarı geçersiz')}if(!r.ok)throw Error(data.error||'İstek başarısız');return data}
function msg(text,kind='bot'){const d=document.createElement('div');d.className='msg '+kind;d.textContent=text;$('chat').appendChild(d);scrollTo(0,document.body.scrollHeight)}
function events(items=[]){for(const e of items){if(e.type==='confirmation'){const d=document.createElement('div');d.className='card confirm';d.textContent='Onay gerekli: '+(e.tools||[e.tool]).join(', ');const row=document.createElement('div');row.className='row';const yes=document.createElement('button');yes.textContent='Onayla';yes.onclick=()=>sendText('onayla '+e.code);const no=document.createElement('button');no.className='danger';no.textContent='İptal';no.onclick=()=>sendText('iptal');row.append(yes,no);d.append(row);$('chat').append(d)}else if(e.type==='screen_advice')msg('Ekran Rehberi: '+e.text)}}
async function refresh(){clearTimeout(refreshTimer);try{const h=await api('health');$('login').classList.add('hidden');$('loginError').textContent='';$('status').textContent='ÇEVRİMİÇİ';$('status').className='status on';const components=h.components||{};const llm=components.llm||{};$('provider').textContent=String(llm.provider||'—').toUpperCase();$('safe').textContent=components.safe_mode?'AÇIK':'KAPALI';try{const t=await api('tasks');$('tasks').textContent=Array.isArray(t)?t.length:'—'}catch(_e){$('tasks').textContent='—'}}catch(e){$('status').textContent='ÇEVRİMDIŞI';$('status').className='status';throw e}finally{refreshTimer=setTimeout(()=>refresh().catch(()=>{}),5000)}}
async function connect(){const button=$('connect');const candidate=$('token').value.trim();$('loginError').textContent='';if(!candidate){$('loginError').textContent='Cihaz anahtarını gir.';return}key=candidate;button.disabled=true;button.textContent='BAĞLANIYOR…';try{await api('health');localStorage.setItem('quartz_mobile_token',key);await refresh()}catch(e){localStorage.removeItem('quartz_mobile_token');$('loginError').textContent=e.message||'Bağlantı kurulamadı'}finally{button.disabled=false;button.textContent='BAĞLAN'}}
async function sendText(text){if(!text)return;msg(text,'user');$('message').value='';$('send').disabled=true;try{const r=await api('chat',{method:'POST',body:JSON.stringify({message:text})});events(r.ui_events);msg(r.data)}catch(e){msg(e.message,'bot')}finally{$('send').disabled=false}}
$('send').onclick=()=>sendText($('message').value.trim());$('message').onkeydown=e=>{if(e.key==='Enter')$('send').click()};$('connect').onclick=connect;$('token').onkeydown=e=>{if(e.key==='Enter')connect()};
if(key){$('token').value=key;refresh().catch(e=>{$('loginError').textContent=e.message})}else $('login').classList.remove('hidden');
</script></body></html>"""


class MobileGateway:
    def __init__(self, assistant, host="127.0.0.1", port=MOBILE_PORT, agent_chat=None):
        self.assistant = assistant
        # Callable returning the AgentChat service (the team conversation), or None.
        self._agent_chat = agent_chat
        self._pair = None  # [code, expires_at, failures]; one at a time, single use
        self._pair_lock = threading.Lock()
        self._voice_lock = threading.Lock()
        self._voice_history = []  # last spoken exchanges, memory only
        self._speech = None  # Piper on this computer, started on first use (22 Nov)
        self.host, self.port = host, port
        self._server = None
        self._attempts = defaultdict(deque)
        self._legacy_client_lock = threading.Lock()
        self._legacy_clients = {}  # client key -> last seen (API 6 apps send no X-Spes-Api header)
        saved = load_json(ACCESS_FILE, {})
        self.token = str(saved.get("token", "")) if isinstance(saved, dict) else ""
        if len(self.token) < 32:
            self.token = secrets.token_urlsafe(32)
            atomic_write_json(ACCESS_FILE, {"token": self.token, "created_at": time.time()})

    # -- team API for the Android app ------------------------------------
    def _chat(self):
        chat = self._agent_chat() if callable(self._agent_chat) else None
        if chat is None:
            raise LookupError("Ekip sohbeti henüz hazır değil")
        return chat

    def _security_high_alerts(self, chat, sec_after=None, sec_stream=None):
        """Conversation-independent high security alerts from Eos · Güvenlik (stream ID + durable seq)."""
        store = getattr(chat, "store", None)
        if store is None or not hasattr(store, "list") or not hasattr(store, "get"):
            return "", 0, []
        sec_id = None
        try:
            for item in store.list() or []:
                if isinstance(item, dict) and item.get("kind") == "security":
                    sec_id = item.get("id")
                    break
        except Exception:
            return "", 0, []
        if not sec_id:
            return "", 0, []
        stream_id = str(sec_id)
        try:
            sec_conv = store.get(sec_id) or {}
        except Exception:
            return stream_id, 0, []
        all_high = []
        last_sec_seq = 0
        for idx, msg in enumerate(sec_conv.get("messages") or []):
            meta = msg.get("metadata") or {}
            alert = meta.get("security_alert")
            if not isinstance(alert, dict) or alert.get("severity") != "high":
                continue
            seq = int(msg.get("sequence") or meta.get("sequence") or idx + 1)
            last_sec_seq = max(last_sec_seq, seq)
            all_high.append({
                "id": str(alert.get("id") or msg.get("id") or ""),
                "seq": seq,
                "severity": "high",
                "title": str(alert.get("title") or "Güvenlik uyarısı"),
                "text": str(msg.get("content") or "")[:4000],
                "actions": list(alert.get("actions") or []),
                "conversation_id": stream_id,
                "notify": str(meta.get("notify") or "call"),
            })
        if sec_after is None:
            return stream_id, last_sec_seq, all_high[-20:]
        # Stream recreated (new conversation id) or truncated: never drop new-generation alerts.
        stream_changed = (sec_stream is not None and str(sec_stream) != stream_id)
        if stream_changed or last_sec_seq < sec_after:
            effective_after = 0
        else:
            effective_after = sec_after
        alerts = [a for a in all_high if a["seq"] > effective_after]
        return stream_id, last_sec_seq, alerts

    LEGACY_CLIENT_TTL = 180.0  # old apps poll at least every ~25 s while watching

    def note_state_client(self, api_level, client_key):
        """Record who asked for /api/state. A request without ``X-Spes-Api >= 7`` is an old API 6 app.

        Every new request carries the header (alarm watcher, voice, UI), so a new app can never be
        mistaken for an old one; and a new app's request never clears an old app's record, which
        only expires when that old app has not been seen for ``LEGACY_CLIENT_TTL`` seconds.
        """
        if api_level >= 7:
            return False
        now = time.time()
        with self._legacy_client_lock:
            first_seen = client_key not in self._legacy_clients
            self._legacy_clients[client_key] = now
            for key in [k for k, seen in self._legacy_clients.items() if now - seen > self.LEGACY_CLIENT_TTL]:
                self._legacy_clients.pop(key, None)
        if first_seen:
            log.warning(
                "Legacy mobile client (API 6) is connected; it cannot raise high security alarms. "
                "Install the API 7 Android app on that phone."
            )
        return True

    def legacy_client_warning(self):
        """Upgrade warning while an API 6 app was seen within the last few minutes, else None."""
        now = time.time()
        with self._legacy_client_lock:
            active = any(now - seen <= self.LEGACY_CLIENT_TTL for seen in self._legacy_clients.values())
        if not active:
            return None
        return {
            "id": "mobile_apk_upgrade",
            "status": "warn",
            "min_api": 7,
            "summary_tr": "Telefondaki SpeS uygulaması eski sürüm (API 6); yüksek güvenlik alarmları için telefon uygulamasını güncelleyin.",
            "fix_tr": "Yeni SpeS Android APK (API 7) sürümünü telefona kurun.",
        }

    def with_upgrade_warning(self, health):
        """Add the upgrade warning to an environment-health dict (same merge for every desktop path)."""
        warn = self.legacy_client_warning()
        if not warn or not isinstance(health, dict):
            return health
        merged = dict(health)
        checks = [c for c in (merged.get("checks") or []) if not (isinstance(c, dict) and c.get("id") == warn["id"])]
        merged["checks"] = [warn] + checks
        if merged.get("status") in {None, "", "ok", "pass", "unknown"}:
            merged["status"] = "warn"
        return merged

    def snapshot(self, after=0, sec_after=None, sec_stream=None):
        """Active conversation, busy flag, messages newer than ``after``, and independent security alerts."""
        chat = self._chat()
        conv = chat.store.get_active() or {}
        turn = chat.poll_active() or {}
        messages = conv.get("messages") or []
        last_seq = 0
        rows = []
        for index, message in enumerate(messages):
            meta = message.get("metadata") or {}
            seq = int(message.get("sequence") or meta.get("sequence") or index + 1)
            last_seq = max(last_seq, seq)
            if after > 0 and seq <= after:
                continue
            sender = str(meta.get("sender") or message.get("sender") or message.get("role") or "")
            outcome = meta.get("outcome") or {}
            rows.append({
                "id": message.get("id"), "seq": seq, "role": message.get("role"), "sender": sender,
                "persona": PERSONA.get(sender.lower(), "SpeS" if sender.lower() in {"quartz", "bot", "assistant"} else ""),
                "step": meta.get("team_step"), "text": str(message.get("content") or "")[:4000],
                "model": str(meta.get("model") or ""),
                "report": bool(meta.get("report")),
                # Research cards (14 Nov): already bounded and http(s)-only on the host.
                "cards": [c for c in (meta.get("cards") or []) if isinstance(c, dict)][:12],
                # Eos's security alert: kept on messages when viewing Eos · Güvenlik directly.
                "alert": ({k: meta["security_alert"].get(k) for k in ("id", "severity", "title", "actions")}
                          if isinstance(meta.get("security_alert"), dict) else None),
                **({"notify": meta["notify"]} if meta.get("notify") else {}),
                "attachments": [str(a.get("name") or "") for a in (meta.get("attachments") or []) if isinstance(a, dict)][:10],
                "memory": ("saved" if (meta.get("memory") or {}).get("saved") else
                           "secret" if (meta.get("memory") or {}).get("reason") == "secret" else ""),
                "failed": meta.get("status") == "failed" or bool(meta.get("error")) or outcome.get("goal_verdict") == "FAILED",
            })
        if after <= 0:
            rows = rows[-MAX_MESSAGES:]
        security_stream_id, security_last_seq, security_alerts = self._security_high_alerts(
            chat, sec_after=sec_after, sec_stream=sec_stream,
        )
        progress = turn.get("agent_progress") or {}
        working = sorted(a for a, v in progress.items() if isinstance(v, dict) and v.get("status") in {"running", "working", "started"})
        return {"conversation": {"id": conv.get("id"), "title": conv.get("title") or "Sohbet",
                                 "space": conv.get("space") or "work"},
                "mode": conv.get("agent") or "collaboration", "working": [PERSONA.get(a, a) for a in working],
                "busy": bool(turn.get("active")), "status": turn.get("status") or "idle",
                "progress": str((turn.get("metadata") or {}).get("progress_step") or ""),
                "last_seq": last_seq, "messages": rows,
                "min_security_api": 7,
                "security_upgrade_required": False,
                "security_stream_id": security_stream_id,
                "security_last_seq": security_last_seq, "security_alerts": security_alerts}

    def wait_snapshot(self, after=0, wait=0.0, sec_after=None, sec_stream=None):
        """Long poll: return as soon as a newer message, busy change or new high security alert arrives."""
        first = self.snapshot(after, sec_after=sec_after, sec_stream=sec_stream)
        has_new_alert = (sec_after is not None and bool(first["security_alerts"]))
        deadline = time.time() + max(0.0, min(float(wait), 25.0))
        while time.time() < deadline and not first["messages"] and not has_new_alert:
            time.sleep(.2)
            current = self.snapshot(after, sec_after=sec_after, sec_stream=sec_stream)
            sec_woke = (sec_after is not None and bool(current["security_alerts"]))
            if current["messages"] or current["busy"] != first["busy"] or sec_woke:
                return current
        return first

    def send(self, message, conversation_id=None):
        # Read-only by construction: no write flag is ever passed on the phone path.
        result = self._chat().send_message(message, conversation_id=conversation_id or None)
        return {"conversation_id": (result or {}).get("conversation_id"), "accepted": True}

    def stop_work(self):
        return self._chat().cancel_active()

    def voice(self, text, front=None):
        """Voice mode: a fast spoken answer from the visible state, or the question goes to the team."""
        from core.voice_front import VoiceFront
        state = self.snapshot(0)
        cid = (state.get("conversation") or {}).get("id")
        with self._voice_lock:
            # Spoken exchanges of the last 10 minutes in this conversation (memory only).
            history = [h for h in self._voice_history if h["cid"] == cid and time.time() - h["at"] < 600]
        result = (front or VoiceFront()).answer(text, state, history)
        with self._voice_lock:
            if result.get("route") == "answered":
                history.append({"cid": cid, "at": time.time(), "q": text, "a": result["reply"]})
            self._voice_history = history[-3:]
        # Diagnosable fallback: route, reason and time only, never the question.
        log.info("Mobile voice route=%s reason=%s seconds=%s", result.get("route"), result.get("reason", ""),
                 result.get("seconds", ""))
        if result.get("route") == "answered":
            return {"route": "answered", "reply": result["reply"], "after": state["last_seq"]}
        self.send(text)
        return {"route": "team", "reply": "Ekibe soruyorum.", "after": state["last_seq"], "reason": result.get("reason")}

    def pairing_code(self):
        """Current six-digit pairing code; a new one once the old is used or expired."""
        with self._pair_lock:
            if not self._pair or self._pair[1] <= time.time():
                self._pair = [f"{secrets.randbelow(10 ** 6):06d}", time.time() + PAIR_TTL, 0]
            return self._pair[0], max(0, int(self._pair[1] - time.time()))

    def redeem_pairing(self, code):
        """Trade a valid pairing code for the device key exactly once."""
        code = str(code or "").strip()
        with self._pair_lock:
            if not self._pair or self._pair[1] <= time.time():
                self._pair = None
                return None
            if len(code) == 6 and secrets.compare_digest(code, self._pair[0]):
                self._pair = None
                return self.token
            self._pair[2] += 1
            if self._pair[2] >= PAIR_MAX_FAILURES:
                self._pair = None
            return None

    # -- desktop features for the app (v0.2) ---------------------------------
    @staticmethod
    def _evidence(messages):
        """Host-observed changes and checks only (metadata.host_evidence), like the desktop work panel."""
        changes, checks = {}, []
        for index, message in enumerate(messages):
            meta = message.get("metadata") or {}
            ev = meta.get("host_evidence")
            if not isinstance(ev, dict):
                continue
            sender = str(meta.get("sender") or message.get("sender") or "").lower()
            who = PERSONA.get(sender, "SpeS")
            seq = int(message.get("sequence") or meta.get("sequence") or index + 1)
            files = [str(f) for f in ev.get("files_changed") or []][:50]
            for name in files:
                changes[name] = {"file": name, "persona": who, "seq": seq}
            status = (ev.get("source_validation") or {}).get("status")
            verdict = (meta.get("outcome") or {}).get("goal_verdict")
            if status or verdict or ev.get("agent_tests"):
                from core.test_evidence import evidence_label
                tone, label = evidence_label(ev, meta.get("outcome"))
                checks.append({"label": label, "tone": tone, "persona": who, "seq": seq, "files": len(files)})
        return {"changes": list(changes.values())[-50:], "checks": checks[-30:]}

    def overview(self):
        """Everything the app's Team and Work tabs show; heavier than /api/state, fetched on demand."""
        chat = self._chat()
        status = chat.status()
        conv = status.get("active_conversation") or {}
        catalog = status.get("models") or {}
        selected = conv.get("models") or {}
        agents = {}
        for agent in ("claude", "codex", "antigravity"):
            entry = catalog.get(agent) or {}
            chosen = selected.get(agent) or {}
            agents[agent] = {
                "persona": PERSONA[agent],
                "model": chosen.get("model") or entry.get("default_model") or "",
                "effort": chosen.get("effort") or entry.get("default_effort") or "",
                "models": [str(m.get("id")) for m in entry.get("models") or [] if isinstance(m, dict) and m.get("id")][:30],
                "efforts": [str(e) for e in entry.get("efforts") or []][:10],
            }
        try:
            from core.agent_limits import snapshot as limits_snapshot
            limits = limits_snapshot()
        except Exception:
            limits = {}
        health = self.with_upgrade_warning(status.get("environment_health") or {})
        health_status = health.get("status") or "unknown"
        warnings = [{"title": str(c.get("summary_tr") or c.get("id") or ""), "fix": str(c.get("fix_tr") or "")}
                    for c in health.get("checks") or [] if isinstance(c, dict) and c.get("status") not in {"ok", "pass"}][:8]
        projects, project = [], {}
        try:
            registry = chat.agent_service.projects
            projects = [{"id": p.get("id"), "name": p.get("name")} for p in registry.list()][:50]
            pid = conv.get("project_id")
            project = next((p for p in projects if p["id"] == pid), {})
        except Exception:
            pass
        return {"mode": conv.get("agent") or "collaboration",
                "conversation": {"id": conv.get("id"), "title": conv.get("title") or "Sohbet", "space": conv.get("space") or "work"},
                "project": project, "projects": projects, "agents": agents, "limits": limits,
                "health": {"status": health_status, "warnings": warnings},
                "evidence": self._evidence(conv.get("messages") or [])}

    def conversations(self):
        chat = self._chat()
        active = (chat.store.get_active() or {}).get("id")
        items = sorted(chat.store.list(), key=lambda c: c.get("updated_at") or 0, reverse=True)[:60]
        return {"active": active, "items": [{"id": c.get("id"), "title": c.get("title") or "Sohbet", "agent": c.get("agent"),
                                             "updated_at": c.get("updated_at"), "project_id": c.get("project_id"),
                                             "space": c.get("space") or "work"} for c in items]}

    def act(self, action, body):
        """Settings the phone may change; none of them grants write access to a project."""
        chat = self._chat()
        if action == "forget":
            return chat.memory_forget(str(body.get("id") or ""))
        if action == "security":
            # One of an alert's own actions, by alert id; the host re-checks the exact target.
            return chat.security_act(str(body.get("id") or ""), str(body.get("action") or ""))
        if action == "new":
            # Sohbet or Workspace; a phone without the field opens a Workspace conversation as before.
            conv = chat.new_conversation(agent=str(body.get("agent") or "collaboration"), space=body.get("space"))
            return {"conversation_id": conv.get("id")}
        if action == "select":
            conv = chat.select_conversation(str(body.get("conversation_id") or ""))
            return {"conversation_id": (conv or {}).get("id") if isinstance(conv, dict) else body.get("conversation_id")}
        active = chat.store.get_active().get("id")
        if action == "mode":
            chat.set_agent(active, str(body.get("agent") or ""))
            return {"mode": body.get("agent")}
        if action == "model":
            result = chat.set_agent_model(active, str(body.get("agent") or ""), model=body.get("model") or None,
                                          effort=body.get("effort") or None)
            return {"selection": result.get("selection")}
        if action == "project":
            conv = chat.switch_project(str(body.get("project_id") or ""))
            return {"conversation_id": (conv or {}).get("id") if isinstance(conv, dict) else None}
        raise ValueError("Bilinmeyen işlem")

    def access_info(self):
        code, expires_in = self.pairing_code()
        return {"local_url": f"http://{self.host}:{self.port}", "token": self.token,
                "pairing_code": code, "pairing_expires_in": expires_in,
                "tailscale_command": f"tailscale serve --bg http://127.0.0.1:{self.port}"}

    def start(self):
        gateway = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "SpeSMobile/2"
            def log_message(self, _format, *_args):
                return
            def _json(self, status, value):
                raw = json.dumps(value, ensure_ascii=False).encode()
                self.send_response(status); self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw))); self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(raw)
            def _authorized(self):
                address = self.client_address[0]; now = time.time(); attempts = gateway._attempts[address]
                while attempts and attempts[0] < now - 60: attempts.popleft()
                supplied = self.headers.get("Authorization", "").removeprefix("Bearer ")
                valid = secrets.compare_digest(supplied, gateway.token)
                if not valid: attempts.append(now)
                return valid and len(attempts) < 12
            def do_GET(self):
                path = urlparse(self.path).path
                if path == "/":
                    raw = _HTML.encode(); self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(raw))); self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(raw); return
                if not self._authorized(): self._json(401, {"error": "Yetkisiz erişim"}); return
                if path == "/api/health": self._json(200, {"components": gateway.assistant.health_status()}); return
                if path == "/api/tasks": self._json(200, gateway.assistant.list_tasks()); return
                if path == "/api/ping": self._json(200, {"app": "SpeS", "api": 7, "min_security_api": 7, "speech": gateway.speech().available()}); return
                if path in ("/api/overview", "/api/conversations", "/api/memory"):
                    try: self._json(200, gateway.overview() if path == "/api/overview" else
                                    gateway.conversations() if path == "/api/conversations" else {"items": gateway._chat().memory_list()})
                    except LookupError as exc: self._json(503, {"error": str(exc)})
                    except Exception: log.exception("Mobile %s failed", path); self._json(500, {"error": "Bilgi okunamadı"})
                    return
                if path == "/api/state":
                    query = parse_qs(urlparse(self.path).query)
                    try:
                        after = int((query.get("after") or ["0"])[0]); wait = float((query.get("wait") or ["0"])[0])
                        raw_sec = (query.get("sec_after") or [None])[0]
                        sec_after = int(raw_sec) if raw_sec is not None else None
                        sec_stream = (query.get("sec_stream") or [None])[0]
                        try: api_level = int(self.headers.get("X-Spes-Api", "0") or 0)
                        except ValueError: api_level = 0
                        client_key = f"{self.client_address[0]}|{self.headers.get('User-Agent', '')[:80]}"
                        legacy = gateway.note_state_client(api_level, client_key)
                        body = gateway.wait_snapshot(after, wait, sec_after=sec_after, sec_stream=sec_stream)
                        if legacy: body["security_upgrade_required"] = True
                        self._json(200, body)
                    except ValueError: self._json(400, {"error": "Geçersiz sorgu"})
                    except LookupError as exc: self._json(503, {"error": str(exc)})
                    except Exception: log.exception("Mobile state failed"); self._json(500, {"error": "Durum okunamadı"})
                    return
                self._json(404, {"error": "Bulunamadı"})
            def do_POST(self):
                if urlparse(self.path).path == "/api/pair":
                    address = self.client_address[0]; now = time.time(); attempts = gateway._attempts[address]
                    while attempts and attempts[0] < now - 60: attempts.popleft()
                    if len(attempts) >= 12: self._json(429, {"error": "Çok fazla deneme; bir dakika bekleyin"}); return
                    try:
                        length = int(self.headers.get("Content-Length", "0"))
                        if length < 1 or length > 1024: raise ValueError
                        token = gateway.redeem_pairing(json.loads(self.rfile.read(length)).get("code"))
                    except (ValueError, AttributeError): token = None
                    if not token:
                        attempts.append(now); self._json(403, {"error": "Kod geçersiz veya süresi doldu"}); return
                    self._json(200, {"token": token, "app": "SpeS", "api": 2}); return
                if not self._authorized(): self._json(401, {"error": "Yetkisiz erişim"}); return
                path = urlparse(self.path).path
                if path == "/api/stop":
                    try: self._json(200, {"data": gateway.stop_work()})
                    except LookupError as exc: self._json(503, {"error": str(exc)})
                    except Exception: log.exception("Mobile stop failed"); self._json(500, {"error": "Durdurma iletilemedi"})
                    return
                if path.startswith("/api/act/"):
                    try:
                        length = int(self.headers.get("Content-Length", "0"))
                        if length < 0 or length > 4096: raise ValueError("Geçersiz istek boyutu")
                        body = json.loads(self.rfile.read(length) or b"{}") if length else {}
                        if not isinstance(body, dict): raise ValueError("Geçersiz istek")
                        self._json(200, gateway.act(path.rsplit("/", 1)[-1], body))
                    except (ValueError, KeyError) as exc: self._json(400, {"error": str(exc) or "Geçersiz istek"})
                    except LookupError as exc: self._json(503, {"error": str(exc)})
                    except RuntimeError as exc: self._json(409, {"error": str(exc)})
                    except Exception: log.exception("Mobile action failed"); self._json(500, {"error": "İşlem yapılamadı"})
                    return
                if path == "/api/voice":
                    try:
                        length = int(self.headers.get("Content-Length", "0"))
                        if length < 1 or length > 8192: raise ValueError("Geçersiz istek boyutu")
                        text = str(json.loads(self.rfile.read(length)).get("text", "")).strip()
                        if not text: raise ValueError("Boş soru")
                        self._json(200, gateway.voice(text))
                    except ValueError as exc: self._json(400, {"error": str(exc)})
                    except PermissionError as exc: self._json(403, {"error": str(exc)})
                    except LookupError as exc: self._json(503, {"error": str(exc)})
                    except RuntimeError as exc: self._json(409, {"error": str(exc)})
                    except Exception: log.exception("Mobile voice failed"); self._json(500, {"error": "Sesli istek yapılamadı"})
                    return
                if path == "/api/speech":
                    try:
                        length = int(self.headers.get("Content-Length", "0"))
                        if length < 1 or length > 16384: raise ValueError("Geçersiz istek boyutu")
                        raw = gateway.speech().synthesize(str(json.loads(self.rfile.read(length)).get("text", "")))
                        self.send_response(200); self.send_header("Content-Type", "audio/wav")
                        self.send_header("Content-Length", str(len(raw))); self.send_header("Cache-Control", "no-store")
                        self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(raw)
                    except ValueError as exc: self._json(400, {"error": str(exc)})
                    except LookupError as exc: self._json(503, {"error": str(exc)})
                    except Exception: log.exception("Mobile speech failed"); self._json(500, {"error": "Ses üretilemedi"})
                    return
                if path == "/api/send":
                    try:
                        length = int(self.headers.get("Content-Length", "0"))
                        if length < 1 or length > 65536: raise ValueError("Geçersiz istek boyutu")
                        body = json.loads(self.rfile.read(length))
                        message = str(body.get("message", "")).strip()
                        if not message: raise ValueError("Mesaj boş")
                        self._json(200, gateway.send(message, body.get("conversation_id")))
                    except ValueError as exc: self._json(400, {"error": str(exc)})
                    except PermissionError as exc: self._json(403, {"error": str(exc)})
                    except LookupError as exc: self._json(503, {"error": str(exc)})
                    except RuntimeError as exc: self._json(409, {"error": str(exc)})
                    except Exception: log.exception("Mobile send failed"); self._json(500, {"error": "Mesaj iletilemedi"})
                    return
                if path != "/api/chat": self._json(404, {"error": "Bulunamadı"}); return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 1 or length > 65536: raise ValueError("Geçersiz istek boyutu")
                    message = str(json.loads(self.rfile.read(length)).get("message", "")).strip()
                    if not message: raise ValueError("Mesaj boş")
                    answer = gateway.assistant.chat(message)
                    self._json(200, {"data": answer, "ui_events": gateway.assistant.drain_ui_events()})
                except ValueError as exc: self._json(400, {"error": str(exc)})
                except Exception: log.exception("Mobile request failed"); self._json(500, {"error": "SpeS isteği tamamlayamadı"})

        self._server = ThreadingHTTPServer((self.host, self.port), Handler)
        log.info("Mobile gateway listening locally on %s:%d", self.host, self.port)
        self._server.serve_forever(poll_interval=.5)

    def speech(self):
        """Piper voice for the phone (separate local process; never sends text anywhere)."""
        if self._speech is None:
            from core.piper_speech import PiperSpeech
            self._speech = PiperSpeech()
        return self._speech

    def stop(self):
        if self._speech is not None:
            try: self._speech.close()
            except Exception: log.warning("Piper did not close cleanly")
        if self._server:
            try:
                self._server.shutdown()
            finally:
                try:
                    self._server.server_close()
                except Exception:
                    pass
