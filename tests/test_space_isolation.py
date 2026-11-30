"""Sohbet and Workspace are separate (user request 24 Nov 2026).

"Sohbet ekranında hâlâ Projeler arayüzü var ve Sohbet arayüzü daraltılmış görünüyor.
Sohbet ve Proje arayüzlerini birbirinden izole et."
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import gui
import main
from core.agent_chat import AgentChatService


class SpaceIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = AgentChatService(MagicMock(), Path(self.temp.name) / "chats.json")
        self.store = self.service.store

    def tearDown(self):
        self.temp.cleanup()

    def test_deleting_the_open_sohbet_stays_in_sohbet(self):
        task = self.store.create("Görev", project_id="p", space="work")
        other_chat = self.store.create("Başka sohbet", project_id="q", space="chat")
        chat = self.store.create("Sohbet", project_id="p", space="chat")
        self.store.select(chat["id"])
        result = self.service.delete_conversation(chat["id"], confirmed=True)
        self.assertEqual(result["active_conversation"]["id"], other_chat["id"],
                         "the next Sohbet, even from another project; never the Workspace task")
        self.assertNotEqual(result["active_conversation"]["id"], task["id"])

    def test_deleting_the_last_sohbet_opens_a_new_sohbet(self):
        self.store.create("Görev", project_id="p", space="work")
        chat = self.store.create("Sohbet", project_id="p", space="chat")
        self.store.select(chat["id"])
        active = self.service.delete_conversation(chat["id"], confirmed=True)["active_conversation"]
        self.assertEqual(active["space"], "chat")
        self.assertEqual(active["messages"], [])

    def test_workspace_cleanup_leaves_the_projects_sohbets_alone(self):
        a = self.store.create("A", project_id="p", space="work")
        b = self.store.create("B", project_id="p", space="work")
        chat = self.store.create("Sohbet", project_id="p", space="chat")
        self.store.select(a["id"])
        result = self.service.delete_project_conversations("p", [a["id"], b["id"]], confirmed=True, space="work")
        self.assertEqual(result["deleted_count"], 2)
        self.assertEqual(self.store.get(chat["id"])["title"], "Sohbet")
        self.assertEqual(result["active_conversation"]["space"], "work")

    def test_sohbet_cleanup_covers_every_sohbet_and_no_task(self):
        task = self.store.create("Görev", project_id="p", space="work")
        one = self.store.create("Bir", project_id="p", space="chat")
        two = self.store.create("İki", project_id="q", space="chat")
        chats = [c["id"] for c in self.store.list() if c["space"] == "chat"]
        self.assertTrue({one["id"], two["id"]} <= set(chats))
        with self.assertRaises(ValueError):
            self.service.delete_space_conversations("chat", [one["id"]], confirmed=True)  # stale list
        with self.assertRaises(PermissionError):
            self.service.delete_space_conversations("chat", chats)
        result = self.service.delete_space_conversations("chat", chats, confirmed=True)
        self.assertEqual(result["deleted_count"], len(chats))
        self.assertEqual(self.store.get(task["id"])["title"], "Görev")
        self.assertFalse(set(chats) & {c["id"] for c in self.store.list()})

    def test_ipc_space_cleanup_needs_confirmation(self):
        server = main.IPCServer(MagicMock())
        server._agent_chat = self.service
        chat = self.store.create("Sohbet", project_id="p", space="chat")
        ids = [c["id"] for c in self.store.list() if c["space"] == "chat"]
        with self.assertRaises(PermissionError):
            server._dispatch_action({"action": "chat_delete_space", "data": {"space": "chat", "conversation_ids": ids}})
        result = server._dispatch_action({"action": "chat_delete_space", "data": {
            "space": "chat", "conversation_ids": ids, "confirmed": True}})
        self.assertEqual(result["data"]["deleted_count"], len(ids))
        self.assertIn(chat["id"], ids)


class SecurityAlertsStayInWorkspaceTests(unittest.TestCase):
    """Eos's findings are work: a medium one never lands in a Sohbet (live 24 Nov)."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = AgentChatService(MagicMock(), Path(self.temp.name) / "chats.json")
        self.store = self.service.store
        self.task = self.store.create("Görev", project_id="p", space="work")
        self.chat = self.store.create("Sohbet", project_id="p", space="chat")
        self.store.select(self.chat["id"])

    def tearDown(self):
        self.temp.cleanup()

    def alert(self, severity):
        self.service._post_security_alert({"id": "a-" + severity, "severity": severity,
                                           "title": "Geçici klasörden program", "detail": "x.exe"})

    def texts(self, conv):
        return [m["content"] for m in self.store.get(conv["id"])["messages"]]

    def security_log(self):
        logs = [c for c in self.store.list() if self.store.get(c["id"]).get("kind") == "security"]
        self.assertEqual(len(logs), 1, "one log, reused")
        return self.store.get(logs[0]["id"])

    def test_a_medium_alert_goes_to_eos_own_workspace_log(self):
        # Live 24 Nov: 84 alerts had filled the user's 'Yeni Görev' task.
        self.alert("medium")
        self.alert("medium")
        log = self.security_log()
        self.assertEqual((log["title"], log["space"]), ("Eos · Güvenlik", "work"))
        self.assertEqual(sum("Güvenlik uyarısı (Orta)" in m["content"] for m in log["messages"]), 2)
        self.assertEqual(self.texts(self.chat), [])
        self.assertEqual(self.texts(self.task), [])
        self.assertEqual(self.store.get_active()["id"], self.chat["id"], "the user stays where they are")

    def test_high_and_medium_alerts_both_go_to_eos_security_log_with_banner_and_call(self):
        self.alert("high")
        log = self.security_log()
        self.assertEqual(self.texts(self.chat), [], "high alert must not pollute active Sohbet")
        self.assertEqual(self.texts(self.task), [])
        self.assertEqual(self.store.get_active()["id"], self.chat["id"], "user stays where they are")
        high_msgs = [m for m in log["messages"] if (m.get("metadata") or {}).get("security_alert", {}).get("severity") == "high"]
        self.assertEqual(len(high_msgs), 1)
        self.assertEqual(high_msgs[0]["metadata"]["notify"], "call")
        banner = self.service._security_banner(self.chat["id"])
        self.assertTrue(banner["visible"])
        self.assertEqual(banner["conversation_id"], log["id"])
        # Opening Eos · Güvenlik marks the high alert seen and hides the banner.
        self.assertFalse(self.service._security_banner(log["id"])["visible"])
        self.assertFalse(self.service._security_banner(self.chat["id"])["visible"])

    def test_team_and_single_agent_history_exclude_security_alerts_without_deleting_them(self):
        from core.team_turn import team_history

        self.store.append_message(self.chat["id"], "user", "nabıyonuz", sender="user")
        self.store.append_message(
            self.chat["id"], "assistant",
            "Güvenlik uyarısı (Yüksek): Kodlanmış PowerShell. PID 2864",
            sender="quartz",
            metadata={"sender": "quartz", "persona": "Eos", "status": "completed",
                      "security_alert": {"id": "old-high", "severity": "high", "title": "Kodlanmış PowerShell"}},
        )
        self.store.append_message(
            self.chat["id"], "assistant",
            "Eos: Süreç durduruldu.",
            sender="quartz",
            metadata={"sender": "quartz", "persona": "Eos", "status": "completed",
                      "security_result": {"alert": "old-high", "action": "stop", "undo": False}},
        )
        self.store.append_message(self.chat["id"], "assistant", "İyiyiz, sohbet ediyoruz.", sender="claude")

        stored = self.store.get(self.chat["id"])["messages"]
        self.assertEqual(len(stored), 4, "stored historical messages are never deleted")

        team_ctx = team_history(stored)
        self.assertIn("nabıyonuz", team_ctx)
        self.assertIn("İyiyiz, sohbet ediyoruz.", team_ctx)
        self.assertNotIn("Kodlanmış PowerShell", team_ctx)
        self.assertNotIn("Süreç durduruldu", team_ctx)

        single_ctx = AgentChatService._format_history_context(stored)
        self.assertIn("nabıyonuz", single_ctx)
        self.assertIn("İyiyiz, sohbet ediyoruz.", single_ctx)
        self.assertNotIn("Kodlanmış PowerShell", single_ctx)
        self.assertNotIn("Süreç durduruldu", single_ctx)

    def test_security_banner_is_present_and_visible_in_sohbet(self):
        self.assertIn('id="securityBanner"', gui._HTML)
        self.assertIn('id="securityBannerOpen"', gui._HTML)
        self.assertNotIn(':root[data-space="chat"] #securityBanner', gui._HTML)

    def test_the_log_survives_a_restart_and_is_reused(self):
        self.alert("medium")
        first = self.security_log()["id"]
        again = AgentChatService(MagicMock(), self.store.path)
        self.assertEqual(again.store.special_conversation("security", "Eos · Güvenlik"), first)

    def test_the_environment_check_is_hidden_in_sohbet(self):
        self.assertIn(':root[data-space="chat"] #envHealth { display: none !important; }', gui._HTML)


