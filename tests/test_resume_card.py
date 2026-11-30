"""Faz 3 acceptance tests (30 Nov 2026): 'Kaldığım yerden devam et' card & interrupted data job resume."""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import core.long_job as long_job
from core.agent_chat import AgentChatService
from core.long_job import JobError, JobLedger
from ui.js_chat import JAVASCRIPT as CHAT_JS


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_data_ledger(root: Path, project: Path, cid: str, *, auto_resume: bool = False, status: str = "running") -> JobLedger:
    spec = {
        "goal": "Satış CSV verilerini temizle ve özetle",
        "kind": "data",
        "conversation_id": cid,
        "project_path": str(project),
        "hours": 2.0,
        "auto_resume": auto_resume,
        "milestones": [
            {"title": "Ham veriyi temizle", "acceptance": "ozet.csv üretilmiş olmalı"},
            {"title": "Aylık özet raporunu üret", "acceptance": "aylik_rapor.csv üretilmiş olmalı"},
        ],
    }
    ledger = JobLedger.create(spec, root=root)
    with ledger._lock:
        ledger.data["status"] = status
        ledger.data["milestones"][0].update(
            status="done", verified=True, files=["ozet.csv"], attempts=1, commit=None,
        )
        ledger.data["milestones"][1].update(status="pending", attempts=0)
        ledger.save()
    return ledger


