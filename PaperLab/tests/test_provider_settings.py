import unittest
from dataclasses import replace
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from paperlab.gemini import GEMINI_FREE_MODEL
from paperlab.providers import PROVIDERS


class ProviderSettingsTest(unittest.TestCase):
    def test_switching_keeps_keys_separate_and_free_requires_confirmation(self):
        free_client = MagicMock()
        openai_client = MagicMock()
        replacements = {
            "gemini-free": replace(PROVIDERS["gemini-free"], client=free_client),
            "openai": replace(PROVIDERS["openai"], client=openai_client),
        }
        environment = {"GEMINI_API_KEY": "ordinary-key", "GEMINI_FREE_API_KEY": "", "OPENAI_API_KEY": "openai-env-key"}

        def submit(app):
            next(button for button in app.button if button.label == "Kiểm tra và bật").click().run()
            self.assertFalse(app.exception)

        with patch.dict(PROVIDERS, replacements), patch.dict("os.environ", environment):
            app = AppTest.from_string("from app import settings, current_backend\nsettings(current_backend())").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="settings_provider").value, "local")
            self.assertEqual(len(app.text_input), 0)
            app.selectbox(key="settings_provider").select("gemini-free").run()
            submit(app)
            self.assertTrue(app.warning)
            free_client.assert_not_called()
            app.checkbox[0].check()
            submit(app)
            self.assertTrue(app.error)
            free_client.assert_not_called()

            app.text_input[0].set_value("free-project-key")
            app.checkbox[0].check()
            submit(app)
            free_client.assert_called_once_with("free-project-key", GEMINI_FREE_MODEL, free_tier=True)
            active_client = free_client.return_value.__enter__.return_value
            active_client.check_connection.assert_called_once_with()
            active_client.generate.assert_not_called()
            self.assertEqual(app.session_state.active_provider, "gemini-free")

            app.selectbox(key="settings_provider").select("openai").run()
            submit(app)
            openai_client.assert_called_once_with("openai-env-key", PROVIDERS["openai"].models[0])
            self.assertEqual(app.session_state.active_provider, "openai")
            self.assertEqual(app.session_state.api_connections["gemini-free"].model, GEMINI_FREE_MODEL)
            self.assertNotIn("free-project-key", repr(app.session_state.api_connections))
            next(button for button in app.button if button.label == "Quên khóa trong phiên").click().run()
            self.assertFalse(app.exception)
            self.assertIsNone(app.session_state.active_provider)
            self.assertNotIn("openai", app.session_state.api_connections)
