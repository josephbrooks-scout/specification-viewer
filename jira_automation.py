"""Reusable Jira helpers for creating issues from specification blocks."""

from __future__ import annotations

from dataclasses import dataclass

import requests
from requests.auth import HTTPBasicAuth


@dataclass
class JiraResult:
    """Result of a Jira operation."""

    ok: bool
    message: str
    issue_key: str | None = None


class JiraClient:
    """Client for interacting with Jira Cloud REST API v3."""

    def __init__(self, jira_url: str, username: str, api_token: str):
        self.jira_url = jira_url.rstrip("/")
        self.auth = HTTPBasicAuth(username, api_token)
        self.headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def test_connection(self) -> JiraResult:
        """Validate credentials against the current Jira instance."""
        try:
            response = requests.get(
                f"{self.jira_url}/rest/api/3/myself",
                auth=self.auth,
                headers=self.headers,
                timeout=10,
            )
        except requests.RequestException as exc:
            return JiraResult(ok=False, message=f"Connection error: {exc}")

        if response.status_code == 200:
            return JiraResult(ok=True, message="Successfully connected to Jira")

        return JiraResult(
            ok=False,
            message=f"Connection failed ({response.status_code}): {response.text}",
        )

    def create_issue(
        self,
        project_key: str,
        summary: str,
        issue_type: str = "Task",
        parent_key: str | None = None,
    ) -> JiraResult:
        """Create an issue and return a structured result."""
        fields: dict[str, object] = {
            "project": {"key": project_key},
            "summary": summary,
            "issuetype": {"name": issue_type},
        }
        if parent_key:
            fields["parent"] = {"key": parent_key}

        payload = {"fields": fields}

        try:
            response = requests.post(
                f"{self.jira_url}/rest/api/3/issues",
                json=payload,
                auth=self.auth,
                headers=self.headers,
                timeout=10,
            )
        except requests.RequestException as exc:
            return JiraResult(ok=False, message=f"Create issue error: {exc}")

        if response.status_code in (200, 201):
            body = response.json()
            key = body.get("key")
            return JiraResult(ok=True, message="Issue created", issue_key=key)

        return JiraResult(
            ok=False,
            message=f"Create issue failed ({response.status_code}): {response.text}",
        )


def format_task_title(title: str) -> str:
    """Normalize titles for Jira summaries."""
    return title.strip().lower().replace(" ", "_")


def collect_block_titles(blocks: list, text_reader) -> list[str]:
    """Collect non-empty block titles from parsed XML blocks."""
    titles: list[str] = []
    for block in blocks:
        title = text_reader(block, "NAME").strip()
        if title:
            titles.append(title)
    return titles
