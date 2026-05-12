"""Unit tests for Jira automation helpers."""

import unittest
from unittest.mock import Mock, patch

from jira_automation import JiraClient, collect_block_titles, format_task_title


class TestFormatTaskTitle(unittest.TestCase):
    def test_format_task_title_basic(self):
        self.assertEqual(format_task_title("Test Title"), "test_title")
        self.assertEqual(format_task_title("Another Example"), "another_example")

    def test_format_task_title_edge_cases(self):
        self.assertEqual(format_task_title(""), "")
        self.assertEqual(format_task_title("NoSpaces"), "nospaces")
        self.assertEqual(format_task_title("  Trim Me  "), "trim_me")


class TestCollectBlockTitles(unittest.TestCase):
    def test_collect_block_titles(self):
        blocks = ["b1", "b2", "b3"]

        def reader(block, _):
            return {"b1": "First Task", "b2": "", "b3": "Second Task"}[block]

        self.assertEqual(collect_block_titles(blocks, reader), ["First Task", "Second Task"])


class TestJiraClient(unittest.TestCase):
    def setUp(self):
        self.jira_url = "https://test.atlassian.net"
        self.username = "test@example.com"
        self.api_token = "test_token"
        self.client = JiraClient(self.jira_url, self.username, self.api_token)

    @patch("jira_automation.requests.get")
    def test_test_connection_success(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        result = self.client.test_connection()
        self.assertTrue(result.ok)
        mock_get.assert_called_once_with(
            f"{self.jira_url}/rest/api/3/myself",
            auth=self.client.auth,
            headers=self.client.headers,
            timeout=10,
        )

    @patch("jira_automation.requests.post")
    def test_create_issue_success(self, mock_post):
        mock_response = Mock()
        mock_response.status_code = 201
        mock_response.json.return_value = {"key": "TEST-123"}
        mock_post.return_value = mock_response

        result = self.client.create_issue("TEST", "Test Issue")
        self.assertTrue(result.ok)
        self.assertEqual(result.issue_key, "TEST-123")

        expected_payload = {
            "fields": {
                "project": {"key": "TEST"},
                "summary": "Test Issue",
                "issuetype": {"name": "Task"},
            }
        }
        mock_post.assert_called_once_with(
            f"{self.jira_url}/rest/api/3/issues",
            json=expected_payload,
            auth=self.client.auth,
            headers=self.client.headers,
            timeout=10,
        )


if __name__ == "__main__":
    unittest.main()
