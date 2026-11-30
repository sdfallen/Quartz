"""Dilim A regression tests (30 Nov 2026): onboarding wizard agent selection and error handling."""
from __future__ import annotations

import json
import subprocess
import unittest

from ui.js_setup import JAVASCRIPT as SETUP_JS


def _run_setup_js(test_body: str) -> dict:
    """Run ui/js_setup.py in Node with a minimal auto-vivifying DOM + mock pywebview bridge."""
    harness = r"""
const elements = new Map();
function makeEl(id = '', tag = 'div') {
  const classes = new Set();
  const attrs = new Map();
  const listeners = new Map();
  const el = {
    id, tagName: tag.toUpperCase(),
    dataset: {}, style: {}, value: '', textContent: '', hidden: false, disabled: false,
    title: '', type: '', className: '',
    children: [],
    classList: {
      add(c) { classes.add(c); },
      remove(c) { classes.delete(c); },
      toggle(c, force) { const on = force === undefined ? !classes.has(c) : !!force; if (on) classes.add(c); else classes.delete(c); return on; },
      contains(c) { return classes.has(c); },
    },
    setAttribute(k, v) { attrs.set(k, String(v)); },
    getAttribute(k) { return attrs.get(k) ?? null; },
    addEventListener(ev, fn) { if (!listeners.has(ev)) listeners.set(ev, []); listeners.get(ev).push(fn); },
    click() { el._clicked = (el._clicked || 0) + 1; if (typeof el.onclick === 'function') return el.onclick(); },
    focus() {},
    append(...nodes) { for (const n of nodes) if (n) el.children.push(n); },
    appendChild(n) { if (n) el.children.push(n); return n; },
    replaceChildren(...nodes) { el.children = nodes.filter(Boolean); },
    querySelector() { return null; },
    querySelectorAll() { return []; },
  };
  if (id) elements.set(id, el);
  return el;
}

global.document = {
  body: makeEl('body', 'body'),
  getElementById(id) { return elements.get(id) || makeEl(id); },
  createElement(tag) { return makeEl('', tag); },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.window = { pywebview: { api: {} }, addEventListener() {} };
global.setTimeout = () => 0;
global.clearTimeout = () => {};

let syncedAgents = [];
let modalClosed = 0;
let loadedConv = 0;
function syncAgentUI(agent) { syncedAgents.push(agent); }
function openModalOverlay(el) { el.classList.add('show'); }
function closeModalOverlay(el) { modalClosed++; el.classList.remove('show'); }
async function loadActiveConversation() { loadedConv++; return true; }
function appendMsg() {}
const flush = () => new Promise(r => setImmediate(r));

// --- Load real ui/js_setup.py ---
""" + SETUP_JS + "\n\n(async () => {\n" + test_body + "\n})().catch(e => { console.error(e && e.stack || e); process.exit(1); });\n"
    done = subprocess.run(["node", "-"], input=harness, capture_output=True, text=True, encoding="utf-8", timeout=15)
    if done.returncode != 0:
        raise AssertionError(f"Node JS harness failed (exit {done.returncode}):\nSTDOUT:\n{done.stdout}\nSTDERR:\n{done.stderr}")
    lines = [ln for ln in done.stdout.splitlines() if ln.strip()]
    return json.loads(lines[-1])