class SpaceIsolationUiTests(unittest.TestCase):
    def test_sohbet_hides_the_project_picker_and_cleans_only_sohbets(self):
        html = gui._HTML
        self.assertIn('class="side-section space-work-only" id="projectSection"', html)
        self.assertIn("'Bütün sohbetleri temizle'", html)
        self.assertIn("requestChatDeletion(navigationConversations.slice(), '*chat')", html)
        self.assertIn("chat_delete_space('chat', ids, true)", html)

    def test_sohbet_column_is_not_squeezed(self):
        css = gui._HTML
        self.assertNotIn(':root[data-space="chat"] .chat { max-width: 760px', css)
        self.assertIn(':root[data-space="chat"] .chat { padding-inline: max(16px, calc((100% - var(--measure)) / 2)); }', css)


if __name__ == "__main__":
    unittest.main()


class TaskListTests(unittest.TestCase):
    """Workspace list (24 Nov): the project's tasks, Eos's log pinned, a time beside each entry."""

    def test_a_space_switch_never_opens_the_security_log(self):
        with tempfile.TemporaryDirectory() as folder:
            service = AgentChatService(MagicMock(), Path(folder) / "chats.json")
            task = service.store.create("Görev", project_id="p", space="work")
            service._post_security_alert({"id": "a", "severity": "medium", "title": "t", "detail": "d"})
            log = service.store.special_conversation("security", "Eos · Güvenlik")
            self.assertNotEqual(log, task["id"])
            self.assertEqual(service.store.latest_in_space("work")["id"], task["id"])
            self.assertEqual({c["id"]: c["kind"] for c in service.store.list()}[log], "security")

    def test_the_list_filters_by_project_and_pins_logs(self):
        html = gui._HTML
        self.assertIn("items.filter(c => !c.kind && ((c.project_id || 'squad-pilot') === project || c.id === currentConvId))", html)
        self.assertIn("for(const conv of [...pinned, ...items])", html)
        self.assertIn("when.textContent=conversationWhen(conv.updated_at)", html)
        self.assertIn("'Bu projede görev yok. + ile yeni görev aç.'", html)
