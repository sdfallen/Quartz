"""UI layout regression tests (29 Nov 2026): window controls always clickable, no panel/logo/card overlap."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import gui
from core.local_preview import PreviewServers
from core.web_check import find_edge


def _find_headless_browser() -> str | None:
    """Prefer Chrome for deterministic headless --dump-dom on Windows; fall back to Edge."""
    candidates = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path(os.environ.get("LOCALAPPDATA", "")) / r"Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return find_edge()


class UiLayoutCssTests(unittest.TestCase):
    def test_topbar_keeps_window_controls_fixed_and_panels_below_topbar(self):
        html = gui._HTML
        self.assertIn(".win-controls { display: flex; align-self: stretch; margin-left: auto; flex: none; }", html)
        self.assertIn(".chat-stage { flex: 1; min-height: 0; position: relative; display: flex; overflow: hidden; }", html)
        self.assertIn(".stream:has(.chat:empty) .core-crystal", html)
        self.assertIn("body.show-panels .inspector { position: fixed; top: 52px;", html)
        self.assertIn("body.show-preview .preview-pane { position: fixed; top: 52px;", html)


@unittest.skipUnless(os.name == "nt" and _find_headless_browser() is not None, "Windows headless Chromium")
class HeadlessUiLayoutTests(unittest.TestCase):
    def test_window_controls_hit_test_panels_cards_and_single_logo_across_viewports(self):
        browser = _find_headless_browser()
        cases = [
            {"mode": "work", "w": 1145, "h": 720, "panels": False, "preview": False},
            {"mode": "work", "w": 900, "h": 640, "panels": False, "preview": False},
            {"mode": "work", "w": 780, "h": 600, "panels": False, "preview": False},
            {"mode": "work", "w": 780, "h": 600, "panels": True, "preview": False},
            {"mode": "work", "w": 780, "h": 600, "panels": False, "preview": True},
            {"mode": "work", "w": 540, "h": 540, "panels": False, "preview": False},
            {"mode": "work", "w": 360, "h": 420, "panels": False, "preview": False},
            {"mode": "work", "w": 360, "h": 420, "panels": True, "preview": False},
            {"mode": "chat", "w": 1145, "h": 720, "panels": False, "preview": False},
            {"mode": "chat", "w": 360, "h": 420, "panels": False, "preview": False},
            {"mode": "free", "w": 780, "h": 600, "panels": False, "preview": False},
        ]
        # Single-process iframe harness: gives exact innerWidth/innerHeight (including 360x420
        # below Windows' ~500px outer browser window floor) and avoids multi-process timeouts.
        harness = f"""<!doctype html><html><body style="margin:0;overflow:hidden">
