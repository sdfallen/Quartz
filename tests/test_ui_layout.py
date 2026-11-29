"""UI layout regression tests (29 Nov 2026): window controls always visible, no logo/card overlap."""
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


class UiLayoutCssTests(unittest.TestCase):
    def test_topbar_keeps_window_controls_fixed_and_empty_state_clipped(self):
        html = gui._HTML
        self.assertIn(".win-controls { display: flex; align-self: stretch; margin-left: auto; flex: none; }", html)
        self.assertIn(".chat-stage { flex: 1; min-height: 0; position: relative; display: flex; overflow: hidden; }", html)
        self.assertIn(".stream:has(.chat:empty) .core-crystal", html)


@unittest.skipUnless(os.name == "nt" and find_edge() is not None, "Windows headless Edge")
class HeadlessUiLayoutTests(unittest.TestCase):
    def test_window_controls_empty_cards_and_single_logo_across_viewports(self):
        edge = find_edge()
        probe_script = r"""
<script>
window.addEventListener('DOMContentLoaded', () => {
  const q = new URLSearchParams(location.search);
  const mode = q.get('mode') || 'work';
  document.querySelectorAll('.signature-intro, .intro-overlay, #introOverlay').forEach(el => el.remove());
  if (mode === 'chat') {
    document.documentElement.setAttribute('data-space', 'chat');
  } else if (mode === 'free') {
    document.documentElement.setAttribute('data-space', 'chat');
    document.body.classList.add('free-chat');
  } else {
    document.documentElement.setAttribute('data-space', 'work');
    const eh = document.getElementById('envHealth');
    if (eh) { eh.hidden = false; eh.dataset.status = 'warn'; }
    const sb = document.getElementById('squadBadge');
    if (sb) sb.textContent = 'Squad: Bağlı';
  }
  const rect = el => {
    if (!el) return null;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return {hidden: true};
    const r = el.getBoundingClientRect();
    return {l: Math.round(r.left), t: Math.round(r.top), r: Math.round(r.right), b: Math.round(r.bottom), w: Math.round(r.width), h: Math.round(r.height)};
  };
  const cards = [...document.querySelectorAll('.face-card')].map(rect).filter(r => r && !r.hidden && r.w > 0);
  const visibleLogos = [...document.querySelectorAll('.stream .q-mark')].map(rect).filter(r => r && !r.hidden && r.w > 0);
  const out = {
    mode,
    vw: window.innerWidth,
    vh: window.innerHeight,
    scrollW: document.documentElement.scrollWidth,
    winBtns: ['btnWinMinimize', 'btnWinMaximize', 'btnMin', 'btnClose'].map(id => ({id, rect: rect(document.getElementById(id))})),
    envHealth: rect(document.getElementById('envHealth')),
    chatStage: rect(document.querySelector('.chat-stage')),
    cards,
    visibleStreamLogos: visibleLogos.length,
  };
  const pre = document.createElement('pre');
  pre.id = '__LAYOUT_PROBE__';
  pre.textContent = JSON.stringify(out);
  document.body.appendChild(pre);
});
</script>
"""
        html = gui._HTML.replace("</body>", probe_script + "</body>")
        servers = PreviewServers()
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with tempfile.TemporaryDirectory(prefix="spes-ui-layout-", ignore_cleanup_errors=True) as tmp:
            site = Path(tmp) / "site"
            site.mkdir()
            (site / "index.html").write_text(html, encoding="utf-8")
            base_url = servers.url_for(site)
            try:
                cases = [
                    ("work", 1145, 720),
                    ("work", 900, 640),
                    ("work", 780, 600),
                    ("work", 540, 540),
                    ("chat", 1145, 720),
                    ("chat", 780, 600),
                    ("free", 1145, 720),
                    ("free", 780, 600),
                ]
                for mode, w, h in cases:
                    with self.subTest(mode=mode, width=w, height=h):
                        prof = Path(tmp) / f"prof-{mode}-{w}-{h}"
                        prof.mkdir()
                        done = subprocess.run(
                            [
                                edge, "--headless=new", "--disable-gpu", "--no-first-run",
                                "--no-default-browser-check", "--disable-extensions", "--mute-audio",
                                "--virtual-time-budget=1200", f"--window-size={w},{h}",
                                f"--user-data-dir={prof}", "--dump-dom", f"{base_url}?mode={mode}",
                            ],
                            capture_output=True, timeout=25, creationflags=flags,
                        )
                        dom = done.stdout.decode("utf-8", errors="replace")
                        marker = '<pre id="__LAYOUT_PROBE__">'
                        idx = dom.find(marker)
                        self.assertGreaterEqual(idx, 0, f"probe missing for {mode} {w}x{h}")
                        end = dom.find("</pre>", idx)
                        raw = dom[idx + len(marker):end].replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                        data = json.loads(raw)
                        # 1. All 4 window buttons strictly inside viewport
                        for b in data["winBtns"]:
                            r = b["rect"]
                            self.assertIsNotNone(r)
                            self.assertFalse(r.get("hidden"), f"{b['id']} hidden")
                            self.assertGreaterEqual(r["w"], 30, f"{b['id']} squeezed: {r}")
                            self.assertLessEqual(r["r"], data["vw"], f"{b['id']} clipped right: {r} > {data['vw']}")
                            self.assertGreaterEqual(r["l"], 0)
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
            finally:
                servers.stop_all()


if __name__ == "__main__":
    unittest.main()
