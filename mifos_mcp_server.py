import os
import pathlib
import base64
import json
import httpx
from typing import Any, List, Optional
from mcp.server.fastmcp import FastMCP
from dotenv import load_dotenv

# Load credentials from .env
load_dotenv()

# Configuration
CODEBASE_ROOT = "D:/Iram/WorkSpace/OpenSource/Mifos-repos"
JIRA_USER_EMAIL = os.getenv("JIRA_USER_EMAIL", "")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN", "")
MIFOS_FORGE_BASE_URL = "https://mifosforge.jira.com"

# Create the MCP server
mcp = FastMCP("mifos-mcp-server-py")

# GitHub Repository Mapping
REPO_TO_GITHUB = {
    "web-app": "https://github.com/openMF/web-app",
    "mifos-x-web-app-react": "https://github.com/openMF/mifos-x-web-app",
    "MIFOS": "https://github.com/apache/fineract",
    "community-ai": "https://github.com/openMF/community-ai",
    "mifos-react-2-vs": "https://github.com/openMF/mifos-react-2",
    "Mifos-web-app-antigravity": "https://github.com/openMF/web-app",
    "Mifos-web-app-VS": "https://github.com/openMF/web-app",
}

# --- Helper Methods ---

def get_safe_path(relative_path: str) -> str:
    path_obj = pathlib.Path(CODEBASE_ROOT) / relative_path
    resolved_path = path_obj.resolve()
    
    if not str(resolved_path).startswith(str(pathlib.Path(CODEBASE_ROOT).resolve())):
        raise PermissionError("Access denied: Path is outside of the codebase root.")
    return str(resolved_path)

def get_jira_headers() -> dict:
    headers = {"Accept": "application/json"}
    if JIRA_USER_EMAIL and JIRA_API_TOKEN:
        auth_str = f"{JIRA_USER_EMAIL}:{JIRA_API_TOKEN}"
        encoded_auth = base64.b64encode(auth_str.encode()).decode()
        headers["Authorization"] = f"Basic {encoded_auth}"
    return headers

def parse_adf_description(adf_obj: Any) -> str:
    """Primitive extraction from Atlassian Document Format (ADF)"""
    if not adf_obj or not isinstance(adf_obj, dict):
        return "No description provided."
    
    try:
        combined_text = []
        for content_item in adf_obj.get("content", []):
            line_parts = []
            for inner_item in content_item.get("content", []):
                if inner_item.get("type") == "text":
                    line_parts.append(inner_item.get("text", ""))
            combined_text.append("".join(line_parts))
        return "\n".join(combined_text)
    except Exception:
        return "[ADF Format Description - Content available online]"

def handle_jira_issues_response(data: dict) -> str:
    issues = data.get("issues", [])
    if not issues:
        return "No Jira issues found matching your query."
    
    results = []
    for issue in issues:
        key = issue["key"]
        summary = issue["fields"]["summary"]
        status = issue["fields"]["status"]["name"]
        url = f"{MIFOS_FORGE_BASE_URL}/browse/{key}"
        results.append(f"- **[{key}]({url})**: {summary} ({status})")
    
    return f"Found {len(issues)} issues on Mifos Forge:\n\n" + "\n".join(results)

def handle_wiki_search_response(data: dict) -> str:
    results = data.get("results", [])
    if not results:
        return "No Wiki pages found matching your query."
    
    output = []
    for page in results:
        title = page.get("title")
        base_url = "https://mifosforge.jira.com/wiki"
        page_url = f"{base_url}{page['_links']['webui']}"
        output.append(f"- **[{title}]({page_url})**")
    
    return f"Found {len(results)} Wiki pages:\n\n" + "\n".join(output)

# --- Tool Implementations ---

