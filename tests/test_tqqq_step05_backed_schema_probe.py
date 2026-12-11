import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import tqqq_step05_backed_schema_probe as probe


class BackedOpenAPISchemaProbeTests(unittest.TestCase):
    def test_schema_url_is_official_api_host(self):
        self.assertEqual("https://api.backed.fi/api-docs/v2/json", probe.SCHEMA_URL)

    def test_target_paths_include_multiplier_and_history(self):
        self.assertIn("/public/assets/{symbol}/multiplier", probe.TARGET_SUFFIXES)
        self.assertIn("/public/assets/{symbol}/multiplier/history", probe.TARGET_SUFFIXES)

    def test_target_paths_include_corporate_actions(self):
        self.assertIn("/public/corporate-actions/history", probe.TARGET_SUFFIXES)
        self.assertIn("/public/corporate-actions/upcoming", probe.TARGET_SUFFIXES)

    def test_matching_paths_extracts_required_parameters(self):
        paths = {
            "/api/v2/public/assets/{symbol}/multiplier": {
                "get": {"operationId": "getMultiplier", "parameters": [{"name": "network", "in": "query", "required": True}]}
            },
            "/api/v2/public/corporate-actions/history": {
                "get": {"operationId": "getHistory", "parameters": [{"name": "page", "in": "query", "required": False}]}
            },
            "/api/v2/public/assets/{symbol}/price-data": {
                "get": {"operationId": "getPriceData", "parameters": []}
            }
        }
        found = probe.matching_paths(paths)
        self.assertEqual(2, len(found))
        self.assertTrue(any("multiplier" in k for k in found))
        self.assertTrue(any("corporate-actions/history" in k for k in found))

    def test_price_data_path_is_not_targeted(self):
        paths = {
            "/api/v2/public/assets/{symbol}/price-data": {
                "get": {"operationId": "getPriceData", "parameters": []}
            }
        }
        self.assertEqual({}, probe.matching_paths(paths))

    def test_no_auth_or_secret_values_are_created(self):
        self.assertFalse(any("API_KEY" in name or "TOKEN" in name for name in dir(probe)))

if __name__ == "__main__":
    unittest.main()
