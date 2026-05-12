"""GitHub file browser for fetching XML specifications from remote repositories."""

from __future__ import annotations

import os
from dataclasses import dataclass

import requests


@dataclass
class GitHubFile:
    """Represents a file from GitHub."""

    name: str
    path: str
    sha: str
    download_url: str


class GitHubFileBrowser:
    """Browse and download files from GitHub repositories."""

    def __init__(
        self,
        token: str,
        owner: str,
        repo: str,
        path: str = "",
    ):
        """Initialize GitHub file browser.
        
        Args:
            token: GitHub personal access token
            owner: Repository owner
            repo: Repository name
            path: Path within repo (e.g., 'unconfirmed')
        """
        self.token = token
        self.owner = owner
        self.repo = repo
        self.path = path.strip("/")
        self.base_url = f"https://api.github.com/repos/{owner}/{repo}"
        self.headers = {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json",
        }

    def list_files(self) -> list[GitHubFile] | None:
        """Fetch list of XML files from GitHub path.
        
        Returns:
            List of GitHubFile objects or None if error
        """
        try:
            url = f"{self.base_url}/contents/{self.path}"
            response = requests.get(url, headers=self.headers, timeout=10)

            if response.status_code != 200:
                print(f"Error fetching files: {response.status_code} - {response.text}")
                return None

            data = response.json()
            if not isinstance(data, list):
                return None

            files = []
            for item in data:
                if item["type"] == "file" and item["name"].endswith(".xml"):
                    files.append(
                        GitHubFile(
                            name=item["name"],
                            path=item["path"],
                            sha=item["sha"],
                            download_url=item["download_url"],
                        )
                    )

            return sorted(files, key=lambda f: f.name)
        except requests.RequestException as e:
            print(f"Error connecting to GitHub: {e}")
            return None

    def download_file(self, file_path: str) -> str | None:
        """Download a file from GitHub.
        
        Args:
            file_path: Path to file in repo (e.g., 'unconfirmed/IB1_D001_IBN.xml')
        
        Returns:
            File content as string or None if error
        """
        try:
            url = f"{self.base_url}/contents/{file_path}"
            response = requests.get(url, headers=self.headers, timeout=10)

            if response.status_code != 200:
                print(f"Error downloading file: {response.status_code}")
                return None

            data = response.json()
            import base64

            content = base64.b64decode(data["content"]).decode("utf-8")
            return content
        except requests.RequestException as e:
            print(f"Error downloading from GitHub: {e}")
            return None
        except Exception as e:
            print(f"Error processing file: {e}")
            return None

    def group_files_by_system(
        self, files: list[GitHubFile]
    ) -> dict[str, list[GitHubFile]]:
        """Group files by system prefix.
        
        Extracts prefix before first underscore (e.g., 'IB1_D001' from 'IB1_D001_IBN.xml')
        
        Args:
            files: List of GitHubFile objects
        
        Returns:
            Dict mapping system prefix to list of files
        """
        groups: dict[str, list[GitHubFile]] = {}
        for file in files:
            # Extract system from filename: IB1_D001_IBN_... → IB1_D001
            parts = file.name.replace(".xml", "").split("_")
            if len(parts) >= 2:
                system = f"{parts[0]}_{parts[1]}"
            else:
                system = parts[0] if parts else "Unknown"

            if system not in groups:
                groups[system] = []
            groups[system].append(file)

        return dict(sorted(groups.items()))


def get_github_browser() -> GitHubFileBrowser | None:
    """Create GitHubFileBrowser from environment variables.
    
    Returns:
        GitHubFileBrowser instance or None if config missing
    """
    from dotenv import load_dotenv

    load_dotenv()

    token = os.getenv("GITHUB_TOKEN")
    owner = os.getenv("GITHUB_REPO_OWNER")
    repo = os.getenv("GITHUB_REPO_NAME")
    path = os.getenv("GITHUB_REPO_PATH", "unconfirmed")

    if not all([token, owner, repo]):
        print("Error: Missing GitHub configuration in .env")
        return None

    return GitHubFileBrowser(token, owner, repo, path)