class SetupWizardTests(unittest.TestCase):
    def test_a1_continue_selects_the_only_ready_provider_for_claude_codex_and_gemini(self):
        out = _run_setup_js(r"""
const chosen = {};
for (const [name, providers] of [
  ['only_claude', { claude: { ready: true }, codex: { ready: false }, gemini: { ready: false } }],
  ['only_codex',  { claude: { ready: false }, codex: { ready: true }, gemini: { ready: false } }],
  ['only_gemini', { claude: { ready: false }, codex: { ready: false }, gemini: { ready: true } }],
]) {
  let setTo = null;
  currentConvId = 'c1';
  syncedAgents = [];
  renderCliStatus({ providers, auto: { state: 'done' }, job: { state: 'idle' } });
  window.pywebview.api.onboarding_refresh = async () => ({ status: 'ok', data: { providers } });
  window.pywebview.api.chat_set_agent = async (_cid, agent) => { setTo = agent; return { status: 'ok' }; };
  await document.getElementById('cliContinue').onclick();
  chosen[name] = { setTo, synced: syncedAgents[0] || null };
}
console.log(JSON.stringify(chosen));
""")
        self.assertEqual(out["only_claude"], {"setTo": "claude", "synced": "claude"})
        self.assertEqual(out["only_codex"], {"setTo": "codex", "synced": "codex"})
        self.assertEqual(out["only_gemini"], {"setTo": "antigravity", "synced": "antigravity"})

    def test_a2_chat_set_agent_error_keeps_current_agent_and_shows_error(self):
        out = _run_setup_js(r"""
currentConvId = 'c1';
const providers = { claude: { ready: true }, codex: { ready: false }, gemini: { ready: false } };
document.getElementById('cliSetup').classList.add('show');
renderCliStatus({ providers, auto: { state: 'done' }, job: { state: 'idle' } });
window.pywebview.api.onboarding_refresh = async () => ({ status: 'ok', data: { providers } });
window.pywebview.api.chat_set_agent = async () => ({ status: 'error', data: 'Ajan değiştirilemedi' });
await document.getElementById('cliContinue').onclick();
console.log(JSON.stringify({
  syncedAgents,
  modalClosed,
  cliMessage: document.getElementById('cliMessage').textContent,
}));
""")
        self.assertEqual(out["syncedAgents"], [])
        self.assertEqual(out["modalClosed"], 0)
        self.assertIn("Ajan değiştirilemedi", out["cliMessage"])

    def test_a3_free_only_failure_keeps_wizard_open_and_offers_retry(self):
        out = _run_setup_js(r"""
document.getElementById('cliSetup').classList.add('show');
window.pywebview.api.onboarding_auto = async () => ({ status: 'error', data: 'Tercih kaydedilemedi' });
await document.getElementById('cliFree').onclick();
console.log(JSON.stringify({
  modalClosed,
  freeBtnDisabled: document.getElementById('cliFree').disabled,
  manageClicks: document.getElementById('btnFreeChatManage')._clicked || 0,
  cliMessage: document.getElementById('cliMessage').textContent,
}));
""")
        self.assertEqual(out["modalClosed"], 0)
        self.assertFalse(out["freeBtnDisabled"])
        self.assertEqual(out["manageClicks"], 0)
        self.assertIn("Tercih kaydedilemedi", out["cliMessage"])

    def test_a4_auto_continue_error_shows_status_and_allows_controlled_retry(self):
        out = _run_setup_js(r"""
let autoCalls = 0;
window.pywebview.api.onboarding_auto = async (action) => {
  autoCalls++;
  throw new Error('Ağ geçidi kapalı');
};
renderCliStatus({ providers: {}, auto_setup: { state: 'idle' }, job: { state: 'idle' } });
await flush();
await flush();
// A subsequent idle redraw (e.g. from poll timer) must NOT auto-retry 'continue'.
renderCliStatus({ providers: {}, auto_setup: { state: 'idle' }, job: { state: 'idle' } });
await flush();
await flush();
const afterRedraw = {
  autoCalls,
  autoContinueAsked,
  prepareHidden: document.getElementById('cliPrepare').hidden,
};
console.log(JSON.stringify(afterRedraw));
""")
        self.assertEqual(out["autoCalls"], 1)
        self.assertTrue(out["autoContinueAsked"])
        self.assertFalse(out["prepareHidden"])

    def test_a3_backend_forget_choice_raises_on_save_failure(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import core.auto_setup as auto_setup

        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "auto_setup.json"
            svc = auto_setup.AutoSetup(installer=None, state_path=state_file, resolve=lambda _t: "ok")
            svc._save({"consent": {"at": 1}})
            self.assertTrue(svc.consented())
            with patch.object(auto_setup, "atomic_write_json", side_effect=OSError("Disk salt okunur")):
                with self.assertRaises(OSError):
                    svc.forget_choice()
            # Old consent is still on disk because the write failed.
            self.assertTrue(svc.consented())

    def test_a5_prepare_and_stop_error_shown_near_button(self):
        out = _run_setup_js(r"""
window.pywebview.api.onboarding_auto = async (action) => ({ status: 'error', data: action === 'stop' ? 'Kurulum durdurulamadı' : 'Kurulum başlatılamadı' });
window.pywebview.api.onboarding_status = async () => ({ status: 'ok', data: { providers: {}, auto_setup: { state: 'running' }, job: { state: 'idle' } } });
await document.getElementById('cliAutoStop').onclick();
const stopMsg = document.getElementById('cliMessage').textContent + ' ' + document.getElementById('autoSetupActions').children.map(c => c.textContent).join(' ');
await document.getElementById('cliPrepare').onclick();
const prepMsg = document.getElementById('cliMessage').textContent + ' ' + document.getElementById('autoSetupActions').children.map(c => c.textContent).join(' ');
console.log(JSON.stringify({ stopMsg, prepMsg }));
""")
        self.assertIn("Kurulum durdurulamadı", out["stopMsg"])
        self.assertIn("Kurulum başlatılamadı", out["prepMsg"])


if __name__ == "__main__":
    unittest.main()