class ResumeCardAcceptanceTests(unittest.TestCase):
    def test_1_interrupted_data_job_resumes_from_step2_without_rerunning_step1(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            project = base / "veri-projesi"
            project.mkdir()
            jobs_root = base / "jobs"
            jobs_root.mkdir()
            # Step 1 output + unrelated index.html in the same project
            step1_csv = project / "ozet.csv"
            step1_csv.write_text("ay,toplam\nOcak,120\n", encoding="utf-8")
            step1_hash = _sha256(step1_csv)
            (project / "index.html").write_text("<h1>unrelated</h1>", encoding="utf-8")

            chat = AgentChatService(MagicMock(), base / "chats.json")
            self.addCleanup(chat._diagnostics.close)
            conv = chat.store.create("Veri Analizi", space="work")
            cid = conv["id"]

            ledger = _make_data_ledger(jobs_root, project, cid, auto_resume=False, status="running")
            job_id = ledger.data["id"]

            # Track exact executions across startup + repeated card reads + resume
            exec_counts = {"m1": 1, "m2": 0}  # m1 ran once before restart

            def fake_run_milestone(ledger_arg, milestone, writer, prompt):
                exec_counts[milestone["id"]] += 1
                out_csv = project / "aylik_rapor.csv"
                out_csv.write_text("ay,toplam\nOcak,120\nToplam,120\n", encoding="utf-8")
                return {"status": "completed", "files": [str(out_csv)], "summary": "Aylık rapor üretildi"}

            with patch.object(long_job, "jobs_root", return_value=jobs_root):
                # Fresh startup: auto_resume=False -> pauses without executing anything
                resumed_auto = chat.resume_jobs_at_startup()
                self.assertEqual(resumed_auto, [])
                self.assertEqual(exec_counts, {"m1": 1, "m2": 0})

                # Repeated read-only card reads never trigger execution
                card1 = chat.resume_card_snapshot()
                card2 = chat.resume_card_snapshot()
                self.assertEqual(card1, card2)
                self.assertEqual(exec_counts, {"m1": 1, "m2": 0})
                self.assertIsNotNone(card1)
                self.assertEqual(card1["job_id"], job_id)
                self.assertEqual(card1["conversation_id"], cid)
                self.assertEqual(card1["conversation_title"], "Veri Analizi")
                self.assertEqual(card1["project_name"], "veri-projesi")
                self.assertEqual(card1["last_verified_step"]["id"], "m1")
                self.assertEqual(card1["next_step"]["id"], "m2")
                self.assertEqual(card1["artifact"], "ozet.csv")  # NOT unrelated index.html!
                self.assertTrue(card1["can_resume"])
                self.assertEqual(card1["next_safe_action"], "resume")

                # Attach fake runner and click Resume (plus a rapid second click to test idempotency)
                job_obj = chat._jobs()[job_id]
                job_obj.run_milestone = fake_run_milestone
                job_obj.accept = lambda _l, _m, _w, _f, _c: {"ok": True, "by": "codex", "summary": "ok"}
                job_obj.launch = None

                chat.job_control(job_id, "resume")
                chat.job_control(job_id, "resume")  # second click must NOT start a second worker
                if job_obj.thread:
                    job_obj.thread.join(timeout=10)

                # Step 1 still 1 run (unchanged hash), Step 2 ran exactly once, same job_id, done!
                self.assertEqual(exec_counts, {"m1": 1, "m2": 1})
                self.assertEqual(_sha256(step1_csv), step1_hash)
                self.assertEqual((project / "aylik_rapor.csv").read_text(encoding="utf-8"), "ay,toplam\nOcak,120\nToplam,120\n")
                self.assertEqual(job_obj.ledger.data["id"], job_id)
                self.assertEqual(job_obj.ledger.data["status"], "done")
                # Once done and no other unfinished job exists, card disappears
                self.assertIsNone(chat.resume_card_snapshot())

    def test_2_artifact_filters_secrets_and_stale_click_refused_and_auto_resume_true_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            project = base / "proj"
            project.mkdir()
            jobs_root = base / "jobs"
            jobs_root.mkdir()
            (project / ".env").write_text("SECRET=1", encoding="utf-8")
            (project / "index.html").write_text("<h1>unrelated</h1>", encoding="utf-8")
            (project / "sonuc.csv").write_text("a,b\n1,2\n", encoding="utf-8")

            chat = AgentChatService(MagicMock(), base / "chats.json")
            self.addCleanup(chat._diagnostics.close)
            conv = chat.store.create("Test", space="work")
            cid = conv["id"]

            ledger = _make_data_ledger(jobs_root, project, cid, auto_resume=False, status="needs_user")
            with ledger._lock:
                ledger.data["milestones"][0]["files"] = [".env", "sonuc.csv"]
                ledger.save()

            with patch.object(long_job, "jobs_root", return_value=jobs_root):
                card = chat.resume_card_snapshot()
                self.assertEqual(card["artifact"], "sonuc.csv")  # .env & unrelated index.html excluded
                self.assertFalse(card["can_resume"])
                self.assertEqual(card["next_safe_action"], "open_chat")
                with self.assertRaises(JobError):
                    chat.job_control(ledger.data["id"], "resume")

                # Stopped / expired job refused too
                with ledger._lock:
                    ledger.data["stopped"] = True
                    ledger.save()
                self.assertIsNone(chat.resume_card_snapshot())
                with self.assertRaises(JobError):
                    chat.job_control(ledger.data["id"], "resume")

            # auto_resume=True still auto-resumes on startup
            ledger2 = _make_data_ledger(jobs_root, project, cid, auto_resume=True, status="running")
            self.assertEqual(long_job.resumable(ledger2, time.time()), "resume")

    def test_3_ui_resume_card_buttons_chat_select_and_stale_response_guard(self):
        harness = r"""
const elements = new Map();
function makeEl(id = '', tag = 'div') {
  const listeners = new Map();
  const classes = new Set();
  const el = {
    id, tagName: tag.toUpperCase(),
    dataset: {}, style: {}, value: '', textContent: '', hidden: false, disabled: false,
    className: '', children: [],
    classList: {
      add(c) { classes.add(c); }, remove(c) { classes.delete(c); },
      toggle(c, f) { const on = f === undefined ? !classes.has(c) : !!f; if (on) classes.add(c); else classes.delete(c); return on; },
      contains(c) { return classes.has(c); },
    },
    setAttribute() {}, getAttribute() { return null; }, removeAttribute() {},
    addEventListener(ev, fn) { if (!listeners.has(ev)) listeners.set(ev, []); listeners.get(ev).push(fn); },
    async trigger(ev) { for (const fn of (listeners.get(ev) || [])) await fn({ preventDefault(){}, target: el }); },
    append(...n) { el.children.push(...n); }, appendChild(n) { el.children.push(n); return n; },
    replaceChildren(...n) { el.children = [...n]; },
    querySelector() { return null; }, querySelectorAll() { return []; }, closest() { return null; }, focus() {},
  };
  if (id) elements.set(id, el);
  return el;
}
global.document = {
  body: makeEl('body', 'body'),
  documentElement: makeEl('html', 'html'),
  getElementById(id) { return elements.get(id) || makeEl(id); },
  createElement(tag) { return makeEl('', tag); },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.window = { pywebview: { api: {} }, addEventListener() {}, location: { origin: 'http://127.0.0.1:1' } };
global.setInterval = () => 0;
global.setTimeout = () => 0;
global.clearTimeout = () => {};
const chatEl = makeEl('chat');
const inputEl = makeEl('msgInput');
const sendBtn = makeEl('btnSend');
const cancelBtn = makeEl('btnCancel');
const mainAgentSelect = makeEl('mainAgentSelect');
const mainProjectSelect = makeEl('mainProjectSelect');
const chatConvTitle = makeEl('chatConvTitle');
const chatProjectTag = makeEl('chatProjectTag');
const writerBadge = makeEl('writerBadge');
const btnNewChat = makeEl('btnNewChat');
const btnAddProject = makeEl('btnAddProject');
const btnRemoveProject = makeEl('btnRemoveProject');
let currentConvId = 'c-other';
let thinking = false;
function isTransportError(s) { return /timed out|bağlantı/i.test(String(s || '')); }
function setThinking() {}
function logLine() {}
function appendMsg() {}
function renderMessageBody() {}
function renderAgentConnections() {}
function syncAgentUI() {}
function openModalOverlay() {}
function closeModalOverlay() {}
function deferred() { let res; const p = new Promise(r => { res = r; }); return { p, res }; }
""" + CHAT_JS + r"""
(async () => {
  let reloads = 0;
  loadActiveConversation = async () => { reloads++; return true; };
  const selected = [];
  const jobCalls = [];
  const dJob1 = deferred();
  window.pywebview.api.chat_select = async (cid) => { selected.push(cid); return { status: 'ok' }; };
  window.pywebview.api.job_control = (jid, act) => {
    jobCalls.push([jid, act]);
    if (jid === 'job-1' && act === 'resume') return dJob1.p;
    return Promise.resolve({ status: 'ok' });
  };

  renderResumeCard({
    job_id: 'job-1', conversation_id: 'conv-1', conversation_title: 'Veri Analizi',
    project_name: 'veri-projesi', goal: 'CSV özetle', status: 'paused',
    done_count: 1, total_count: 2,
    last_verified_step: { id: 'M1', title: 'Temizle' },
    next_step: { id: 'M2', title: 'Özetle' },
    artifact: 'ozet.csv', can_resume: true, next_safe_label: 'Kaldığı yerden devam et',
  });
  const scopeText = document.getElementById('resumeCardScope').textContent;
  const metaText = document.getElementById('resumeCardMeta').textContent;

  // Click Sohbeti aç -> calls chat_select('conv-1')
  await document.getElementById('resumeCardOpenChat').trigger('click');

  // Click Devam on job-1 (slow), then card updates to job-2 before job-1 resolves with error
  const pSlow = document.getElementById('resumeCardPrimary').trigger('click');
  renderResumeCard({
    job_id: 'job-2', conversation_id: 'conv-2', conversation_title: 'Yeni İş',
    project_name: 'proj2', goal: 'Yeni hedef', status: 'paused',
    done_count: 0, total_count: 1, last_verified_step: null, next_step: { id: 'M1', title: 'Başla' },
    artifact: null, can_resume: true, next_safe_label: 'Kaldığı yerden devam et',
  });
  dJob1.res({ status: 'error', data: 'Eski iş hatası' });
  await pSlow;
  const noteOnJob2 = document.getElementById('resumeCardNote').textContent;

  // Dismiss hides card without calling stop
  await document.getElementById('resumeCardDismiss').trigger('click');
  const hiddenAfterDismiss = document.getElementById('resumeCard').hidden;

  console.log(JSON.stringify({ scopeText, metaText, selected, jobCalls, noteOnJob2, hiddenAfterDismiss }));
})().catch(e => { console.error(e && e.stack || e); process.exit(1); });
"""
        done = subprocess.run(["node", "-"], input=harness, capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(done.returncode, 0, f"Node failed:\n{done.stdout}\n{done.stderr}")
        out = json.loads([ln for ln in done.stdout.splitlines() if ln.strip()][-1])
        self.assertEqual(out["scopeText"], "veri-projesi · Veri Analizi")
        self.assertIn("ozet.csv", out["metaText"])
        self.assertIn("Temizle", out["metaText"])
        self.assertEqual(out["selected"], ["conv-1"])
        self.assertEqual(out["jobCalls"], [["job-1", "resume"]])
        self.assertEqual(out["noteOnJob2"], "")  # stale error from job-1 did NOT pollute job-2
        self.assertTrue(out["hiddenAfterDismiss"])


if __name__ == "__main__":
    unittest.main()
