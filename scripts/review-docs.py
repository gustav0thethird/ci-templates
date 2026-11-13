#!/usr/bin/env python3
# Advisory MkDocs review: compare the committed docs against the code and report
# drift. Writes docs-review.md (a CI artifact) and prints a summary. It NEVER
# edits docs and NEVER fails the pipeline - the job is marked allow_failure.
#
# Same env contract as gen-docs.py: OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL
# (OpenWebUI is the endpoint in this estate). No SDK - plain HTTP.
import json, os, sys, subprocess, urllib.request, pathlib

KEY   = os.environ.get("OPENAI_API_KEY")
BASE  = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o")
NAME  = os.environ.get("REPO_NAME") or pathlib.Path.cwd().name

if not KEY:
    print("OPENAI_API_KEY not set - skipping review"); sys.exit(0)

def sh(*a):
    return subprocess.run(a, capture_output=True, text=True).stdout

def chat(prompt):
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
    }).encode()
    req = urllib.request.Request(f"{BASE}/chat/completions", data=body, method="POST")
    req.add_header("Authorization", f"Bearer {KEY}")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)["choices"][0]["message"]["content"].strip()

files = sh("git", "ls-files").splitlines()
docs = [f for f in files if f.startswith("docs/") and f.endswith(".md")]
if not docs:
    print("no docs/ pages to review - skipping"); sys.exit(0)

doc_blob = "\n\n".join(f"### {d}\n" + pathlib.Path(d).read_text(errors="replace")[:4000]
                       for d in docs)[:20000]
SRC = (".py", ".ts", ".tsx", ".js", ".go", ".rs", ".sh", ".java", ".rb")
src = [f for f in files if f.lower().endswith(SRC)]
tree = "\n".join(files)[:3000]
sample = "\n\n".join(f"### {f}\n" + pathlib.Path(f).read_text(errors="replace")[:2000]
                     for f in src[:8])[:16000]

prompt = (
    f"You are reviewing the MkDocs documentation for repository '{NAME}' against its code. "
    "Report as concise Markdown bullet points grouped under exactly these headings: "
    "'## Inaccurate' (statements the code contradicts), '## Stale' (sections that look out of date), "
    "'## Missing coverage' (major code areas with no docs), and '## OK' (what is accurate). "
    "Cite the doc file and the code file for each point. Be specific and terse. "
    "If a category has nothing, write 'None'.\n\n"
    f"## Repo tree\n{tree}\n\n## Committed docs\n{doc_blob}\n\n## Code sample\n{sample}"
)

try:
    report = chat(prompt)
except Exception as e:
    print(f"review failed (non-blocking): {e}"); sys.exit(0)

pathlib.Path("docs-review.md").write_text(f"# Docs review - {NAME}\n\n{report}\n")
print(report[:1500])
print("\n---\nfull report -> docs-review.md (CI artifact)")
