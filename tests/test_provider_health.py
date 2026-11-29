import os
import unittest
from unittest.mock import patch
from gss.providers import provider_health


class ProviderHealthTests(unittest.TestCase):
    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "secret-value", "GSS_TWELVE_DATA_ENTITLEMENT": "delayed"})
    def test_health_is_safe_and_does_not_expose_credentials(self):
        result = provider_health()
        self.assertTrue(result["twelve_data"]["configured"])
        self.assertEqual(result["twelve_data"]["entitlement"], "delayed")
        self.assertFalse(result["websocket_connected"])
        self.assertFalse(result["licensed_global_feed_connected"])
        self.assertNotIn("secret-value", repr(result))

    @patch.dict(os.environ, {}, clear=True)
    def test_health_reports_unconfigured_without_key(self):
        result = provider_health()
        self.assertFalse(result["twelve_data"]["configured"])
        self.assertEqual(result["twelve_data"]["entitlement"], "not_configured")


if __name__ == "__main__":
    unittest.main()
