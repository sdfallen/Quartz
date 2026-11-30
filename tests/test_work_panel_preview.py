"""Dilim B regression tests (30 Nov 2026): work panel races, error cleanup, # URLs, iframe clear, ZIP preview."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
import urllib.request
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

from core.agent_chat import AgentChatService
from core.local_preview import PreviewError, PreviewServers
from ui.js_preview import JAVASCRIPT as PREVIEW_JS


def _run_preview_js(test_body: str) -> dict:
    """Run ui/js_preview.py in Node with a minimal deterministic DOM + mock pywebview bridge."""
    harness = r"""
const elements = new Map();
function makeEl(id = '', tag = 'div') {
  const listeners = new Map();
  const classes = new Set();
  const attrs = new Map();
  const el = {
    id, tagName: tag.toUpperCase(),
    dataset: {}, style: {}, value: '', textContent: '', hidden: false,
    title: '', alt: '', type: '', className: '',
    children: [],
    classList: {
      add(c) { classes.add(c); },
      remove(c) { classes.delete(c); },
      toggle(c, force) {
        const on = force === undefined ? !classes.has(c) : !!force;
        if (on) classes.add(c); else classes.delete(c);
        return on;
      },
      contains(c) { return classes.has(c); },
    },
    setAttribute(k, v) { attrs.set(k, String(v)); if (k === 'src') el.src = String(v); },
    getAttribute(k) { return attrs.get(k) ?? null; },
    removeAttribute(k) { attrs.delete(k); if (k === 'src') delete el.src; },
    hasAttribute(k) { return attrs.has(k) || (k === 'src' && 'src' in el); },
    addEventListener(ev, fn) { if (!listeners.has(ev)) listeners.set(ev, []); listeners.get(ev).push(fn); },
    click() { if (typeof el.onclick === 'function') el.onclick(); (listeners.get('click') || []).forEach(fn => fn({preventDefault(){}})); },
    focus() {},
    append(...nodes) { el.children.push(...nodes); },
    replaceChildren(...nodes) { el.children = [...nodes]; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
  };
  if (id) elements.set(id, el);
  return el;
}

for (const id of [
  'previewPane', 'previewFrame', 'previewAddress', 'previewNote', 'btnPreview',
  'previewBar', 'btnPreviewReload', 'btnPreviewWindow', 'btnPreviewClose',
  'workFilesList', 'workViewer', 'workFilesCount', 'workChangesCount', 'workChecksCount',
  'workChangesList', 'workChecksList',
]) makeEl(id);

const body = makeEl('body', 'body');
global.document = {
  body,
  getElementById(id) { return elements.get(id) || null; },
  createElement(tag) { return makeEl('', tag); },
  addEventListener() {},
};
global.location = { origin: 'http://127.0.0.1:9999' };
global.window = {
  pywebview: { api: {} },
  addEventListener() {},
};
global.appendMessageText = (el, txt) => { el.textContent = String(txt); };
let currentConvId = 'conv-a';

const flush = () => new Promise(r => setImmediate(r));
function deferred() {
  let resolve, reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

// --- Load real ui/js_preview.py ---
""" + PREVIEW_JS + "\n\n(async () => {\n" + test_body + "\n})().catch(e => { console.error(e && e.stack || e); process.exit(1); });\n"
    done = subprocess.run(["node", "-e", harness], capture_output=True, text=True, encoding="utf-8", timeout=15)
    if done.returncode != 0:
        raise AssertionError(f"Node JS harness failed (exit {done.returncode}):\nSTDOUT:\n{done.stdout}\nSTDERR:\n{done.stderr}")
    lines = [ln for ln in done.stdout.splitlines() if ln.strip()]
    return json.loads(lines[-1])


class WorkPanelPreviewJsTests(unittest.TestCase):
    def test_b1_stale_file_list_response_is_discarded_after_conversation_switch(self):
        out = _run_preview_js(r"""
const dA = deferred(), dB = deferred();
window.pywebview.api.panel_result = (cid) => cid === 'conv-a' ? dA.promise : dB.promise;

currentConvId = 'conv-a';
const pA = refreshPanelFiles();
currentConvId = 'conv-b';
const pB = refreshPanelFiles();

dB.resolve({ status: 'ok', data: { project: ['b.py'], attachments: [], project_name: 'ProjB' } });
await pB;
dA.resolve({ status: 'ok', data: { project: ['a.py'], attachments: [], project_name: 'ProjA' } });
await pA;

const labels = elements.get('workFilesList').children.filter(c => c.className === 'work-file').map(c => c.textContent);
console.log(JSON.stringify({ labels }));
""")
        self.assertEqual(out["labels"], ["b.py"])

    def test_b2_stale_file_open_is_discarded_on_out_of_order_and_conv_switch(self):
        out = _run_preview_js(r"""
const d1 = deferred(), d2 = deferred(), dSwitch = deferred();
window.pywebview.api.panel_read = (cid, scope, path) => {
  if (path === 'first.txt') return d1.promise;
  if (path === 'second.txt') return d2.promise;
  return dSwitch.promise;
};
currentConvId = 'conv-a';
const p1 = openPanelFile('project', 'first.txt', '', 'first.txt');
const p2 = openPanelFile('project', 'second.txt', '', 'second.txt');
d2.resolve({ status: 'ok', data: { kind: 'text', name: 'second.txt', language: 'txt', text: 'SECOND' } });
await p2;
d1.resolve({ status: 'ok', data: { kind: 'text', name: 'first.txt', language: 'txt', text: 'FIRST' } });
await p1;
const afterOutOfOrder = elements.get('workViewer').children.map(c => c.textContent).join('|');

// Now open in conv-a, switch to conv-b before response arrives
window.pywebview.api.panel_result = async () => ({ status: 'ok', data: { project: [], attachments: [] } });
const p3 = openPanelFile('project', 'slow-a.txt', '', 'slow-a.txt');
currentConvId = 'conv-b';
await refreshPanelFiles();
dSwitch.resolve({ status: 'ok', data: { kind: 'text', name: 'slow-a.txt', language: 'txt', text: 'LEAKED_A' } });
await p3;
const afterSwitch = elements.get('workViewer').children.map(c => c.textContent).join('|');

console.log(JSON.stringify({ afterOutOfOrder, afterSwitch }));
""")
        self.assertIn("SECOND", out["afterOutOfOrder"])
        self.assertNotIn("FIRST", out["afterOutOfOrder"])
        self.assertNotIn("LEAKED_A", out["afterSwitch"])

    def test_b3_failed_file_list_on_switch_clears_old_buttons_and_shows_error(self):
        out = _run_preview_js(r"""
window.pywebview.api.panel_result = async (cid) => {
  if (cid === 'conv-a') return { status: 'ok', data: { project: ['old-a.py'], attachments: [], project_name: 'A' } };
  return { status: 'error', data: 'Sohbet okunamadı' };
};
currentConvId = 'conv-a';
await refreshPanelFiles();
currentConvId = 'conv-b';
await refreshPanelFiles();
const children = elements.get('workFilesList').children;
const buttons = children.filter(c => c.className === 'work-file').map(c => c.textContent);
const texts = children.map(c => c.textContent).join(' ');
console.log(JSON.stringify({ buttons, texts }));
""")
        self.assertEqual(out["buttons"], [])
        self.assertIn("okunamadı", out["texts"].lower())

    def test_b4_hash_filename_is_percent_encoded_in_preview_url(self):
        out = _run_preview_js(r"""
const checked = [];
window.pywebview.api.panel_result = async () => ({
  status: 'ok',
  data: {
    project: ['bölüm#1.html'],
    attachments: [],
    preview_base: 'http://127.0.0.1:45678/',
    open: { kind: 'web', file: 'bölüm#1.html', url: 'http://127.0.0.1:45678/b%C3%B6l%C3%BCm%231.html' },
  },
});
window.pywebview.api.preview_check_url = async (u) => { checked.push(u); return { status: 'ok', data: u }; };
window.pywebview.api.preview_frame_policy = async () => ({ status: 'ok', data: 'allowed' });

currentConvId = 'conv-a';
await openPanelFile('project', 'bölüm#1.html', '', 'bölüm#1.html');
console.log(JSON.stringify({ checked }));
""")
        self.assertEqual(out["checked"], ["http://127.0.0.1:45678/b%C3%B6l%C3%BCm%231.html"])

    def test_b5_invalid_url_clears_previous_working_iframe(self):
        out = _run_preview_js(r"""
window.pywebview.api.preview_check_url = async (u) => {
  if (u.startsWith('http://127.0.0.1:')) return { status: 'ok', data: u };
  return { status: 'error', data: 'Yalnız yerel adresler önizlenebilir' };
};
window.pywebview.api.preview_frame_policy = async () => ({ status: 'ok', data: 'allowed' });

await openPreview('http://127.0.0.1:5000/app');
const beforeHidden = elements.get('previewFrame').hidden;
const beforeSrc = elements.get('previewFrame').src || null;

await openPreview('https://example.com/bad');
const afterHidden = elements.get('previewFrame').hidden;
const afterSrc = elements.get('previewFrame').src || null;
const noteTone = elements.get('previewNote').dataset.tone || '';
const noteText = elements.get('previewNote').textContent;

console.log(JSON.stringify({ beforeHidden, beforeSrc, afterHidden, afterSrc, noteTone, noteText }));
""")
        self.assertFalse(out["beforeHidden"])
        self.assertEqual(out["beforeSrc"], "http://127.0.0.1:5000/app")
        self.assertTrue(out["afterHidden"])
        self.assertIsNone(out["afterSrc"])
        self.assertEqual(out["noteTone"], "error")

    def test_b6_js_zip_attachment_lists_entries_and_opens_selected_file(self):
        out = _run_preview_js(r"""
const calls = [];
window.pywebview.api.panel_read = async (cid, scope, path, batch) => {
  calls.push({ scope, path, batch });
  if (path.endsWith('/')) {
    return {
      status: 'ok',
      data: {
        kind: 'archive', name: 'pak.zip', prefix: 'pak_extracted/',
        entries: [{ path: 'pak_extracted/notlar.txt', size: 12 }],
      },
    };
  }
  return { status: 'ok', data: { kind: 'text', name: 'notlar.txt', language: 'txt', text: 'ZIP_ICERIK' } };
};
currentConvId = 'conv-a';
await openPanelFile('attachment', 'pak_extracted/', 'b1', 'pak.zip');
const entryBtns = elements.get('workViewer').children.filter(c => c.className === 'work-file');
const entryTexts = entryBtns.map(c => c.textContent);
if (entryBtns.length) {
  entryBtns[0].click();
  await flush();
  await flush();
}
const finalViewer = elements.get('workViewer').children.map(c => c.textContent).join('|');
console.log(JSON.stringify({ calls, entryTexts, finalViewer }));
""")
        self.assertEqual(len(out["calls"]), 2)
        self.assertEqual(out["entryTexts"], ["notlar.txt"])
        self.assertIn("ZIP_ICERIK", out["finalViewer"])

    def test_b2_html_preview_invalidated_on_conv_switch_and_close_and_archive_header_has_no_400kb(self):
        out = _run_preview_js(r"""
const dPolicy = deferred();
window.pywebview.api.preview_check_url = async (u) => ({ status: 'ok', data: u });
window.pywebview.api.preview_frame_policy = () => dPolicy.promise;
window.pywebview.api.panel_result = async () => ({ status: 'ok', data: { project: [], attachments: [] } });

// 1. In-flight HTML preview in conv-a -> switch to conv-b before policy returns
currentConvId = 'conv-a';
const pHtml = openPreview('http://127.0.0.1:3456/a.html');
await flush();
currentConvId = 'conv-b';
await refreshPanelFiles();
dPolicy.resolve({ status: 'ok', data: 'allowed' });
await pHtml;
const afterSwitchInFlight = {
  src: elements.get('previewFrame').src || null,
  hidden: elements.get('previewFrame').hidden,
  addr: elements.get('previewAddress').value,
};

// 2. Already loaded page in conv-b -> switch to conv-c clears iframe & address
window.pywebview.api.preview_frame_policy = async () => ({ status: 'ok', data: 'allowed' });
await openPreview('http://127.0.0.1:3456/b.html');
const loadedSrc = elements.get('previewFrame').src || null;
currentConvId = 'conv-c';
await refreshPanelFiles();
const afterSwitchLoaded = {
  src: elements.get('previewFrame').src || null,
  hidden: elements.get('previewFrame').hidden,
  addr: elements.get('previewAddress').value,
};

// 3. In-flight HTML preview -> closePreview() prevents late reload
const dClose = deferred();
window.pywebview.api.preview_frame_policy = () => dClose.promise;
const pClose = openPreview('http://127.0.0.1:3456/c.html');
await flush();
closePreview();
dClose.resolve({ status: 'ok', data: 'allowed' });
await pClose;
const afterClose = {
  src: elements.get('previewFrame').src || null,
  hidden: elements.get('previewFrame').hidden,
};

// 4. Truncated archive header must NOT say "(ilk 400 KB)"
window.pywebview.api.panel_read = async () => ({
  status: 'ok',
  data: { kind: 'archive', name: 'big.zip', prefix: 'big/', entries: [{ path: 'big/a.txt', size: 5 }], truncated: true },
});
await openPanelFile('attachment', 'big/', 'b1', 'big.zip');
const archiveHead = elements.get('workViewer').children[0].textContent;

console.log(JSON.stringify({ afterSwitchInFlight, loadedSrc, afterSwitchLoaded, afterClose, archiveHead }));
""")
        self.assertIsNone(out["afterSwitchInFlight"]["src"])
        self.assertTrue(out["afterSwitchInFlight"]["hidden"])
        self.assertEqual(out["afterSwitchInFlight"]["addr"], "")
        self.assertEqual(out["loadedSrc"], "http://127.0.0.1:3456/b.html")
        self.assertIsNone(out["afterSwitchLoaded"]["src"])
        self.assertTrue(out["afterSwitchLoaded"]["hidden"])
        self.assertEqual(out["afterSwitchLoaded"]["addr"], "")
        self.assertIsNone(out["afterClose"]["src"])
        self.assertTrue(out["afterClose"]["hidden"])
        self.assertNotIn("400 KB", out["archiveHead"])

    def test_b2_close_preview_cancels_in_flight_panel_result_and_show_work_result(self):
        out = _run_preview_js(r"""
let checkCalls = 0;
window.pywebview.api.preview_check_url = async (u) => { checkCalls++; return { status: 'ok', data: u }; };
window.pywebview.api.preview_frame_policy = async () => ({ status: 'ok', data: 'allowed' });

// 1. openPanelFile('project', 'a.html') waiting on panel_result -> closePreview() -> panel_result resolves
const dOpen = deferred();
window.pywebview.api.panel_result = () => dOpen.promise;
currentConvId = 'conv-a';
const pOpen = openPanelFile('project', 'a.html', '', 'a.html');
await flush();
closePreview();
dOpen.resolve({
  status: 'ok',
  data: { project: ['a.html'], attachments: [], preview_base: 'http://127.0.0.1:4444/', open: { kind: 'web', file: 'a.html', url: 'http://127.0.0.1:4444/a.html' } },
});
await pOpen;
await flush();
const afterOpenClose = {
  shown: document.body.classList.contains('show-preview'),
  src: elements.get('previewFrame').src || null,
  hidden: elements.get('previewFrame').hidden,
  checkCalls,
};

// 2. showWorkResult() waiting on panel_result -> closePreview() -> panel_result resolves
const dWork = deferred();
window.pywebview.api.panel_result = () => dWork.promise;
const pWork = showWorkResult();
await flush();
closePreview();
dWork.resolve({
  status: 'ok',
  data: { project: ['b.html'], attachments: [], preview_base: 'http://127.0.0.1:4444/', open: { kind: 'web', file: 'b.html', url: 'http://127.0.0.1:4444/b.html' } },
});
const workOpened = await pWork;
await flush();
const afterWorkClose = {
  workOpened,
  shown: document.body.classList.contains('show-preview'),
  src: elements.get('previewFrame').src || null,
  hidden: elements.get('previewFrame').hidden,
  checkCalls,
};

console.log(JSON.stringify({ afterOpenClose, afterWorkClose }));
""")
        self.assertFalse(out["afterOpenClose"]["shown"])
        self.assertIsNone(out["afterOpenClose"]["src"])
        self.assertTrue(out["afterOpenClose"]["hidden"])
        self.assertEqual(out["afterOpenClose"]["checkCalls"], 0)
        self.assertFalse(out["afterWorkClose"]["workOpened"])
        self.assertFalse(out["afterWorkClose"]["shown"])
        self.assertIsNone(out["afterWorkClose"]["src"])
        self.assertTrue(out["afterWorkClose"]["hidden"])
        self.assertEqual(out["afterWorkClose"]["checkCalls"], 0)

    def test_b2_first_show_work_result_succeeds_and_toolbar_toggle_cancels_in_flight_open(self):
        out = _run_preview_js(r"""
let checkCalls = 0;
window.pywebview.api.preview_check_url = async (u) => { checkCalls++; return { status: 'ok', data: u }; };
window.pywebview.api.preview_frame_policy = async () => ({ status: 'ok', data: 'allowed' });

// 1. Fresh session (panelConvId === null): FIRST showWorkResult() must succeed (not self-cancel!)
window.pywebview.api.panel_result = async () => ({
  status: 'ok',
  data: { project: ['index.html'], attachments: [], preview_base: 'http://127.0.0.1:4444/', open: { kind: 'web', file: 'index.html', url: 'http://127.0.0.1:4444/index.html' } },
});
currentConvId = 'conv-fresh';
const firstOk = await showWorkResult();
await flush();
const afterFirst = { firstOk, shown: document.body.classList.contains('show-preview'), src: elements.get('previewFrame').src || null };

// 2. Toolbar btnPreview toggle-hide while openPanelFile waits on panel_result -> must NOT reopen!
const dToggle = deferred();
window.pywebview.api.panel_result = () => dToggle.promise;
const checksBefore = checkCalls;
const pToggle = openPanelFile('project', 'a.html', '', 'a.html');
await flush();
elements.get('btnPreview').click();  // hides pane via toolbar toggle
dToggle.resolve({
  status: 'ok',
  data: { project: ['a.html'], attachments: [], preview_base: 'http://127.0.0.1:4444/', open: { kind: 'web', file: 'a.html', url: 'http://127.0.0.1:4444/a.html' } },
});
await pToggle;
await flush();
const afterToolbarClose = {
  shown: document.body.classList.contains('show-preview'),
  newChecks: checkCalls - checksBefore,
};

console.log(JSON.stringify({ afterFirst, afterToolbarClose }));
""")
        self.assertTrue(out["afterFirst"]["firstOk"])
        self.assertTrue(out["afterFirst"]["shown"])
        self.assertEqual(out["afterFirst"]["src"], "http://127.0.0.1:4444/index.html")
        self.assertFalse(out["afterToolbarClose"]["shown"])
        self.assertEqual(out["afterToolbarClose"]["newChecks"], 0)


class WorkPanelPreviewBackendTests(unittest.TestCase):
    def test_b4_preview_server_serves_hash_filename_from_panel_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "bölüm#1.html"
            target.write_text("<h1>Merhaba #1</h1>", encoding="utf-8")
            servers = PreviewServers()
            try:
                from urllib.parse import quote
                url = servers.url_for(root) + quote("bölüm#1.html", safe="/")
                with urllib.request.urlopen(url, timeout=3) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn("Merhaba #1", resp.read().decode("utf-8"))
            finally:
                servers.stop_all()

    def test_b6_backend_lists_extracted_zip_entries_reads_text_and_blocks_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            from core.attachments import AttachmentStore
            chat = AgentChatService(MagicMock(), root / "chats.json")
            chat.attachments = AttachmentStore(root / "attachments")
            self.addCleanup(chat._diagnostics.close)
            conv = chat.store.create("zip-test", space="work")
            cid = conv["id"]
            zip_path = root / "ornek.zip"
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("notlar.txt", "Merhaba zip")
                zf.writestr("alt/kod.py", "print(1)\n")
                zf.writestr(".env", "SECRET=123\n")
            batch_res = chat.attachments.add_path(cid, zip_path)
            batch_id = batch_res["batch"]
            chat.store.append_message(cid, "user", "incele", sender="user", metadata={"attachments": batch_res["items"], "attachment_batch": batch_id})

            files = chat.panel_files(cid)
            zip_att = next(a for a in files["attachments"] if a["path"].endswith("/"))
            listing = chat.panel_read(cid, "attachment", zip_att["path"], batch_id)
            self.assertEqual(listing["kind"], "archive")
            paths = [e["path"] for e in listing["entries"]]
            self.assertTrue(any(p.endswith("notlar.txt") for p in paths))
            self.assertTrue(any(p.endswith("alt/kod.py") for p in paths))
            self.assertFalse(any(".env" in p for p in paths))

            note_entry = next(p for p in paths if p.endswith("notlar.txt"))
            read_note = chat.panel_read(cid, "attachment", note_entry, batch_id)
            self.assertEqual(read_note["kind"], "text")
            self.assertEqual(read_note["text"], "Merhaba zip")

            with self.assertRaises((PermissionError, PreviewError)):
                chat.panel_read(cid, "attachment", zip_att["path"] + "../ornek.zip", batch_id)
            with self.assertRaises((PermissionError, PreviewError)):
                chat.panel_read(cid, "attachment", zip_att["path"] + ".env", batch_id)


if __name__ == "__main__":
    unittest.main()
