# Specification Viewer

A Scout-themed XML Specification Viewer built with Streamlit.

This application allows users to upload Volkswagen / Scout XML specification files and view the content in an IPPP-style layout. It provides navigation through document information, procedures, blocks, steps, diagnostic information, parameters, conditions, links, and REST / HTTP requests.

## Features

- Upload and parse XML specification files

- IPPP-style three-panel layout

- Document information viewer

- Procedure, block, and step navigation

- Diagnostic service and diagnostic parameter display

- REST / HTTP request display with input/output payloads

- Jira automation from BLOCK names (test connection, preview transformed titles, create issues)

- English / Deutsch language toggle

- Scout-themed interface

- Local browser-based app using Streamlit

## Current Limitation and Required Fix

- Current limitation: in some environments users may need to paste a manual GitHub raw file URL to load remote XML files.
- Required fix: remove manual URL entry and automatically discover all project XML files from the configured GitHub repository/path.
- Required UI behavior: present all current XML files in grouped/filterable selectors (for example by system folder), so users can load files directly from the sidebar.

## Jira Automation

The app includes a Jira automation panel in the sidebar.

1. Upload an XML specification file.
2. Open the `Jira Automation` expander in the sidebar.
3. Enter:
	- Jira URL (for example, `https://your-domain.atlassian.net`)
	- Jira username/email
	- Jira API token
	- Jira project key
	- Optional parent issue key (required for `Sub-task` type)
4. Use:
	- `Test Jira Connection` to verify credentials
	- `Preview Task Titles` to see transformed BLOCK names
	- `Create Jira Tasks` to create Jira issues from BLOCK names

BLOCK names are normalized using lowercase and underscore formatting before creation.

## Project Structure

```text
specification-viewer/

├── app.py
├── requirements.txt
├── run_mac.sh
├── README.md
└── .gitignore
```