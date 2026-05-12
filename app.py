import html
import base64
import os
from urllib.parse import urlparse
from pathlib import Path
import streamlit as st
import pandas as pd
import xml.etree.ElementTree as ET
import requests
from dotenv import load_dotenv

from jira_automation import JiraClient, collect_block_titles, format_task_title
from github_file_browser import get_github_browser


def normalize_github_file_url(url: str) -> tuple[str | None, str | None]:
    """Normalize supported GitHub URLs into a stable raw URL.

    Returns (normalized_url, error_message).
    """
    cleaned = url.strip()
    if cleaned.startswith("ehttp://") or cleaned.startswith("ehttps://"):
        cleaned = cleaned[1:]

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        return None, "URL must start with http:// or https://"

    host = parsed.netloc.lower()
    path = parsed.path.strip("/")

    if host == "raw.githubusercontent.com":
        # Support both:
        # /owner/repo/branch/path/to/file.xml
        # /owner/repo/refs/heads/branch/path/to/file.xml
        parts = path.split("/")
        if len(parts) < 4:
            return None, "Raw GitHub URL is incomplete"
        owner, repo = parts[0], parts[1]
        if len(parts) >= 6 and parts[2] == "refs" and parts[3] == "heads":
            branch = parts[4]
            file_path = "/".join(parts[5:])
        else:
            branch = parts[2]
            file_path = "/".join(parts[3:])
        normalized = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{file_path}"
        return normalized, None

    if host == "github.com":
        # Support /owner/repo/blob/branch/path/to/file.xml
        parts = path.split("/")
        if len(parts) >= 5 and parts[2] == "blob":
            owner, repo, branch = parts[0], parts[1], parts[3]
            file_path = "/".join(parts[4:])
            normalized = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{file_path}"
            return normalized, None
        return None, "Use a file URL (not a repository or folder URL)"

    return cleaned, None

st.set_page_config(page_title="Specification Viewer", layout="wide")

