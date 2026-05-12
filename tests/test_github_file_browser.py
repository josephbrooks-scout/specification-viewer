"""Unit tests for GitHub file browser."""

import unittest
from unittest.mock import Mock, patch

from github_file_browser import GitHubFile, GitHubFileBrowser


class TestGitHubFileBrowser(unittest.TestCase):
    def setUp(self):
        self.browser = GitHubFileBrowser(
            token="test_token",
            owner="scout-motors",
            repo="vdiag-commissioning-specifications",
            path="unconfirmed",
        )

    @patch("github_file_browser.requests.get")
    def test_list_files_success(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [
            {
                "name": "IB1_D001_IBN_test.xml",
                "path": "unconfirmed/IB1_D001_IBN_test.xml",
                "sha": "abc123",
                "type": "file",
                "download_url": "https://raw.githubusercontent.com/...",
            },
            {
                "name": "IB1_D009_JICM_test.xml",
                "path": "unconfirmed/IB1_D009_JICM_test.xml",
                "sha": "def456",
                "type": "file",
                "download_url": "https://raw.githubusercontent.com/...",
            },
        ]
        mock_get.return_value = mock_response

        result = self.browser.list_files()
        self.assertIsNotNone(result)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0].name, "IB1_D001_IBN_test.xml")

    @patch("github_file_browser.requests.get")
    def test_list_files_filters_xml_only(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [
            {
                "name": "spec.xml",
                "path": "unconfirmed/spec.xml",
                "sha": "abc123",
                "type": "file",
                "download_url": "...",
            },
            {
                "name": "readme.md",
                "path": "unconfirmed/readme.md",
                "sha": "def456",
                "type": "file",
                "download_url": "...",
            },
        ]
        mock_get.return_value = mock_response

        result = self.browser.list_files()
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].name, "spec.xml")

    @patch("github_file_browser.requests.get")
    def test_download_file_success(self, mock_get):
        import base64

        mock_response = Mock()
        mock_response.status_code = 200
        xml_content = "<?xml version='1.0'?><root></root>"
        mock_response.json.return_value = {
            "content": base64.b64encode(xml_content.encode()).decode()
        }
        mock_get.return_value = mock_response

        result = self.browser.download_file("unconfirmed/test.xml")
        self.assertEqual(result, xml_content)

    def test_group_files_by_system(self):
        files = [
            GitHubFile("IB1_D001_IBN_test.xml", "path", "sha", "url"),
            GitHubFile("IB1_D001_JICM_test.xml", "path", "sha", "url"),
            GitHubFile("IB1_D009_MFE_test.xml", "path", "sha", "url"),
        ]

        groups = self.browser.group_files_by_system(files)
        self.assertEqual(len(groups), 2)
        self.assertIn("IB1_D001", groups)
        self.assertIn("IB1_D009", groups)
        self.assertEqual(len(groups["IB1_D001"]), 2)
        self.assertEqual(len(groups["IB1_D009"]), 1)


if __name__ == "__main__":
    unittest.main()