@mcp.tool()
def search_codebase(query: str) -> str:
    """Search for specific text or logic within the Mifos repositories."""
    root = pathlib.Path(CODEBASE_ROOT)
    matches = []
    extensions = {".java", ".ts", ".js", ".xml", ".html"}
    
    # Iterate through all files in codebase_root
    for file_path in root.rglob("*"):
        if file_path.suffix in extensions and ".git" not in str(file_path):
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                    if query.lower() in content.lower():
                        # Detect repo
                        relative_to_root = file_path.relative_to(root)
                        repo_dir = relative_to_root.parts[0]
                        base_github_url = REPO_TO_GITHUB.get(repo_dir)
                        
                        github_link = "Local file only"
                        if base_github_url:
                            repo_relative = "/".join(relative_to_root.parts[1:])
                            github_link = f"{base_github_url}/blob/main/{repo_relative}"
                        
                        matches.append(f"- **{relative_to_root}**\n  [GitHub Link]({github_link})")
            except Exception:
                continue
        
        if len(matches) >= 10:
            break
            
    if not matches:
        return f"No matches found for '{query}'."
    return f"Found {len(matches)} matches for '{query}':\n\n" + "\n\n".join(matches)

@mcp.tool()
def read_mifos_file(path: str) -> str:
    """Read the actual contents of a file in the Mifos codebase."""
    try:
        safe_path = get_safe_path(path)
        with open(safe_path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"Error reading file: {str(e)}"

@mcp.tool()
def list_mifos_files(directory: str = ".") -> str:
    """List files in a directory within the Mifos repositories."""
    try:
        safe_path = get_safe_path(directory)
        items = os.listdir(safe_path)
        return "\n".join(items) if items else "Directory is empty."
    except Exception as e:
        return f"Error listing directory: {str(e)}"

@mcp.tool()
async def search_jira_issues(query: str) -> str:
    """Search for Jira issues on Mifos Forge (https://mifosforge.jira.com)."""
    jql = f'summary ~ "{query}" OR description ~ "{query}" OR text ~ "{query}"'
    url = f"{MIFOS_FORGE_BASE_URL}/rest/api/3/search?jql={query}&maxResults=5"
    # Actually need to encode JQL properly for URL
    
    async with httpx.AsyncClient() as client:
        # Try v3 Search
        response = await client.get(
            f"{MIFOS_FORGE_BASE_URL}/rest/api/3/search",
            params={"jql": jql, "maxResults": 5},
            headers=get_jira_headers()
        )
        
        if response.status_code in [410, 404]:
            # Try fallback JQL endpoint
            response = await client.get(
                f"{MIFOS_FORGE_BASE_URL}/rest/api/3/search/jql",
                params={"jql": jql, "maxResults": 5},
                headers=get_jira_headers()
            )
            
        if response.status_code != 200:
            return f"Jira API Error: {response.status_code} {response.text}"
            
        return handle_jira_issues_response(response.json())

@mcp.tool()
async def get_jira_issue(issue_key: str) -> str:
    """Get detailed information about a specific Jira issue (e.g., 'MIFOSX-2241')."""
    url = f"{MIFOS_FORGE_BASE_URL}/rest/api/3/issue/{issue_key}"
    
    async with httpx.AsyncClient() as client:
        response = await client.get(url, headers=get_jira_headers())
        
        if response.status_code != 200:
            return f"Jira API Error: {response.status_code} {response.text}"
            
        issue = response.json()
        fields = issue["fields"]
        summary = fields["summary"]
        status = fields["status"]["name"]
        browser_url = f"{MIFOS_FORGE_BASE_URL}/browse/{issue_key}"
        
        description = fields.get("description", "No description provided.")
        if description and not isinstance(description, str):
            description = parse_adf_description(description)
            
        return (
            f"**Issue: [{issue_key}]({browser_url})**\n"
            f"**Summary:** {summary}\n"
            f"**Status:** {status}\n\n"
            f"**Description:**\n{description[:1000]}"
            f"{'...' if len(description) > 1000 else ''}"
        )

@mcp.tool()
async def search_mifos_wiki(query: str) -> str:
    """Search the Mifos Developer Wiki (Confluence/Mifos Forge) for documentation."""
    # Confluence CQL search: title ~ "query" OR text ~ "query"
    cql = f'title ~ "{query}" OR text ~ "{query}"'
    url = f"https://mifosforge.jira.com/wiki/rest/api/content/search"
    
    async with httpx.AsyncClient() as client:
        response = await client.get(
            url,
            params={"cql": cql, "limit": 5},
            headers=get_jira_headers()
        )
        
        if response.status_code != 200:
            return f"Wiki API Error: {response.status_code} {response.text}"
            
        return handle_wiki_search_response(response.json())

if __name__ == "__main__":
    mcp.run()