<iframe id="f" src="app.html" style="border:0;display:block;width:1145px;height:720px"></iframe>
<script>
window.addEventListener('load', () => {{
  const cases = {json.dumps(cases)};
  const f = document.getElementById('f');
  const w = f.contentWindow, d = f.contentDocument;
  d.querySelectorAll('.signature-intro, .intro-overlay, #introOverlay').forEach(el => el.remove());
  const eh = d.getElementById('envHealth');
  const sb = d.getElementById('squadBadge');
  const results = [];
  for (const c of cases) {{
    f.style.width = c.w + 'px';
    f.style.height = c.h + 'px';
    d.body.classList.toggle('free-chat', c.mode === 'free');
    d.body.classList.toggle('show-panels', !!c.panels);
    d.body.classList.toggle('show-preview', !!c.preview);
    d.documentElement.setAttribute('data-space', c.mode === 'work' ? 'work' : 'chat');
    if (eh) {{ eh.hidden = (c.mode !== 'work'); eh.dataset.status = 'warn'; }}
    if (sb) sb.textContent = 'Squad: Bağlı';
    void f.offsetHeight;
    void d.documentElement.offsetHeight;
    const rect = el => {{
      if (!el) return null;
      const cs = w.getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') return {{hidden: true}};
      const r = el.getBoundingClientRect();
      return {{l: Math.round(r.left), t: Math.round(r.top), r: Math.round(r.right), b: Math.round(r.bottom), w: Math.round(r.width), h: Math.round(r.height)}};
    }};
    const winBtns = ['btnWinMinimize', 'btnWinMaximize', 'btnMin', 'btnClose'].map(id => {{
      const el = d.getElementById(id);
      const r = rect(el);
      let hit = false;
      let hitTarget = null;
      if (el && r && !r.hidden && r.w > 0 && r.h > 0) {{
        const br = el.getBoundingClientRect();
        const cx = br.left + br.width / 2;
        const cy = br.top + br.height / 2;
        const topEl = d.elementFromPoint(cx, cy);
        hit = !!(topEl && (topEl === el || el.contains(topEl)));
        hitTarget = topEl ? (topEl.id || (typeof topEl.className === 'string' ? topEl.className : topEl.tagName)) : null;
      }}
      return {{id, rect: r, hit, hitTarget}};
    }});
    const cards = [...d.querySelectorAll('.face-card')].map(rect).filter(r => r && !r.hidden && r.w > 0);
    const visibleStreamLogos = [...d.querySelectorAll('.stream .q-mark')].map(rect).filter(r => r && !r.hidden && r.w > 0).length;
    results.push({{
      ...c,
      vw: w.innerWidth,
      vh: w.innerHeight,
      scrollW: d.documentElement.scrollWidth,
      winBtns,
      envHealth: rect(eh),
      chatStage: rect(d.querySelector('.chat-stage')),
      cards,
      visibleStreamLogos,
    }});
  }}
  const pre = document.createElement('pre');
  pre.id = '__LAYOUT_PROBE__';
  pre.textContent = JSON.stringify(results);
  document.body.appendChild(pre);
}});
</script></body></html>"""

        servers = PreviewServers()
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with tempfile.TemporaryDirectory(prefix="spes-ui-layout-", ignore_cleanup_errors=True) as tmp:
            site = Path(tmp) / "site"
            site.mkdir()
            (site / "app.html").write_text(gui._HTML, encoding="utf-8")
            (site / "index.html").write_text(harness, encoding="utf-8")
            url = servers.url_for(site)
            prof = Path(tmp) / "prof"
            prof.mkdir()
            try:
                done = subprocess.run(
                    [
                        browser, "--headless=new", "--disable-gpu", "--no-first-run",
                        "--no-default-browser-check", "--disable-extensions",
                        "--disable-background-networking", "--disable-sync",
                        "--disable-component-update", "--disable-default-apps",
                        "--mute-audio", "--virtual-time-budget=2000",
                        "--window-size=1280,900", f"--user-data-dir={prof}",
                        "--dump-dom", url,
                    ],
                    capture_output=True, timeout=30, creationflags=flags,
                )
            finally:
                servers.stop_all()
        dom = done.stdout.decode("utf-8", errors="replace")
        marker = '<pre id="__LAYOUT_PROBE__">'
        idx = dom.find(marker)
        self.assertGreaterEqual(idx, 0, "layout probe output missing")
        end = dom.find("</pre>", idx)
        raw = dom[idx + len(marker):end].replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
        results = json.loads(raw)
        self.assertEqual(len(results), len(cases))

        for data in results:
            with self.subTest(
                mode=data["mode"], width=data["w"], height=data["h"],
                panels=data["panels"], preview=data["preview"],
            ):
                # 0. Exact viewport size verified (including 360x420 minimum window)
                self.assertEqual(data["vw"], data["w"], f"innerWidth mismatch: {data['vw']} != {data['w']}")
                self.assertEqual(data["vh"], data["h"], f"innerHeight mismatch: {data['vh']} != {data['h']}")
                # 1. All 4 window buttons strictly inside viewport AND hit-testable at center
                for b in data["winBtns"]:
                    r = b["rect"]
                    self.assertIsNotNone(r)
                    self.assertFalse(r.get("hidden"), f"{b['id']} hidden")
                    self.assertGreaterEqual(r["w"], 30, f"{b['id']} squeezed: {r}")
                    self.assertLessEqual(r["r"], data["vw"], f"{b['id']} clipped right: {r} > {data['vw']}")
                    self.assertGreaterEqual(r["l"], 0)
                    self.assertTrue(b["hit"], f"{b['id']} covered at center by {b['hitTarget']!r} (rect={r})")
                # 2. No horizontal overflow
                self.assertLessEqual(data["scrollW"], data["vw"])
                # 3. No card overlaps envHealth or overflows chatStage
                eh = data["envHealth"]
                stage = data["chatStage"]
                for card in data["cards"]:
                    if eh and not eh.get("hidden"):
                        self.assertLessEqual(card["b"], eh["t"] + 1, f"card overlaps envHealth: {card} vs {eh}")
                    if stage and not stage.get("hidden"):
                        self.assertLessEqual(card["b"], stage["b"] + 1, f"card overflows stage: {card} vs {stage}")
                # 4. Single visible logo in stream (no duplicate core-crystal + face-mark overlap)
                self.assertLessEqual(data["visibleStreamLogos"], 1)


if __name__ == "__main__":
    unittest.main()
