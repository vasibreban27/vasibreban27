"""Generate a public GitHub profile card using only the standard library."""
import collections
import datetime as dt
import html
import json
import os
from pathlib import Path
import urllib.parse
import urllib.request

owner = os.environ["PROFILE_OWNER"]
token = os.environ["GH_TOKEN"]

def api(path, payload=None):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Authorization": "Bearer " + token,
                 "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json",
                 "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)

repos = []
page = 1
while True:
    batch = api(f"/users/{owner}/repos?type=owner&per_page=100&page={page}")
    repos.extend(r for r in batch if not r["fork"] and not r["private"])
    if len(batch) < 100:
        break
    page += 1

now = dt.datetime.now(dt.timezone.utc)
cutoff = now - dt.timedelta(days=183)
extensions = {
    ".java": "Java", ".kt": "Kotlin", ".py": "Python",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript",
    ".jsx": "JavaScript", ".php": "PHP", ".c": "C", ".h": "C/C++",
    ".cpp": "C++", ".cc": "C++", ".hpp": "C++", ".cs": "C#",
    ".html": "HTML", ".css": "CSS", ".scss": "SCSS", ".vue": "Vue",
    ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".sql": "SQL",
    ".sh": "Shell", ".ps1": "PowerShell", ".clp": "CLIPS",
    ".yaml": "YAML", ".yml": "YAML", ".swift": "Swift",
}
ignored_dirs = {"node_modules", "vendor", "dist", "build", "target",
                "generated", ".venv", "venv", "docs", "coverage"}
def language(filename):
    path = Path(filename.lower())
    if ignored_dirs.intersection(path.parts) or path.name.endswith((".min.js", ".min.css", ".d.ts")):
        return None
    if path.name in {"dockerfile", "containerfile"} or path.name.startswith("dockerfile."):
        return "Dockerfile"
    return extensions.get(path.suffix)

languages = collections.Counter()
active_repos = 0
seen = set()
for repo in repos:
    if repo["name"].lower() == owner.lower() or not repo.get("pushed_at"):
        continue
    if dt.datetime.fromisoformat(repo["pushed_at"].replace("Z", "+00:00")) < cutoff:
        continue
    base = "/repos/" + repo["full_name"] + "/commits"
    page = 1
    used = False
    while True:
        params = urllib.parse.urlencode({"author": owner, "since": cutoff.isoformat(),
                                         "per_page": 100, "page": page})
        batch = api(base + "?" + params)
        for commit in batch:
            sha = commit["sha"]
            if sha in seen or len(commit.get("parents", [])) > 1:
                continue
            seen.add(sha)
            detail = api(base + "/" + sha + "?per_page=100&page=1")
            files = detail.get("files", [])
            kinds = set()
            file_page = 1
            while True:
                for file in files:
                    if file.get("status") != "removed":
                        kind = language(file["filename"])
                        if kind:
                            kinds.add(kind)
                if len(files) < 100 or file_page >= 30:
                    break
                file_page += 1
                files = api(base + "/" + sha + f"?per_page=100&page={file_page}").get("files", [])
            languages.update(kinds)
            used = used or bool(kinds)
        if len(batch) < 100:
            break
        page += 1
    active_repos += int(used)
print(f"Repositories with recent authored code commits: {active_repos}")
for name, count in languages.most_common():
    print(f"{name}: {count} commit-language occurrences ({100 * count / sum(languages.values()):.2f}%)")

query = """query($login:String!){
  user(login:$login){
    contributionsCollection{
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalPullRequestReviewContributions
    }
  }
}"""
result = api("/graphql", {"query": query, "variables": {"login": owner}})
if result.get("errors"):
    raise RuntimeError(str(result["errors"]))
activity = result["data"]["user"]["contributionsCollection"]
rows = [
    ("Commits · last year", activity["totalCommitContributions"]),
    ("Pull requests · last year", activity["totalPullRequestContributions"]),
    ("Reviews · last year", activity["totalPullRequestReviewContributions"]),
    ("Issues · last year", activity["totalIssueContributions"]),
    ("Public repositories", len(repos)),
    ("Stars earned", sum(r["stargazers_count"] for r in repos)),
]

def label(x, y, value, size=14, color="#e6edf3", extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" {extra}>{html.escape(str(value))}</text>'

svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="760" height="400" viewBox="0 0 760 400" role="img" aria-label="Public GitHub statistics and languages">',
       '<rect x="1" y="1" width="758" height="398" rx="12" fill="#0d1117" stroke="#30363d"/>',
       '<g font-family="system-ui, -apple-system, Segoe UI, sans-serif">',
       label(24, 34, "GitHub activity", 19, "#79c0ff", 'font-weight="600"'),
       label(398, 34, "Recent language usage", 19, "#79c0ff", 'font-weight="600"'),
       '<path d="M376 20V345" stroke="#30363d"/>']
for i, (name, value) in enumerate(rows):
    y = 66 + i * 30
    svg += [label(24, y, name), label(350, y, f"{value:,}", 15, "#e6edf3", 'text-anchor="end" font-weight="600"')]
total = sum(languages.values())
top = languages.most_common(10)
other = total - sum(v for _, v in top)
if other:
    top.append(("Other", other))
colors = ["#79c0ff", "#56d364", "#d2a8ff", "#ffa657", "#f778ba", "#e3b341", "#39c5cf", "#ff7b72", "#a5d6ff", "#b1bac4", "#8b949e"]
for i, (name, value) in enumerate(top):
    y = 62 + i * 26
    pct = 100 * value / total
    svg += [f'<rect x="398" y="{y-11}" width="9" height="9" rx="2" fill="{colors[i]}"/>',
            label(415, y, name, 13), label(736, y, f"{pct:.1f}%", 13, "#e6edf3", 'text-anchor="end"'),
            f'<rect x="555" y="{y-9}" width="{max(1, pct*1.35):.2f}" height="5" rx="2" fill="{colors[i]}"/>']
if not top:
    svg.append(label(398, 66, "No language data available"))
svg += [label(24, 365, f"Last 183 days · {active_repos} public repos · Authored default-branch commits · By language occurrences", 11, "#8b949e"),
        label(24, 385, "Updated " + now.date().isoformat() + " UTC", 12, "#8b949e"),
        '</g></svg>']
path = Path("assets/profile-stats.svg")
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text("\n".join(svg) + "\n", encoding="utf-8")
