"""An installed or signed-in client cannot silently replace a saved account."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import standin_github as github

from mission_control_next.ai.codex import connection
from mission_control_next.github import account
from mission_control_next.ai.shared import catalog, login
from mission_control_next.storage import settings


class SavedAccounts(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name) / "work"
        self.workspace.mkdir()
        self.home = Path(folder.name).resolve() / "codex-home"
        self.selected_account = {
            "authenticated": True,
            "state": "Signed in",
            "account": {"type": "chatgpt", "email": "same-user@example.invalid", "workspaceName": "Selected"},
        }
        self.other_account = dict(
            self.selected_account, account=dict(self.selected_account["account"], workspaceName="Different")
        )

    def save_codex_selection(self):
        selected = {
            "id": "stand-in-codex",
            "active": True,
            "home": str(self.home),
            "account_key": connection.account_key(self.selected_account),
        }
        settings.save(self.workspace, dict(settings.load(self.workspace), codex=selected))
        return selected

    def test_codex_status_rejects_a_changed_workspace_even_with_the_same_email(self):
        selected = self.save_codex_selection()
        with patch.object(connection, "codex_account", side_effect=[self.selected_account, self.other_account]):
            self.assertTrue(connection.codex_status(self.workspace)["connected"])
            changed = connection.codex_status(self.workspace)
        self.assertFalse(changed["connected"])
        self.assertIn("Account changed", changed["state"])
        self.assertEqual(settings.load(self.workspace)["codex"], selected)

    def test_a_delayed_login_callback_cannot_replace_a_newer_selection(self):
        selected = self.save_codex_selection()
        previous = dict(selected, id="earlier-connection")
        flow = {"provider": "codex", "previous": previous, "request": "stale-signin"}
        with patch.object(login.codex, "finish_signin") as finish:
            with self.assertRaisesRegex(ValueError, "selected account changed during sign-in"):
                login._finish(self.workspace, flow, self.home)
            finish.assert_not_called()
        self.assertEqual(settings.load(self.workspace)["codex"], selected)

    def test_github_rejects_a_pinned_credential_for_another_account(self):
        selected = github.connect(self.workspace)
        client = Mock(spec=account.GitHubAccount)
        client.identity.return_value = selected["account"]
        client.api.return_value = dict(selected["account"], id=selected["account"]["id"] + 1)
        with self.assertRaisesRegex(ValueError, "Pinned GitHub credential identifies a different account"):
            account.github_binding(self.workspace, client=client)
        client.pin.assert_called_once_with(selected["account"]["login"])
        client.api.assert_called_once_with("user")
        self.assertEqual(settings.load(self.workspace)["github"], selected)

    def test_model_catalog_cannot_use_a_different_codex_accounts_models(self):
        self.save_codex_selection()
        model = {
            "id": "stand-in-model",
            "name": "Stand-in",
            "efforts": ["medium", "high"],
            "default_effort": "medium",
        }
        with patch.object(connection, "codex_account", return_value=dict(self.selected_account, models=[model])):
            self.assertEqual(
                catalog.choose(self.workspace, "codex", model["id"]),
                {"provider": "codex", "model": model["id"], "reasoning_effort": "high"},
            )
        with patch.object(connection, "codex_account", return_value=dict(self.other_account, models=[model])):
            self.assertEqual(catalog.read(self.workspace, "codex"), [])
            with self.assertRaisesRegex(ValueError, "listed by the connected provider"):
                catalog.choose(self.workspace, "codex", model["id"])
