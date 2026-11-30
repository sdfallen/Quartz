"""Dilim C regression tests (30 Nov 2026): card action error handling, button unlock, host sync."""
from __future__ import annotations

import json
import subprocess
import unittest

from ui.js_messages import JAVASCRIPT as MESSAGES_JS


def _run_messages_js(test_body: str) -> dict:
    """Run ui/js_messages.py in Node with a minimal DOM + mock pywebview bridge."""
    harness = r"""
function makeEl(id = '', tag = 'div') {
  const classes = new Set();
  const attrs = new Map();
  const el = {
    id, tagName: tag.toUpperCase(),
    dataset: {}, style: {}, value: '', textContent: '', hidden: false, disabled: false,
    title: '', type: '', className: '',
    get innerHTML() { return ''; },
    set innerHTML(v) { if (v === '') el.children = []; },
    children: [],
    classList: {
      add(c) { classes.add(c); },
      remove(c) { classes.delete(c); },
      toggle(c, force) { const on = force === undefined ? !classes.has(c) : !!force; if (on) classes.add(c); else classes.delete(c); return on; },
      contains(c) { return classes.has(c); },
    },
    setAttribute(k, v) { attrs.set(k, String(v)); },
    getAttribute(k) { return attrs.get(k) ?? null; },
    removeAttribute(k) { attrs.delete(k); },
    addEventListener() {},
    append(...nodes) { for (const n of nodes) if (n) el.children.push(n); },
    appendChild(n) { if (n) el.children.push(n); return n; },
    replaceChildren(...nodes) { el.children = nodes.filter(Boolean); },
    remove() { el._removed = true; },
    querySelectorAll(sel) {
      const out = [];
      const walk = (node) => {
        for (const c of (node.children || [])) {
          if (c._removed) continue;
          if (sel === 'button' && c.tagName === 'BUTTON') out.push(c);
          else if (sel.startsWith('.') && String(c.className || '').split(/\s+/).includes(sel.slice(1))) out.push(c);
          walk(c);
        }
      };
      walk(el);
      return out;
    },
    querySelector(sel) { return el.querySelectorAll(sel)[0] || null; },
    closest() { return null; },
  };
  return el;
}

const taskList = makeEl('taskList');
const logBox = makeEl('logBox');
const clockEl = null;
const uptimeEl = null;
const chatEl = makeEl('chat');
const logs = [];
global.setInterval = () => 0;
const elements = new Map([['taskList', taskList], ['logBox', logBox]]);
global.document = {
  body: makeEl('body', 'body'),
  getElementById(id) { return elements.get(id) || null; },
  createElement(tag) { return makeEl('', tag); },
  createTextNode(t) { return { textContent: String(t), children: [] }; },
  addEventListener() {},
};
global.window = { pywebview: { api: {} }, addEventListener() {} };
let currentConvId = 'conv-1';
let hostReloads = 0;
let taskPolls = 0;
async function loadActiveConversation() { hostReloads++; return true; }
async function pollTasks() { taskPolls++; }
function setThinking() {}
function renderUiEvents() {}

// --- Load real ui/js_messages.py ---
""" + MESSAGES_JS + "\n\n(async () => {\n" + test_body + "\n})().catch(e => { console.error(e && e.stack || e); process.exit(1); });\n"
    done = subprocess.run(["node", "-"], input=harness, capture_output=True, text=True, encoding="utf-8", timeout=15)
    if done.returncode != 0:
        raise AssertionError(f"Node JS harness failed (exit {done.returncode}):\nSTDOUT:\n{done.stdout}\nSTDERR:\n{done.stderr}")
    lines = [ln for ln in done.stdout.splitlines() if ln.strip()]
    return json.loads(lines[-1])