st.markdown(
    """
    <style>
    :root {
        --scout-navy: #0c2a3f;
        --scout-deep: #081b2b;
        --scout-orange: #ff5533;
        --scout-paper: #f3efe9;
        --scout-mist: #e6ded2;
        --scout-text: #1b2f40;
    }

    .stApp {
        background:
            radial-gradient(1300px 600px at 110% -10%, rgba(255, 85, 51, 0.09), transparent 62%),
            radial-gradient(900px 540px at -20% 30%, rgba(12, 42, 63, 0.14), transparent 72%),
            linear-gradient(180deg, var(--scout-paper) 0%, #f8f5f0 100%);
    }

    section.main > div {
        padding-top: 1rem;
    }

    .header-wrap {
        border: 1px solid rgba(12, 42, 63, 0.2);
        border-radius: 16px;
        padding: 1rem 1.25rem;
        background: linear-gradient(115deg, rgba(12, 42, 63, 0.7), rgba(8, 27, 43, 0.72));
        margin-bottom: 1rem;
    }

    .header-title {
        font-size: 2.2rem;
        font-weight: 800;
        color: #ffffff;
        margin-bottom: 0.15rem;
        text-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
    }

    .header-subtitle {
        color: #e8ddd0;
        font-size: 0.98rem;
        font-weight: 500;
        letter-spacing: 0.3px;
    }

    .panel {
        border: 1px solid rgba(12, 42, 63, 0.16);
        border-radius: 16px;
        padding: 1.25rem;
        background: rgba(255, 255, 255, 0.88);
        backdrop-filter: blur(2px);
        box-shadow: 0 6px 24px rgba(13, 29, 43, 0.06);
    }

    .sticky-panel {
        position: sticky;
        top: 1.25rem;
    }

    .scroll-panel {
        max-height: calc(100vh - 280px);
        overflow-y: auto;
        padding-right: 0.5rem;
    }

    .section-title {
        font-size: 1.5rem;
        font-weight: 800;
        color: #0a1f33;
        margin-bottom: 0.6rem;
        line-height: 1.3;
        letter-spacing: -0.4px;
    }

    .muted-text {
        color: #2d4557;
        font-size: 0.96rem;
        margin-bottom: 0.6rem;
        line-height: 1.45;
        font-weight: 500;
        letter-spacing: 0.1px;
    }

    .breadcrumb {
        border: 1px solid rgba(12, 42, 63, 0.18);
        border-radius: 12px;
        padding: 0.85rem 1rem;
        background: rgba(12, 42, 63, 0.05);
        color: #1b2f40;
        margin-bottom: 1.2rem;
        font-size: 0.93rem;
        line-height: 1.5;
        font-weight: 500;
    }

    div.stButton > button {
        width: 100%;
        text-align: left;
        justify-content: flex-start;
        align-items: center;
        border-radius: 12px;
        padding: 0.7rem 0.95rem;
        font-size: 0.94rem;
        line-height: 1.4;
        white-space: normal;
        word-wrap: break-word;
        overflow-wrap: break-word;
        min-height: 3rem;
        border: 1.5px solid rgba(12, 42, 63, 0.22);
        color: #0a1f33;
        background: rgba(255, 255, 255, 0.92);
        font-weight: 500;
        letter-spacing: 0.2px;
    }

    div.stButton > button:hover {
        border-color: #ff5533;
        box-shadow: 0 2px 8px rgba(255, 85, 51, 0.18);
        color: #0a1f33;
        background: rgba(255, 255, 255, 0.98);
    }

    div.stButton > button[kind="primary"] {
        background: linear-gradient(180deg, #ff6542 0%, #ff5533 100%);
        border-color: #ff4f2a;
        color: #ffffff;
        font-weight: 600;
        box-shadow: 0 2px 6px rgba(255, 85, 51, 0.25);
    }

    div.stButton > button[kind="primary"]:hover {
        background: linear-gradient(180deg, #ff5533 0%, #ff4d25 100%);
        box-shadow: 0 4px 12px rgba(255, 85, 51, 0.35);
    }

    div[data-testid="stVerticalBlock"] {
        gap: 0.42rem;
    }

    div[data-testid="stExpander"] {
        border: 1px solid rgba(12, 42, 63, 0.14);
        border-radius: 12px;
        background: rgba(12, 42, 63, 0.04);
        overflow: hidden;
    }

    div[data-testid="stExpander"] > details > summary {
        background: rgba(255, 255, 255, 0.85) !important;
        color: var(--scout-navy) !important;
    }

    div[data-testid="stExpander"] > details > summary:hover {
        background: rgba(12, 42, 63, 0.08) !important;
    }

    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, rgba(255, 255, 255, 0.96), rgba(243, 239, 233, 0.98)) !important;
    }

    section[data-testid="stSidebar"] * {
        color: var(--scout-text) !important;
    }

    section[data-testid="stSidebar"] [data-testid="stFileUploadDropzone"],
    section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"],
    section[data-testid="stSidebar"] [data-testid="stFileUploader"] > div,
    section[data-testid="stSidebar"] [data-testid="stFileUploader"] section {
        background: transparent !important;
        border: 2px solid rgba(255, 85, 51, 0.45) !important;
        border-radius: 14px !important;
        padding: 1.5rem !important;
        box-shadow: none !important;
    }

    section[data-testid="stSidebar"] [data-testid="stFileUploadDropzone"]:hover,
    section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"]:hover {
        border-color: #ff5533 !important;
        background: transparent !important;
        box-shadow: 0 0 0 2px rgba(255, 85, 51, 0.12) !important;
    }

    section[data-testid="stSidebar"] [data-testid="stFileUploadDropzone"] *,
    section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] *,
    section[data-testid="stSidebar"] [data-testid="stFileUploader"] * {
        color: #ff5533 !important;
        font-weight: 500 !important;
        font-size: 0.95rem !important;
    }

    section[data-testid="stSidebar"] [data-testid="stFileUploadDropzone"] small,
    section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] small {
        color: rgba(255, 85, 51, 0.85) !important;
    }

    section[data-testid="stSidebar"] [data-testid="stFileUploadDropzone"] button,
    section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] button,
    section[data-testid="stSidebar"] [data-testid="stFileUploader"] button {
        background: transparent !important;
        color: #ff5533 !important;
        border: 1.5px solid rgba(255, 85, 51, 0.45) !important;
    }

    section[data-testid="stSidebar"] [data-testid="stFileUploadDropzone"] button:hover,
    section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] button:hover,
    section[data-testid="stSidebar"] [data-testid="stFileUploader"] button:hover {
        background: rgba(255, 85, 51, 0.08) !important;
        color: #ff5533 !important;
        border-color: #ff5533 !important;
    }

    .stDataFrame {
        border-radius: 8px;
        background: rgba(255, 255, 255, 0.95) !important;
    }

    .stDataFrame tbody tr {
        background: rgba(255, 255, 255, 0.98) !important;
        color: #0a1f33 !important;
    }

    .stDataFrame tbody tr:hover {
        background: rgba(12, 42, 63, 0.08) !important;
    }

    .stDataFrame th {
        background: linear-gradient(135deg, rgba(12, 42, 63, 0.16), rgba(12, 42, 63, 0.12)) !important;
        color: #0a1f33 !important;
        font-weight: 700 !important;
        border-bottom: 2px solid rgba(12, 42, 63, 0.18) !important;
    }

    .stDataFrame td {
        color: #1b2f40 !important;
        font-weight: 500;
    }

    [data-testid="stCodeBlock"] pre,
    [data-testid="stCode"] pre {
        color: #f7fbff !important;
    }

    [data-testid="stCodeBlock"] span,
    [data-testid="stCode"] span,
    [data-testid="stCodeBlock"] code,
    [data-testid="stCode"] code {
        color: #f7fbff !important;
    }

    .stMarkdown {
        color: var(--scout-text) !important;
    }

    .stMetric {
        background: rgba(255, 255, 255, 0.9) !important;
        color: var(--scout-text) !important;
    }

    div[data-baseweb="input"] > div,
    div[data-baseweb="select"] > div,
    textarea {
        border-radius: 10px !important;
        border-color: rgba(12, 42, 63, 0.24) !important;
        background: rgba(255, 255, 255, 0.95) !important;
        color: var(--scout-text) !important;
    }

    div[data-baseweb="input"] input,
    div[data-baseweb="select"] input,
    textarea {
        color: var(--scout-text) !important;
    }

    /* Fix dropdown menu text readability */
    div[data-baseweb="select"] [role="option"] {
        color: var(--scout-text) !important;
        background: rgba(255, 255, 255, 0.95) !important;
    }

    div[data-baseweb="select"] [role="option"]:hover {
        background: rgba(12, 42, 63, 0.1) !important;
    }

    div[data-baseweb="select"] [role="listbox"] {
        background: rgba(255, 255, 255, 0.98) !important;
    }

    /* Ensure select button text is visible */
    [data-testid="stSelectOption"] {
        color: var(--scout-text) !important;
    }

    hr {
        border-color: rgba(12, 42, 63, 0.18);
    }

    h1, h2, h3, h4, h5, h6 {
        color: var(--scout-navy) !important;
    }

    p, span, div, a {
        color: var(--scout-text) !important;
    }

    .stInfo, .stWarning, .stSuccess {
        background: rgba(255, 255, 255, 0.92) !important;
        border: 1px solid rgba(12, 42, 63, 0.16) !important;
        border-radius: 12px !important;
    }

    .stInfo p, .stWarning p, .stSuccess p {
        color: var(--scout-text) !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

TRANSLATIONS = {
    "English": {
        "title": "Specification Viewer",
        "subtitle": "procedure and specification viewer",
        "upload_xml": "Upload XML file",
        "document_info": "Document Information",
        "ib_description": "IB Description",
        "variants": "Variants",
        "objectives": "Objectives",
        "slaves": "Slaves / ECUs",
        "diagnostic_info": "Diagnostic Information",
        "environment": "Environment",
        "procedures": "Procedures",
        "blocks": "Blocks",
        "steps": "Steps",
        "parameters": "Parameters",
        "conditions": "Conditions",
        "links": "Links",
        "rest_requests": "REST / HTTP Requests",
        "revisions": "Revisions",
        "contacts": "Contacts",
        "details": "Details",
        "items": "Procedure Contents",
        "navigation": "Navigation",
        "select_item": "Select an item from the navigation tree.",
        "search": "Search blocks / steps",
        "no_xml": "Upload an XML file to begin.",
        "release_date": "Release Date",
        "no_procedures": "No PROCEDURE elements were found in this XML file.",
        "no_blocks": "No BLOCK elements were found in this XML file.",
        "selected": "Selected",
        "current_selection": "Current Selection",
        "document": "Document",
        "procedure": "Procedure",
        "block": "Block",
        "step": "Step",
        "summary": "Summary",
        "showing": "Showing",
        "diagnostic_service": "Diagnostic Service",
        "diagnostic_parameters": "Diagnostic Parameters",
        "headers": "Headers",
        "input": "Input",
        "output": "Output",
        "logo_missing": "Scout logo not found",
    },
    "Deutsch": {
        "title": "Spezifikationsanzeige",
        "subtitle": "Scout-Design für XML-Prozeduren und Spezifikationen",
        "upload_xml": "XML-Datei hochladen",
        "document_info": "Dokumenteninformation",
        "ib_description": "IB-Beschreibung",
        "variants": "Varianten",
        "objectives": "Ziele",
        "slaves": "Slaves / Steuergeräte",
        "diagnostic_info": "Diagnoseinformation",
        "environment": "Umgebung",
        "procedures": "Prozeduren",
        "blocks": "Blöcke",
        "steps": "Schritte",
        "parameters": "Parameter",
        "conditions": "Bedingungen",
        "links": "Links",
        "rest_requests": "REST / HTTP-Anfragen",
        "revisions": "Revisionen",
        "contacts": "Kontakte",
        "details": "Details",
        "items": "Prozedurinhalt",
        "navigation": "Navigation",
        "select_item": "Wählen Sie ein Element aus der Navigationsstruktur.",
        "search": "Blöcke / Schritte suchen",
        "no_xml": "XML-Datei hochladen, um zu beginnen.",
        "release_date": "Freigabedatum",
        "no_procedures": "Keine PROCEDURE-Elemente in dieser XML-Datei gefunden.",
        "no_blocks": "Keine BLOCK-Elemente in dieser XML-Datei gefunden.",
        "selected": "Ausgewählt",
        "current_selection": "Aktuelle Auswahl",
        "document": "Dokument",
        "procedure": "Prozedur",
        "block": "Block",
        "step": "Schritt",
        "summary": "Zusammenfassung",
        "showing": "Angezeigt",
        "diagnostic_service": "Diagnoseservice",
        "diagnostic_parameters": "Diagnoseparameter",
        "headers": "Header",
        "input": "Eingabe",
        "output": "Ausgabe",
        "logo_missing": "Scout-Logo nicht gefunden",
    },
}

TEXT_TRANSLATIONS = {
    "Inbetriebnahme (konstruktiv bedingt)": "Commissioning (design-dependent)",
    "Absicherung Inbetriebnahme": "Commissioning validation",
    "Inbetriebnahme": "Commissioning",
    "No Recommendation": "No recommendation",
    "Verbauprüfung": "Assembly check",
    "Verbaupruefung": "Assembly check",
    "ZDC schreiben": "ZDC write",
    "ZDC prüfen": "ZDC check",
    "ZDC pruefen": "ZDC check",
    "Ereignisspeicher prüfen": "Diagnostic memory check",
    "Ereignisspeicher pruefen": "Diagnostic memory check",
    "Einbaulage kalibrieren": "Mounting position calibration",
    "Messwert lesen": "Read measurement value",
    "Routine starten": "Start routine",
    "Routine stoppen": "Stop routine",
    "Softwareversion lesen": "Read software version",
    "Hardwareversion lesen": "Read hardware version",
    "Hardwareteilenummer lesen": "Read hardware part number",
    "FAZIT-Identifikation lesen": "Read FAZIT identification",
    "Gurtschlossschalter": "Belt buckle switch",
    "Fahrer": "Driver",
    "Beifahrer": "Passenger",
    "2. Reihe": "2nd row",
    "3. Reihe": "3rd row",
    "hinter": "rear",
    "Mitte": "middle",
}

language = st.sidebar.radio("Language / Sprache", ["English", "Deutsch"])


def tr(key):
    return TRANSLATIONS[language].get(key, key)


def translate_text(value):
    if language == "Deutsch":
        return value
    if not isinstance(value, str):
        return value

    translated = value
    for german, english_text in TEXT_TRANSLATIONS.items():
        translated = translated.replace(german, english_text)
    return translated


def clean_tag(tag):
    return tag.split("}", 1)[-1] if "}" in tag else tag


def get_child_text(parent, tag):
    if parent is None:
        return ""
    for child in parent:
        if clean_tag(child.tag) == tag:
            return child.text.strip() if child.text else ""
    return ""


def get_element_text(element):
    if element is None:
        return ""
    return "".join(element.itertext()).strip()


def clean_df(rows, translate=True):
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out = out.drop_duplicates()
    if translate:
        for col in out.columns:
            out[col] = out[col].apply(translate_text)
    return out


def make_field_table(data):
    rows = []
    for key, value in data.items():
        if value is not None and str(value).strip() != "":
            rows.append({"Field": key, "Value": translate_text(str(value))})
    return pd.DataFrame(rows)


def parse_contacts(root):
    return clean_df(
        [
            {
                "Name": get_child_text(c, "NAME"),
                "Company": get_child_text(c, "COMPANY"),
                "Department": get_child_text(c, "DEPARTMENT"),
                "Role": get_child_text(c, "ROLE"),
                "Phone": get_child_text(c, "PHONE"),
                "Email": get_child_text(c, "MAIL"),
            }
            for c in root.findall(".//CONTACT")
        ]
    )


def parse_revisions(root):
    return clean_df(
        [
            {
                "Version": get_child_text(r, "VERSION"),
                "Date": get_child_text(r, "DATE"),
                "Change": get_child_text(r, "CHANGE"),
                "Tool": get_child_text(r, "TOOL"),
            }
            for r in root.findall(".//DOC-REVISION")
        ]
    )


def parse_variants(root):
    return clean_df(
        [
            {
                "Name": get_child_text(v, "NAME"),
                "Product ID": get_child_text(v, "PRODUCT-ID"),
                "Description": get_child_text(v, "DESC"),
            }
            for v in root.findall(".//IB-VARIANT")
        ]
    )


def parse_objectives(root):
    return clean_df(
        [
            {"Objective": o.text.strip() if o.text else ""}
            for o in root.findall(".//OBJECTIVE")
        ]
    )


def parse_slaves(root):
    return clean_df(
        [
            {
                "Name": get_child_text(s, "NAME"),
                "ECU ID": get_child_text(s, "ECU-ID"),
            }
            for s in root.findall(".//SLAVE")
        ]
    )


def parse_diag_infos(root):
    rows = []
    for d in root.findall(".//DIAG-INFO"):
        pdx = d.find("PDX")
        rows.append(
            {
                "Diagnostic Protocol": get_child_text(d, "DIAG-PROTOCOL"),
                "Transport Protocol": get_child_text(d, "TRANSPORT-PROTOCOL"),
                "ECU ID": get_child_text(d, "ECU-ID"),
                "PDX Name": get_child_text(pdx, "NAME") if pdx is not None else "",
            }
        )
    return clean_df(rows)


def parse_environment(root):
    rows = []

    for p in root.findall(".//PRE-CONDITION"):
        rows.append(
            {
                "Type": "Pre-condition",
                "Text": p.text.strip() if p.text else "",
                "P Relevant": p.attrib.get("pRelevant", ""),
                "KD Relevant": p.attrib.get("kdRelevant", ""),
            }
        )

    for a in root.findall(".//ACCESS-AUTHORISATION"):
        rows.append(
            {
                "Type": "Access Authorisation",
                "Text": f"{get_child_text(a, 'NAME')} - {get_child_text(a, 'DESC')}",
                "P Relevant": "",
                "KD Relevant": "",
            }
        )

    environment = root.find("ENVIRONMENT")
    transport_mode = get_child_text(environment, "TRANSPORT-MODE")

    if transport_mode:
        rows.append(
            {
                "Type": "Transport Mode",
                "Text": transport_mode,
                "P Relevant": "",
                "KD Relevant": "",
            }
        )

    return clean_df(rows)


def parse_block_parameters(block):
    return clean_df(
        [
            {
                "Key": get_child_text(p, "KEY"),
                "Datatype": get_child_text(p, "DATATYPE"),
                "Value": get_child_text(p, "VALUE"),
                "Default": get_child_text(p, "DEFAULT"),
                "Optional": p.attrib.get("optional", ""),
                "Description": get_child_text(p, "DESC"),
            }
            for p in block.findall(".//PARAMETER")
        ]
    )


def parse_block_conditions(block):
    rows = []
    conditions = block.find("CONDITIONS")
    if conditions is not None:
        for child in conditions:
            rows.append(
                {
                    "Condition Type": clean_tag(child.tag),
                    "Value": child.text.strip() if child.text else "",
                }
            )
    return clean_df(rows)


def parse_block_links(block):
    return clean_df(
        [
            {
                "Name": get_child_text(link, "NAME"),
                "URL": get_child_text(link, "URL"),
            }
            for link in block.findall(".//LINK")
        ]
    )


def parse_steps(block):
    rows = []
    for i, step in enumerate(block.findall(".//STEP")):
        service = step.find("DIAG-SERVICE")
        diag_params = step.find("DIAG-PARAMETERS")
        rows.append(
            {
                "Index": i,
                "Name": get_child_text(step, "NAME"),
                "Description": get_child_text(step, "DESC"),
                "Cyclic": step.attrib.get("cyclic", ""),
                "Service ID": get_child_text(service, "SERVICE-IDENTIFIER") if service is not None else "",
                "Service Name": get_child_text(service, "LONG-NAME") if service is not None else "",
                "Short Service Name": get_child_text(service, "SHORT-NAME") if service is not None else "",
                "Data Identifier": get_child_text(diag_params, "DATA-IDENTIFIER") if diag_params is not None else "",
                "REST Requests": len(step.findall(".//RESTFUL-API-REQUEST")),
            }
        )
    return clean_df(rows)


def parse_diag_parameters(step):
    rows = []
    for p in step.findall(".//DIAG-PARAMETER"):
        value_proxy = p.find("VALUE-PROXY")
        rows.append(
            {
                "Long Name": get_child_text(p, "LONG-NAME"),
                "Short Name": get_child_text(p, "SHORT-NAME"),
                "Message Type": get_child_text(p, "MESSAGE-TYPE"),
                "Response Short Name": get_child_text(p, "RESPONSE-SHORT-NAME"),
                "Path": get_child_text(p, "PATH"),
                "Datatype": get_child_text(p, "DATATYPE"),
                "Value": get_child_text(value_proxy, "VALUE") if value_proxy is not None else "",
            }
        )
    return clean_df(rows)


def parse_rest_requests(scope):
    rows = []
    for i, request in enumerate(scope.findall(".//RESTFUL-API-REQUEST"), start=1):
        rows.append(
            {
                "Request #": i,
                "Method": get_child_text(request, "METHOD"),
                "URI": get_child_text(request, "URI"),
                "Headers": get_element_text(request.find("HEADERS")),
                "Input": get_element_text(request.find("INPUT")),
                "Output": get_element_text(request.find("OUTPUT")),
            }
        )
    return clean_df(rows, translate=False)


def find_procedure_index_for_block(blocks_list, procedures_list, block_index):
    if block_index is None or block_index < 0 or block_index >= len(blocks_list):
        return None

    target_block = blocks_list[block_index]

    for p_index, procedure in enumerate(procedures_list):
        if target_block in procedure.findall(".//BLOCK"):
            return p_index
    return None


def get_breadcrumb(root_name, procedures_list, blocks_list):
    kind = st.session_state.selected_kind
    pieces = [f"{tr('document')}: {root_name}"]

    if kind == "procedure":
        p_index = st.session_state.selected_procedure_index
        if p_index is not None and 0 <= p_index < len(procedures_list):
            pieces.append(f"{tr('procedure')}: {translate_text(get_child_text(procedures_list[p_index], 'NAME'))}")

    elif kind == "block":
        b_index = st.session_state.selected_block_index
        p_index = find_procedure_index_for_block(blocks_list, procedures_list, b_index)

        if p_index is not None:
            pieces.append(f"{tr('procedure')}: {translate_text(get_child_text(procedures_list[p_index], 'NAME'))}")

        if b_index is not None and 0 <= b_index < len(blocks_list):
            pieces.append(f"{tr('block')}: {translate_text(get_child_text(blocks_list[b_index], 'NAME'))}")

    elif kind == "step":
        b_index = st.session_state.selected_block_index
        s_index = st.session_state.selected_step_index
        p_index = find_procedure_index_for_block(blocks_list, procedures_list, b_index)

        if p_index is not None:
            pieces.append(f"{tr('procedure')}: {translate_text(get_child_text(procedures_list[p_index], 'NAME'))}")

        if b_index is not None and 0 <= b_index < len(blocks_list):
            block = blocks_list[b_index]
            pieces.append(f"{tr('block')}: {translate_text(get_child_text(block, 'NAME'))}")

            steps = block.findall(".//STEP")
            if s_index is not None and 0 <= s_index < len(steps):
                pieces.append(f"{tr('step')}: {translate_text(get_child_text(steps[s_index], 'NAME'))}")

    return "  |  ".join(pieces)


def set_selection(kind, **kwargs):
    st.session_state.selected_kind = kind
    for key, value in kwargs.items():
        st.session_state[key] = value


for key, value in {
    "selected_kind": "document",
    "selected_procedure_index": None,
    "selected_block_index": None,
    "selected_step_index": None,
}.items():
    if key not in st.session_state:
        st.session_state[key] = value


logo_candidates = [
    "scout_logo.svg",
    "scout_logo.png",
    "scout_logo.jpg",
    "logo.svg",
    "logo.png",
]
logo_path = next((Path(__file__).with_name(name) for name in logo_candidates if Path(__file__).with_name(name).exists()), None)

vehicle_candidates = [
    "scout background.jpg",
    "scout background.jpeg",
    "background.jpg",
    "background.jpeg",
    "vehicle_background.jpg",
    "vehicle_background.jpeg",
    "scout_vehicle_front.png",
    "scout_vehicle_front.jpg",
    "scout_vehicle_front.jpeg",
    "scout_vehicle_side.png",
    "scout_vehicle_side.jpg",
    "scout_vehicle_side.jpeg",
    "vehicle_front.png",
    "vehicle_front.jpg",
    "vehicle_front.jpeg",
]
vehicle_path = next((Path(__file__).with_name(name) for name in vehicle_candidates if Path(__file__).with_name(name).exists()), None)

xml_file = st.sidebar.file_uploader(tr("upload_xml"), type=["xml"])

# GitHub Remote Files Browser
st.sidebar.markdown("---")
st.sidebar.markdown("**Remote Files (GitHub)**")

browser = get_github_browser()
github_file = None

if browser:
    try:
        files = browser.list_files()
        if files:
            # Group files by system
            groups = browser.group_files_by_system(files)
            
            # System selector
            system = st.sidebar.selectbox(
                "Select System",
                options=list(groups.keys()),
                key="github_system_select"
            )
            
            # File selector for selected system
            if system and system in groups:
                file_names = [f.name for f in groups[system]]
                selected_file_name = st.sidebar.selectbox(
                    "Select File",
                    options=file_names,
                    key="github_file_select"
                )
                
                # Find the selected file object
                selected_file = next((f for f in groups[system] if f.name == selected_file_name), None)
                
                # Load button
                if st.sidebar.button("Load from GitHub", use_container_width=True):
                    if selected_file:
                        with st.spinner("Downloading file..."):
                            content = browser.download_file(selected_file.path)
                            if content:
                                github_file = content
                                st.session_state.github_file_loaded = True
                                st.success(f"Loaded: {selected_file.name}")
                            else:
                                st.error("Failed to download file from GitHub")
        else:
            st.sidebar.warning("No XML files found in remote repository")
    except Exception as e:
        st.sidebar.error(f"Error accessing remote files: {e}")
else:
    st.sidebar.warning("GitHub integration not configured")

# Fallback: Manual GitHub file URL loader
# TODO: Replace this manual URL flow with automatic recursive discovery of all
# XML files under configured repository paths so users can browse/select files
# directly from the UI without pasting URLs.
st.sidebar.markdown("---")
st.sidebar.markdown("**Manual File URL**")
manual_url = st.sidebar.text_input(
    "Paste raw GitHub URL",
    placeholder="https://raw.githubusercontent.com/...",
    key="github_manual_url"
)

if manual_url and st.sidebar.button("Load from URL", use_container_width=True):
    try:
        with st.spinner("Downloading file..."):
            normalized_url, normalize_error = normalize_github_file_url(manual_url)
            if normalize_error:
                st.error(normalize_error)
                response = None
            else:
                # Use PAT from .env for private/SAML-protected repositories.
                # This avoids relying on temporary query tokens in pasted URLs.
                load_dotenv()
                token = os.getenv("GITHUB_TOKEN")
                headers = {"Accept": "application/vnd.github.raw"}
                if token:
                    headers["Authorization"] = f"token {token}"
                response = requests.get(normalized_url, headers=headers, timeout=15)

            if response is None:
                pass
            elif response.status_code == 200:
                github_file = response.text
                st.session_state.github_file_loaded = True
                st.success(f"Loaded from URL")
            else:
                st.error(f"Failed to download (HTTP {response.status_code})")
    except Exception as e:
        st.error(f"Error loading file: {e}")

# Determine which file to use: uploaded or remote
if xml_file and not github_file:
    file_to_process = xml_file
elif github_file:
    file_to_process = github_file
else:
    file_to_process = None

vehicle_bg_style = ""
if vehicle_path is not None:
    suffix = vehicle_path.suffix.lower().lstrip(".")
    if suffix == "jpg":
        suffix = "jpeg"
    encoded_vehicle = base64.b64encode(vehicle_path.read_bytes()).decode("ascii")
    vehicle_bg_style = (
        "background-image: linear-gradient(140deg, rgba(12,42,63,0.30), rgba(255,85,51,0.15)), "
        f"url('data:image/{suffix};base64,{encoded_vehicle}');"
        " background-size: cover; background-position: center;"
    )

if not file_to_process:
    col1, col2, col3 = st.columns([0.2, 2.6, 0.2])
    with col2:
        logo_html = ""
        if logo_path is not None:
            if logo_path.suffix.lower() == ".svg":
                logo_svg = logo_path.read_text(encoding="utf-8")
                logo_svg = logo_svg.replace('fill="#002733"', 'fill="#ff5533"')
                logo_svg = logo_svg.replace("fill='#002733'", "fill='#ff5533'")
                logo_svg = logo_svg.replace('width="174"', 'width="340"')
                logo_svg = logo_svg.replace('height="100"', 'height="196"')
                logo_html = f'<div style="display:flex; justify-content:center; margin-bottom:0.05rem; width:100%;">{logo_svg}</div>'
            else:
                logo_left, logo_center, logo_right = st.columns([1, 1.8, 1])
                with logo_center:
                    st.image(str(logo_path), width=340)

        st.markdown(
            f"""
<div style="text-align: center; display: flex; flex-direction: column; align-items: center; padding: 0 0 0.7rem; margin-top: -0.2rem;">
    {logo_html}
    <div style="font-size: 1.58rem; color: #0a1f33; margin-top: -0.95rem; margin-bottom: 0.45rem; font-weight: 700; letter-spacing: 0.2px; width: 100%;">Specification Viewer</div>
    {f'<div style="width: min(1240px, 94vw); border-radius: 16px; overflow: hidden; box-shadow: 0 4px 16px rgba(12,42,63,0.1); height: 300px; {vehicle_bg_style}"></div>' if vehicle_bg_style else ''}
</div>
            """,
            unsafe_allow_html=True,
        )
    st.stop()

try:
    if isinstance(file_to_process, str):
        # File content from GitHub
        root = ET.fromstring(file_to_process)
    else:
        # Uploaded file object
        tree = ET.parse(file_to_process)
        root = tree.getroot()
except ET.ParseError as e:
    st.error(f"Invalid XML file: {e}")
    st.stop()
except Exception as e:
    st.error(f"Could not read XML file: {e}")
    st.stop()

procedures = root.findall(".//PROCEDURE")
blocks = root.findall(".//BLOCK")

if not procedures:
    st.warning(tr("no_procedures"))

if not blocks:
    st.warning(tr("no_blocks"))

contacts_df = parse_contacts(root)
revisions_df = parse_revisions(root)
variants_df = parse_variants(root)
objectives_df = parse_objectives(root)
slaves_df = parse_slaves(root)
diag_df = parse_diag_infos(root)
environment_df = parse_environment(root)

# Jira automation state is kept in session so users can create issues in batches.
if "jira_results" not in st.session_state:
    st.session_state.jira_results = []

with st.sidebar.expander("Jira Automation", expanded=False):
    jira_url = st.text_input("Jira URL", placeholder="https://your-domain.atlassian.net")
    jira_username = st.text_input("Jira Username / Email")
    jira_api_token = st.text_input("Jira API Token", type="password")
    jira_project_key = st.text_input("Project Key", placeholder="PROJ")
    jira_parent_key = st.text_input("Parent Issue Key (optional)", placeholder="PROJ-123")
    jira_issue_type = st.selectbox("Issue Type", ["Task", "Sub-task"])

    block_titles = collect_block_titles(blocks, get_child_text)
    transformed_titles = [format_task_title(title) for title in block_titles]

    if st.button("Test Jira Connection", use_container_width=True):
        if not jira_url or not jira_username or not jira_api_token:
            st.error("Please provide Jira URL, username, and API token.")
        else:
            client = JiraClient(jira_url, jira_username, jira_api_token)
            result = client.test_connection()
            if result.ok:
                st.success(result.message)
            else:
                st.error(result.message)

    if st.button("Preview Task Titles", use_container_width=True):
        if not transformed_titles:
            st.info("No BLOCK names found in this XML.")
        else:
            preview_df = pd.DataFrame(
                {
                    "Original": block_titles,
                    "Transformed": transformed_titles,
                }
            )
            st.dataframe(preview_df, use_container_width=True, hide_index=True)

    if st.button("Create Jira Tasks", use_container_width=True, type="primary"):
        if not jira_url or not jira_username or not jira_api_token:
            st.error("Please provide Jira URL, username, and API token.")
        elif not jira_project_key:
            st.error("Project key is required.")
        elif not transformed_titles:
            st.error("No BLOCK names found to create tasks.")
        elif jira_issue_type == "Sub-task" and not jira_parent_key:
            st.error("Parent issue key is required for Sub-task creation.")
        else:
            client = JiraClient(jira_url, jira_username, jira_api_token)
            created_count = 0
            failed_count = 0
            results = []

            for transformed in transformed_titles:
                response = client.create_issue(
                    project_key=jira_project_key,
                    summary=transformed,
                    issue_type=jira_issue_type,
                    parent_key=jira_parent_key or None,
                )
                if response.ok:
                    created_count += 1
                else:
                    failed_count += 1

                results.append(
                    {
                        "Summary": transformed,
                        "Status": "Created" if response.ok else "Failed",
                        "Issue Key": response.issue_key or "",
                        "Details": response.message,
                    }
                )

            st.session_state.jira_results = results
            if created_count:
                st.success(f"Created {created_count} issue(s).")
            if failed_count:
                st.warning(f"Failed to create {failed_count} issue(s).")

    if st.session_state.jira_results:
        st.markdown("Latest Jira Run")
        st.dataframe(pd.DataFrame(st.session_state.jira_results), use_container_width=True, hide_index=True)

doc_name = get_child_text(root, "NAME") or clean_tag(root.tag)
release_date = get_child_text(root, "RELEASE-DATE")
ibn_required = get_child_text(root, "IBN-REQUIRED")

left, middle, right = st.columns([1.25, 1.15, 2.6])

with left:
    st.markdown(f'<div class="section-title">{tr("navigation")}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="muted-text">{tr("current_selection")}: {st.session_state.selected_kind.title()}</div>', unsafe_allow_html=True)

    if st.button(doc_name, use_container_width=True, type="primary" if st.session_state.selected_kind == "document" else "secondary"):
        set_selection("document")

    # Collapsible sections for better organization
    with st.expander(tr("document_info"), expanded=False):
        st.button(tr("document_info"), key="nav_document", use_container_width=True, on_click=lambda: set_selection("document"))
        st.button(tr("contacts"), key="nav_contacts", use_container_width=True, on_click=lambda: set_selection("contacts"))
        st.button(tr("revisions"), key="nav_revisions", use_container_width=True, on_click=lambda: set_selection("revisions"))

    with st.expander(tr("ib_description"), expanded=False):
        st.button(tr("variants"), key="nav_variants", use_container_width=True, on_click=lambda: set_selection("variants"))
        st.button(tr("objectives"), key="nav_objectives", use_container_width=True, on_click=lambda: set_selection("objectives"))
        st.button(tr("slaves"), key="nav_slaves", use_container_width=True, on_click=lambda: set_selection("slaves"))

    with st.expander(tr("diagnostic_info"), expanded=False):
        st.button(tr("diagnostic_info"), key="nav_diag", use_container_width=True, on_click=lambda: set_selection("diagnostic_info"))

    with st.expander(tr("environment"), expanded=False):
        st.button(tr("environment"), key="nav_env", use_container_width=True, on_click=lambda: set_selection("environment"))

    st.markdown("---")
    st.markdown(f'<div class="section-title">{tr("procedures")}</div>', unsafe_allow_html=True)
    search = st.text_input(tr("search"), key="tree_search")

    st.markdown('<div class="scroll-panel">', unsafe_allow_html=True)

    for p_index, procedure in enumerate(procedures):
        procedure_name = get_child_text(procedure, "NAME") or f"Procedure {p_index + 1}"
        translated_procedure = translate_text(procedure_name)
        procedure_blocks = procedure.findall(".//BLOCK")
        visible_blocks = []

        for b_index, block in enumerate(blocks):
            if block not in procedure_blocks:
                continue

            block_name = get_child_text(block, "NAME") or f"Block {b_index + 1}"
            translated_name = translate_text(block_name)
            step_names = " ".join(translate_text(get_child_text(s, "NAME")) for s in block.findall(".//STEP"))

            if search:
                search_value = search.lower()
                if search_value not in translated_name.lower() and search_value not in step_names.lower() and search_value not in translated_procedure.lower():
                    continue

            visible_blocks.append((b_index, translated_name))

        if search and not visible_blocks and search.lower() not in translated_procedure.lower():
            continue

        is_selected_procedure = (
            st.session_state.selected_kind in {"procedure", "block", "step"}
            and st.session_state.selected_procedure_index == p_index
        )

        if st.button(
            translated_procedure,
            key=f"procedure_{p_index}",
            use_container_width=True,
            type="primary" if is_selected_procedure else "secondary",
        ):
            set_selection("procedure", selected_procedure_index=p_index, selected_block_index=None, selected_step_index=None)

        if is_selected_procedure:
            for b_index, translated_name in visible_blocks:
                is_selected_block = (
                    st.session_state.selected_kind in {"block", "step"}
                    and st.session_state.selected_block_index == b_index
                )

                if st.button(
                    f"{b_index}. {translated_name}",
                    key=f"block_{b_index}",
                    use_container_width=True,
                    type="primary" if is_selected_block else "secondary",
                ):
                    set_selection(
                        "block",
                        selected_procedure_index=p_index,
                        selected_block_index=b_index,
                        selected_step_index=None,
                    )

    st.markdown('</div>', unsafe_allow_html=True)


with middle:
    st.markdown(f'<div class="section-title">{tr("items")}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="breadcrumb">{get_breadcrumb(doc_name, procedures, blocks)}</div>', unsafe_allow_html=True)

    kind = st.session_state.selected_kind

    if kind in {"document", "contacts", "revisions", "variants", "objectives", "slaves", "diagnostic_info", "environment"}:
        st.write(f"**{tr('summary')}**")
        st.write(doc_name)
        st.caption(f"{tr('release_date')}: {release_date}")

        summary_df = make_field_table(
            {
                tr("document"): doc_name,
                tr("release_date"): release_date,
                "IBN Required": ibn_required,
                "Procedures": len(procedures),
                "Blocks": len(blocks),
            }
        )
        st.dataframe(summary_df, use_container_width=True, hide_index=True)

    elif kind == "procedure":
        p_index = st.session_state.selected_procedure_index
        if p_index is not None and 0 <= p_index < len(procedures):
            procedure = procedures[p_index]
            st.write(f"**{translate_text(get_child_text(procedure, 'NAME'))}**")

            procedure_blocks = procedure.findall(".//BLOCK")
            for b_index, block in enumerate(blocks):
                if block in procedure_blocks:
                    name = translate_text(get_child_text(block, "NAME"))
                    selected = (
                        st.session_state.selected_kind in {"block", "step"}
                        and st.session_state.selected_block_index == b_index
                    )

                    if st.button(
                        f"{b_index}. {name}",
                        key=f"mid_block_{b_index}",
                        use_container_width=True,
                        type="primary" if selected else "secondary",
                    ):
                        set_selection("block", selected_block_index=b_index, selected_step_index=None)

    elif kind in {"block", "step"}:
        b_index = st.session_state.selected_block_index
        if b_index is not None and 0 <= b_index < len(blocks):
            block = blocks[b_index]
            st.write(f"**{translate_text(get_child_text(block, 'NAME'))}**")

            if st.button(
                tr("block"),
                key="mid_block_overview",
                use_container_width=True,
                type="primary" if st.session_state.selected_kind == "block" else "secondary",
            ):
                set_selection("block", selected_block_index=b_index, selected_step_index=None)

            st.markdown(f"#### {tr('steps')}")
            for s_index, step in enumerate(block.findall(".//STEP")):
                name = translate_text(get_child_text(step, "NAME") or f"Step {s_index + 1}")
                api_count = len(step.findall(".//RESTFUL-API-REQUEST"))

                label = f"{s_index + 1}. {name}"
                if api_count:
                    label += f" ({api_count} API)"

                is_selected_step = (
                    st.session_state.selected_kind == "step"
                    and st.session_state.selected_block_index == b_index
                    and st.session_state.selected_step_index == s_index
                )

                if st.button(
                    label,
                    key=f"mid_step_{b_index}_{s_index}",
                    use_container_width=True,
                    type="primary" if is_selected_step else "secondary",
                ):
                    set_selection("step", selected_block_index=b_index, selected_step_index=s_index)

with right:
    st.markdown(f'<div class="section-title">{tr("details")}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="breadcrumb">{get_breadcrumb(doc_name, procedures, blocks)}</div>', unsafe_allow_html=True)

    kind = st.session_state.selected_kind

    if kind == "document":
        st.markdown(f"## {doc_name}")
        st.dataframe(
            make_field_table(
                {
                    "Root": clean_tag(root.tag),
                    "Version": root.attrib.get("version", ""),
                    "ID": root.attrib.get("id", ""),
                    "Release Date": release_date,
                    "IBN Required": ibn_required,
                    "Blocks": len(blocks),
                    "Procedures": len(procedures),
                    "REST / HTTP Requests": len(root.findall(".//RESTFUL-API-REQUEST")),
                }
            ),
            use_container_width=True,
            hide_index=True,
        )

    elif kind == "contacts":
        st.markdown(f"## {tr('contacts')}")
        st.dataframe(contacts_df, use_container_width=True, hide_index=True)

    elif kind == "revisions":
        st.markdown(f"## {tr('revisions')}")
        st.dataframe(revisions_df, use_container_width=True, hide_index=True)

    elif kind == "variants":
        st.markdown(f"## {tr('variants')}")
        st.dataframe(variants_df, use_container_width=True, hide_index=True)

    elif kind == "objectives":
        st.markdown(f"## {tr('objectives')}")
        st.dataframe(objectives_df, use_container_width=True, hide_index=True)

    elif kind == "slaves":
        st.markdown(f"## {tr('slaves')}")
        st.dataframe(slaves_df, use_container_width=True, hide_index=True)

    elif kind == "diagnostic_info":
        st.markdown(f"## {tr('diagnostic_info')}")
        st.dataframe(diag_df, use_container_width=True, hide_index=True)

    elif kind == "environment":
        st.markdown(f"## {tr('environment')}")
        st.dataframe(environment_df, use_container_width=True, hide_index=True)

    elif kind == "procedure":
        p_index = st.session_state.selected_procedure_index
        if p_index is not None and 0 <= p_index < len(procedures):
            procedure = procedures[p_index]
            st.markdown(f"## {translate_text(get_child_text(procedure, 'NAME'))}")

            rows = []
            procedure_blocks = procedure.findall(".//BLOCK")

            for b_index, block in enumerate(blocks):
                if block in procedure_blocks:
                    rows.append(
                        {
                            "Index": b_index,
                            "Block": translate_text(get_child_text(block, "NAME")),
                            "Steps": len(block.findall(".//STEP")),
                            "REST Requests": len(block.findall(".//RESTFUL-API-REQUEST")),
                            "Optional": block.attrib.get("optional", ""),
                            "P Relevant": block.attrib.get("P-relevant", ""),
                            "KD Relevant": block.attrib.get("KD-relevant", ""),
                        }
                    )

            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    elif kind == "block":
        b_index = st.session_state.selected_block_index
        if b_index is not None and 0 <= b_index < len(blocks):
            block = blocks[b_index]
            ibnz = block.find("IBNZ")

            st.markdown(f"## {translate_text(get_child_text(block, 'NAME'))}")

            st.dataframe(
                make_field_table(
                    {
                        "English Name": get_child_text(block, "NAME_EN"),
                        "Description": get_child_text(block, "DESC"),
                        "Category": get_child_text(block, "CATEGORY"),
                        "Area": get_child_text(block, "AREA"),
                        "Logical Link": get_child_text(block, "LOGICAL-LINK"),
                        "Diagnostic Session": get_child_text(block, "DIAGNOSTIC-SESSION"),
                        "VSI": get_child_text(ibnz, "VSI") if ibnz is not None else "",
                        "Optional": block.attrib.get("optional", ""),
                        "P Relevant": block.attrib.get("P-relevant", ""),
                        "KD Relevant": block.attrib.get("KD-relevant", ""),
                        "Standard IBNB": block.attrib.get("standardIBNB", ""),
                        "Shortname": block.attrib.get("shortname", ""),
                        "Version": block.attrib.get("version", ""),
                    }
                ),
                use_container_width=True,
                hide_index=True,
            )

            conditions = parse_block_conditions(block)
            parameters = parse_block_parameters(block)
            steps_df = parse_steps(block)
            requests = parse_rest_requests(block)
            links = parse_block_links(block)

            if not conditions.empty:
                with st.expander(tr("conditions"), expanded=True):
                    st.dataframe(conditions, use_container_width=True, hide_index=True)

            if not parameters.empty:
                with st.expander(tr("parameters"), expanded=False):
                    st.dataframe(parameters, use_container_width=True, hide_index=True)

            if not steps_df.empty:
                with st.expander(tr("steps"), expanded=True):
                    st.dataframe(steps_df, use_container_width=True, hide_index=True)

            if not requests.empty:
                with st.expander(tr("rest_requests"), expanded=True):
                    st.dataframe(
                        requests[[col for col in ["Request #", "Method", "URI"] if col in requests.columns]],
                        use_container_width=True,
                        hide_index=True,
                    )

            if not links.empty:
                with st.expander(tr("links"), expanded=False):
                    st.dataframe(links, use_container_width=True, hide_index=True)

    elif kind == "step":
        b_index = st.session_state.selected_block_index
        s_index = st.session_state.selected_step_index

        if b_index is not None and 0 <= b_index < len(blocks):
            block = blocks[b_index]
            step_list = block.findall(".//STEP")

            if s_index is not None and 0 <= s_index < len(step_list):
                step = step_list[s_index]
                st.markdown(f"## {translate_text(get_child_text(step, 'NAME'))}")

                service = step.find("DIAG-SERVICE")
                diag_params = step.find("DIAG-PARAMETERS")

                st.dataframe(
                    make_field_table(
                        {
                            "Parent Block": get_child_text(block, "NAME"),
                            "Description": get_child_text(step, "DESC"),
                            "Cyclic": step.attrib.get("cyclic", ""),
                            "Data Identifier": get_child_text(diag_params, "DATA-IDENTIFIER") if diag_params is not None else "",
                        }
                    ),
                    use_container_width=True,
                    hide_index=True,
                )

                if service is not None:
                    with st.expander(tr("diagnostic_service"), expanded=True):
                        st.dataframe(
                            make_field_table(
                                {
                                    "Service ID": get_child_text(service, "SERVICE-IDENTIFIER"),
                                    "Long Name": get_child_text(service, "LONG-NAME"),
                                    "Short Name": get_child_text(service, "SHORT-NAME"),
                                }
                            ),
                            use_container_width=True,
                            hide_index=True,
                        )

                diag_parameter_df = parse_diag_parameters(step)
                if not diag_parameter_df.empty:
                    with st.expander(tr("diagnostic_parameters"), expanded=True):
                        st.dataframe(diag_parameter_df, use_container_width=True, hide_index=True)

                request_df = parse_rest_requests(step)
                if not request_df.empty:
                    with st.expander(tr("rest_requests"), expanded=True):
                        st.dataframe(
                            request_df[[col for col in ["Request #", "Method", "URI"] if col in request_df.columns]],
                            use_container_width=True,
                            hide_index=True,
                        )

                        for _, row in request_df.iterrows():
                            label = f"{row.get('Method', '')} {row.get('URI', '')}".strip()
                            st.markdown(f"#### {label or 'Request'}")

                            if row.get("Headers"):
                                st.markdown(f"##### {tr('headers')}")
                                st.code(html.unescape(row.get("Headers")), language="json")

                            if row.get("Input"):
                                st.markdown(f"##### {tr('input')}")
                                st.code(html.unescape(row.get("Input")), language="json")

                            if row.get("Output"):
                                st.markdown(f"##### {tr('output')}")
                                st.code(html.unescape(row.get("Output")), language="json")
    else:
        st.info(tr("select_item"))