class CardActionErrorTests(unittest.TestCase):
    def test_c1_long_job_stop_rejection_unlocks_button_shows_feedback_and_refreshes_host(self):
        out = _run_messages_js(r"""
window.pywebview.api.job_control = async () => { throw new Error('Köprü koptu'); };
const bubble = makeEl('', 'div');
renderMessageBody(bubble, 'İş sürüyor', { role: 'assistant', sender: 'antigravity', metadata: { long_job: 'job-1' } });
const stopBtn = bubble.querySelectorAll('button').find(b => b.textContent === 'Durdur');
let threw = false;
try { await stopBtn.onclick(); } catch (_) { threw = true; }
const texts = bubble.querySelectorAll('.security-note').map(n => n.textContent).join(' ');
console.log(JSON.stringify({ threw, disabled: stopBtn.disabled, hostReloads, texts, logs }));
""")
        self.assertFalse(out["threw"])
        self.assertFalse(out["disabled"])
        self.assertGreaterEqual(out["hostReloads"], 1)
        self.assertTrue(out["texts"] or any("Köprü" in x or "durdur" in x.lower() for x in out["logs"]))

    def test_c2_security_card_bridge_error_unlocks_actions_refreshes_host_and_never_retries(self):
        out = _run_messages_js(r"""
let actCalls = 0;
window.pywebview.api.security_act = async () => { actCalls++; throw new Error('Köprü koptu'); };
const bubble = makeEl('', 'div');
renderMessageBody(bubble, 'Şüpheli süreç', {
  role: 'assistant', sender: 'antigravity',
  metadata: { security_alert: { id: 'al-1', severity: 'high', title: 'Test', actions: ['stop', 'ignore'], expires: 0 } },
});
const btns = bubble.querySelectorAll('button');
let threw = false;
try { await btns[0].onclick(); } catch (_) { threw = true; }
const note = bubble.querySelector('.security-note')?.textContent || '';
console.log(JSON.stringify({ threw, actCalls, allEnabled: btns.every(b => !b.disabled), hostReloads, note }));
""")
        self.assertFalse(out["threw"])
        self.assertEqual(out["actCalls"], 1)  # never auto-retried
        self.assertTrue(out["allEnabled"])
        self.assertGreaterEqual(out["hostReloads"], 1)
        self.assertTrue(bool(out["note"]))

    def test_c3_skill_override_rejection_unlocks_button_shows_card_note_and_refreshes_host(self):
        out = _run_messages_js(r"""
window.pywebview.api.skill_override = async () => { throw new Error('Bağlantı hatası'); };
const bubble = makeEl('', 'div');
renderMessageBody(bubble, 'Ekip itiraz etti', {
  role: 'assistant', sender: 'claude',
  metadata: { skill_override: { id: 'ov-1' } },
});
const btn = bubble.querySelector('button');
let threw = false;
try { await btn.onclick(); } catch (_) { threw = true; }
const note = bubble.querySelector('.security-note')?.textContent || '';
console.log(JSON.stringify({ threw, disabled: btn.disabled, hostReloads, note }));
""")
        self.assertFalse(out["threw"])
        self.assertFalse(out["disabled"])
        self.assertGreaterEqual(out["hostReloads"], 1)
        self.assertTrue(bool(out["note"]))

    def test_c4_report_open_page_and_open_folder_rejection_unlock_buttons_and_report_error(self):
        out = _run_messages_js(r"""
window.pywebview.api.job_control = async () => { throw new Error('Ağ koptu'); };
const bubble = makeEl('', 'div');
renderMessageBody(bubble, 'Rapor hazır', {
  role: 'assistant', sender: 'antigravity',
  metadata: { long_job: 'job-2', report: true, has_web_page: true },
});
const pageBtn = bubble.querySelectorAll('button').find(b => b.textContent === 'Sayfayı aç');
const folderBtn = bubble.querySelectorAll('button').find(b => b.textContent === 'Klasörü aç');
let threw = false;
try { await pageBtn.onclick(); await folderBtn.onclick(); } catch (_) { threw = true; }
const note = bubble.querySelector('.security-note')?.textContent || '';
console.log(JSON.stringify({ threw, pageDisabled: pageBtn.disabled, folderDisabled: folderBtn.disabled, note, logs }));
""")
        self.assertFalse(out["threw"])
        self.assertFalse(out["pageDisabled"])
        self.assertFalse(out["folderDisabled"])
        self.assertTrue(bool(out["note"]))

    def test_c5_task_cancel_error_shows_reason_on_row_and_refreshes_tasks(self):
        out = _run_messages_js(r"""
const liveTasks = [{ id: 't1', title: 'Örnek görev', status: 'running', steps: [{ status: 'running' }] }];
pollTasks = async () => { taskPolls++; renderTasks(liveTasks); };
window.pywebview.api.cancel_task = async () => ({ status: 'error', data: 'Görev zaten tamamlandı' });
renderTasks(liveTasks);
const cancelBtn = taskList.children[0].querySelector('button');
let threw = false;
try { await cancelBtn.onclick(); } catch (_) { threw = true; }
const row = taskList.children[0];
const rowText = row.children.map(c => c.textContent).join(' ');
console.log(JSON.stringify({ threw, disabled: row.querySelector('button').disabled, taskPolls, rowText }));
""")
        self.assertFalse(out["threw"])
        self.assertFalse(out["disabled"])
        self.assertGreaterEqual(out["taskPolls"], 1)
        self.assertIn("Görev zaten tamamlandı", out["rowText"])

    def test_c1_c2_c3_ipc_resolved_timeout_refreshes_host_translates_turkish_and_survives_rerender(self):
        out = _run_messages_js(r"""
let calls = { job: 0, sec: 0, skill: 0 };
window.pywebview.api.job_control = async () => { calls.job++; return { status: 'error', data: 'timed out' }; };
window.pywebview.api.security_act = async () => { calls.sec++; return { status: 'error', data: 'timed out' }; };
window.pywebview.api.skill_override = async () => { calls.skill++; return { status: 'error', data: 'timed out' }; };

let currentRender = null;
loadActiveConversation = async () => {
  hostReloads++;
  if (currentRender) currentRender();
  return true;
};

// 1. Long job Stop with resolved ipc_send timeout + real re-render
let jobBubble = makeEl('', 'div');
const jobMsg = { role: 'assistant', sender: 'antigravity', metadata: { long_job: 'job-t' } };
currentRender = () => { jobBubble = makeEl('', 'div'); renderMessageBody(jobBubble, 'İş sürüyor', jobMsg); };
currentRender();
await jobBubble.querySelectorAll('button').find(b => b.textContent === 'Durdur').onclick();
const jobNoteAfter = jobBubble.querySelector('.security-note')?.textContent || '';

// 2. Security card with resolved ipc_send timeout + real re-render (host not yet applied)
let secBubble = makeEl('', 'div');
const secMsg = { role: 'assistant', sender: 'antigravity', metadata: { security_alert: { id: 'al-t', severity: 'high', title: 'Test', actions: ['stop'], expires: 0 } } };
currentRender = () => { secBubble = makeEl('', 'div'); renderMessageBody(secBubble, 'Uyarı', secMsg); };
currentRender();
await secBubble.querySelector('button').onclick();
const secNoteAfter = secBubble.querySelector('.security-note')?.textContent || '';

// 3. Skill override with resolved ipc_send timeout + real re-render
let skillBubble = makeEl('', 'div');
const skillMsg = { role: 'assistant', sender: 'claude', metadata: { skill_override: { id: 'ov-t' } } };
currentRender = () => { skillBubble = makeEl('', 'div'); renderMessageBody(skillBubble, 'İtiraz', skillMsg); };
currentRender();
await skillBubble.querySelector('button').onclick();
const skillNoteAfter = skillBubble.querySelector('.security-note')?.textContent || '';

// 4. Host already applied action before re-render -> resolved card replaces buttons cleanly
let secResolved = makeEl('', 'div');
currentRender = () => {
  secResolved = makeEl('', 'div');
  renderMessageBody(secResolved, 'Süreç durduruldu.', { role: 'assistant', sender: 'antigravity', metadata: { security_result: { ok: true } } });
};
const secBubble2 = makeEl('', 'div');
renderMessageBody(secBubble2, 'Uyarı 2', { role: 'assistant', sender: 'antigravity', metadata: { security_alert: { id: 'al-t2', severity: 'high', title: 'Test', actions: ['stop'], expires: 0 } } });
await secBubble2.querySelector('button').onclick();
const resolvedText = secResolved.children.map(c => c.textContent).join(' ');

console.log(JSON.stringify({ calls, hostReloads, jobNoteAfter, secNoteAfter, skillNoteAfter, resolvedText }));
""")
        self.assertEqual(out["calls"], {"job": 1, "sec": 2, "skill": 1})  # zero auto-retries
        self.assertEqual(out["hostReloads"], 4)
        for note in (out["jobNoteAfter"], out["secNoteAfter"], out["skillNoteAfter"]):
            self.assertNotIn("timed out", note)
            self.assertIn("belirsiz", note.lower())
        self.assertIn("Süreç durduruldu", out["resolvedText"])

    def test_c_error_text_matches_actual_refresh_outcome_ok_failed_and_none(self):
        out = _run_messages_js(r"""
window.pywebview.api.job_control = async () => ({ status: 'error', data: 'timed out' });
// 1. Refresh succeeds -> says 'yeniden okundu' on live re-rendered card in chatEl
let bOk = makeEl('', 'div');
const msgOk = { role: 'assistant', sender: 'antigravity', metadata: { long_job: 'job-ok' } };
loadActiveConversation = async () => {
  bOk = makeEl('', 'div');
  chatEl.replaceChildren(bOk);
  renderMessageBody(bOk, 'İş', msgOk);
  return true;
};
chatEl.replaceChildren(bOk);
renderMessageBody(bOk, 'İş', msgOk);
await bOk.querySelectorAll('button').find(b => b.textContent === 'Durdur').onclick();
const textOk = bOk.querySelector('.security-note')?.textContent || '';

// 2. Refresh fails (returns false) -> says 'okunamadı', NOT 'yeniden okundu'
const bFail = makeEl('', 'div');
const msgFail = { role: 'assistant', sender: 'antigravity', metadata: { long_job: 'job-fail' } };
loadActiveConversation = async () => false;
chatEl.replaceChildren(bFail);
renderMessageBody(bFail, 'İş', msgFail);
await bFail.querySelectorAll('button').find(b => b.textContent === 'Durdur').onclick();
const textFail = bFail.querySelector('.security-note')?.textContent || '';

// 3. Report open_folder (no host refresh): host actually opens folder, then reply times out
const openedFolders = [];
window.pywebview.api.job_control = async (id, action) => {
  if (action === 'open_folder') { openedFolders.push(id); return { status: 'error', data: 'timed out' }; }
  return { status: 'error', data: 'Klasör bulunamadı' };
};
const bNone = makeEl('', 'div');
const msgNone = { role: 'assistant', sender: 'antigravity', metadata: { long_job: 'job-none', report: true, has_web_page: true } };
let noneReloads = 0;
loadActiveConversation = async () => { noneReloads++; return true; };
chatEl.replaceChildren(bNone);
renderMessageBody(bNone, 'Rapor', msgNone);
await bNone.querySelectorAll('button').find(b => b.textContent === 'Klasörü aç').onclick();
const textNone = bNone.querySelector('.security-note')?.textContent || '';
await bNone.querySelectorAll('button').find(b => b.textContent === 'Sayfayı aç').onclick();
const textExplicitReject = bNone.querySelector('.security-note')?.textContent || '';

console.log(JSON.stringify({ textOk, textFail, textNone, textExplicitReject, openedFolders, noneReloads }));
""")
        self.assertIn("yeniden okundu", out["textOk"])
        self.assertIn("okunamadı", out["textFail"])
        self.assertNotIn("yeniden okundu", out["textFail"])
        self.assertEqual(out["noneReloads"], 0)
        self.assertEqual(out["openedFolders"], ["job-none"])
        self.assertEqual(out["textNone"], "Yanıt alınamadı. İşlem sonucu doğrulanamadı.")
        self.assertEqual(out["textExplicitReject"], "Klasör bulunamadı")


if __name__ == "__main__":
    unittest.main()
