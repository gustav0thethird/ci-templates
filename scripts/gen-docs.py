#!/usr/bin/env python3
# Two-pass, diff-aware MkDocs generator via an OpenAI-compatible endpoint
# (OpenWebUI in this estate). Env: OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL,
# optional REPO_NAME, DOCS_REPLAN=1, DOCS_MAX_PAGES (8), DOCS_MAX_FILES (400),
# DOCS_FALLBACK_MODEL, DOCS_TIMEOUT (300 s per call to OPENAI_MODEL), DOCS_FALLBACK_TIMEOUT (120 s).
#
# WHY TWO PASSES: a small sample of source files skews weak models - e.g. a repo's
# own `.gitleaks.toml` made a secrets BROKER look like a secrets SCANNER. So:
#
#   1. MAP  - summarise EVERY code/config file in one sentence -> docs/.codemap.json
#             (diff-aware: only re-summarise files whose content changed).
#   2. PLAN - from the README (AUTHORITATIVE for the project's PURPOSE) + the full
#             code map, choose the page set -> docs/.docsplan.json.
#   3. WRITE - each page from the README + the map entries + the actual source of
#             the files that feed it. Only pages whose inputs changed are rebuilt.
#   4. NAV / CATALOG - rewrite mkdocs.yml nav; refresh catalog-info.yaml desc/tags.
#
# The README defines the purpose; CI/lint/security-scanning config (.gitleaks.toml,
# semgrep, .github workflows) is development tooling, NOT the product - the prompts
# say so explicitly. No SDK - plain HTTP; needs python3 + pyyaml.
import json, os, sys, subprocess, urllib.request, urllib.error, pathlib, fnmatch, hashlib, socket

KEY   = os.environ.get("OPENAI_API_KEY")
BASE  = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o")
NAME  = os.environ.get("REPO_NAME") or pathlib.Path.cwd().name
REPLAN = os.environ.get("DOCS_REPLAN") == "1"
MAX_PAGES = int(os.environ.get("DOCS_MAX_PAGES", "8"))
MAX_FILES = int(os.environ.get("DOCS_MAX_FILES", "400"))
PLAN_PATH = pathlib.Path("docs/.docsplan.json")
MAP_PATH  = pathlib.Path("docs/.codemap.json")

if not KEY:
    print("OPENAI_API_KEY not set - skipping"); sys.exit(0)

def run(*a):
    p = subprocess.run(a, capture_output=True, text=True); return p.returncode, p.stdout
def sh(*a): return run(*a)[1]

FALLBACK = os.environ.get("DOCS_FALLBACK_MODEL", "qwen3.8-35b-a3b")
WARN_EXIT = 3   # ai-docs.yml: allow_failure exit_codes [3] -> amber, not red

TIMEOUT = int(os.environ.get("DOCS_TIMEOUT", "300"))
FALLBACK_TIMEOUT = int(os.environ.get("DOCS_FALLBACK_TIMEOUT", "120"))

def _post(model, prompt, temperature, timeout):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}],
                       "temperature": temperature}).encode()
    req = urllib.request.Request(f"{BASE}/chat/completions", data=body, method="POST")
    req.add_header("Authorization", f"Bearer {KEY}"); req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["choices"][0]["message"]["content"].strip()

class ModelUnavailable(Exception):
    """Every model in the chain refused for a reason a retry cannot fix."""

# Upstream quota exhaustion is not a per-request failure. The map pass summarises
# up to MAX_FILES files in batches of six, so swallowing it repeated the same two
# HTTP calls per batch: a repo with 200 files spent ten minutes failing the same
# way, holding a runner slot the whole time (concurrent = 2 per runner), and the
# image build that queued behind it waited for all of it.
QUOTA_MARKERS = ("insufficient_quota", "credit_balance_exhausted")

# Circuit breaker. A model that is out of credit, unreachable or timing out stays that way for
# the rest of this run, so it is never called again: before this, every map batch re-tried the
# out-of-credit MODEL and then waited out the fallback's 300 s timeout, and a run crawled for
# ten minutes or more while holding a runner. Request-specific refusals (a 400 for an oversized
# prompt, say) do not trip it.
DEAD = {}   # model -> why

def chat(prompt, temperature=0.2):
    """MODEL first, then the local FALLBACK model. Raises ModelUnavailable as soon as every model
    in the chain is dead (see DEAD); re-raises a request-specific error otherwise."""
    chain = [MODEL] + ([FALLBACK] if FALLBACK and FALLBACK != MODEL else [])
    last = None
    for model in chain:
        if model in DEAD:
            continue
        try:
            return _post(model, prompt, temperature, TIMEOUT if model == MODEL else FALLBACK_TIMEOUT)
        except urllib.error.HTTPError as e:
            detail = e.read()[:400].decode(errors="replace")
            print(f"model {model}: HTTP {e.code} {detail}", file=sys.stderr, flush=True)
            if e.code == 429 and any(m in detail for m in QUOTA_MARKERS):
                DEAD[model] = f"out of credit (HTTP 429 {detail[:120]})"
            elif e.code in (401, 403):
                DEAD[model] = f"rejected the key (HTTP {e.code})"
            last = e
        except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError) as e:
            print(f"model {model}: unreachable or too slow ({type(e).__name__}: {e})", file=sys.stderr, flush=True)
            DEAD[model] = f"unreachable or too slow ({type(e).__name__})"
            last = e
    if all(m in DEAD for m in chain):
        raise ModelUnavailable("; ".join(f"{m}: {DEAD[m]}" for m in chain))
    raise last

def extract_json(s):
    a, b = s.find("{"), s.rfind("}")
    if a == -1 or b == -1:
        raise ValueError("no JSON object in model output")
    return json.loads(s[a:b + 1])

def strip_code_fence(s):
    s = s.strip()
    if s.startswith("```"):
        lines = s.split("\n")[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        s = "\n".join(lines).strip()
    if "```markdown" in s:
        _, _, rest = s.partition("```markdown")
        body, _, tail = rest.partition("\n```")
        s = (body.strip() + ("\n" + tail.strip() if tail.strip() else "")).strip()
    return s

# --- file selection --------------------------------------------------------
CODE_EXT = (".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".sh", ".java", ".rb",
            ".c", ".cpp", ".h", ".hpp", ".cs", ".php", ".kt", ".swift", ".scala",
            ".sql", ".yaml", ".yml", ".toml", ".json", ".tf", ".ini", ".cfg", ".conf",
            ".mk", ".gradle", ".proto", ".graphql", ".vue", ".svelte", ".rb", ".pl")
SPECIAL = ("Dockerfile", "Makefile", "docker-compose.yml", "docker-compose.yaml",
           ".gitlab-ci.yml", "requirements.txt", "pyproject.toml", "package.json")
SKIP_DIRS = ("docs/", "node_modules/", ".git/", "vendor/", "dist/", "build/",
             ".venv/", "venv/", "__pycache__/", ".next/", "target/")
SKIP_FILES = ("package-lock.json", "yarn.lock", "poetry.lock", "pnpm-lock.yaml",
              "Cargo.lock", "go.sum", ".docsplan.json", ".codemap.json")

def wanted(f):
    if any(f.startswith(d) for d in SKIP_DIRS):
        return False
    base = os.path.basename(f)
    if base in SKIP_FILES:
        return False
    return f.lower().endswith(CODE_EXT) or base in SPECIAL

all_files = [f for f in sh("git", "ls-files").splitlines() if wanted(f)][:MAX_FILES]

def read(f, cap=4000):
    try:
        return pathlib.Path(f).read_text(errors="replace")[:cap]
    except OSError:
        return ""

def fsha(f):
    try:
        return hashlib.sha1(pathlib.Path(f).read_bytes()).hexdigest()[:12]
    except OSError:
        return ""

readme = ""
for c in ("README.md", "README", "readme.md", "README.rst", "README.txt"):
    if os.path.isfile(c):
        readme = pathlib.Path(c).read_text(errors="replace")[:8000]; break
README_BLOCK = f"## README (AUTHORITATIVE for the project's purpose)\n{readme or '(no README)'}"

ANCHOR = (
    "IMPORTANT: the README above is the AUTHORITATIVE statement of what this project IS and DOES. "
    "Do NOT infer the project's purpose from build, CI, lint, or security-scanning configuration "
    "(e.g. .gitleaks.toml, semgrep, .github/ or .gitlab-ci.yml, pre-commit) - that is development "
    "tooling for THIS repo, not the product's function. Base purpose on the README; use the code map "
    "for concrete detail."
)

# --- 1. MAP pass -----------------------------------------------------------
prior_map = {}
if MAP_PATH.exists() and not REPLAN:
    try:
        prior_map = json.loads(MAP_PATH.read_text())
    except Exception:
        prior_map = {}

codemap = {}
to_do = []
for f in all_files:
    h = fsha(f)
    pm = prior_map.get(f)
    if pm and pm.get("sha") == h and pm.get("summary"):
        codemap[f] = pm
    else:
        to_do.append((f, h))

def summarize_batch(batch):
    blob = "\n\n".join(f"### FILE: {f}\n{read(f)}" for f, _ in batch)[:24000]
    prompt = (
        "For EACH file below, write ONE concise, factual sentence describing what that file "
        "does or contains and its role in the project. Return ONLY JSON mapping the exact file "
        'path to its sentence: {"path/to/file": "what it does", ...}.\n\n' + blob
    )
    try:
        data = extract_json(chat(prompt, temperature=0.1))
    except ModelUnavailable as e:
        print(f"docs model unavailable, stopping the run: {e}", file=sys.stderr, flush=True)
        sys.exit(WARN_EXIT)
    except Exception:
        data = {}
    for f, h in batch:
        s = data.get(f) or data.get(os.path.basename(f)) or "(unsummarised)"
        codemap[f] = {"sha": h, "summary": str(s)[:300]}

BATCH = 6
for i in range(0, len(to_do), BATCH):
    summarize_batch(to_do[i:i + BATCH])

os.makedirs("docs", exist_ok=True)
MAP_PATH.write_text(json.dumps(codemap, indent=2, sort_keys=True) + "\n")
changed_files = {f for f, _ in to_do}
print(f"code map: {len(codemap)} files ({len(to_do)} (re)summarised)")

# IDEMPOTENCY GATE. The page writer below is diff-aware, but the plan, the
# index and the catalog refresh were not - they ran on every invocation and,
# being LLM prose, never came out byte-identical. On a daily schedule that
# produced a docs commit + self-merged MR per repo per day with ZERO source
# changes, each one burning model tokens. If nothing in the map changed and
# docs already exist, there is nothing to say: stop here, touch nothing.
if not to_do and not REPLAN and prior_map and PLAN_PATH.exists():
    print("no source changes since last run - docs left untouched")
    sys.exit(0)

map_text = "\n".join(f"- {f}: {codemap[f]['summary']}" for f in sorted(codemap))[:18000]
tree = "\n".join(all_files)[:4000]

# --- 2. PLAN ---------------------------------------------------------------
prior = None
if PLAN_PATH.exists() and not REPLAN:
    try:
        prior = json.loads(PLAN_PATH.read_text())
    except Exception:
        prior = None
prior_paths = {p["path"] for p in (prior or {}).get("pages", [])}

def make_plan():
    prior_note = ""
    if prior and prior.get("pages"):
        prior_note = ("\n\nAn existing plan follows - KEEP these page paths and order stable, only ADD "
                      "new pages if the repo clearly warrants them. Return the FULL list.\n"
                      + json.dumps(prior["pages"]))
    p = (
        f"Plan the MkDocs documentation pages for the repository '{NAME}' (max {MAX_PAGES} pages). "
        + ANCHOR + " "
        'Return ONLY JSON: {"pages":[{"path":"index.md","title":"...","globs":["glob",...],'
        '"summary":"what this page covers"}]}. '
        "The FIRST page MUST be index.md - an overview that states the project's real purpose from the "
        "README. Add further pages ONLY for meaningful AREAS/subsystems the CODE MAP shows exist "
        "(architecture, a major service/component, configuration, usage, deployment) - group by area, "
        "not one page per file. 'globs' lists the source paths whose changes regenerate that page. "
        "Every path is relative to docs/ and ends in .md."
        + prior_note
        + "\n\n" + README_BLOCK + "\n\n## CODE MAP (every file)\n" + map_text
    )
    data = extract_json(chat(p, temperature=0.1))
    norm = []
    for pg in data.get("pages", [])[:MAX_PAGES]:
        path = str(pg.get("path", "")).strip().lstrip("/")
        if not path.endswith(".md"):
            continue
        norm.append({"path": path, "title": str(pg.get("title") or path[:-3]).strip(),
                     "globs": [str(g) for g in (pg.get("globs") or ["**/*"])] or ["**/*"],
                     "summary": str(pg.get("summary") or "").strip()})
    if not any(p["path"] == "index.md" for p in norm):
        norm.insert(0, {"path": "index.md", "title": NAME, "globs": ["**/*"], "summary": "Overview"})
    norm.sort(key=lambda p: p["path"] != "index.md")
    return {"pages": norm}

try:
    plan = make_plan()
except ModelUnavailable as e:
    print(f"docs model unavailable, stopping the run: {e}", file=sys.stderr, flush=True)
    sys.exit(WARN_EXIT)
except Exception as e:  # a docs problem must never turn the default branch red
    print(f"WARNING: could not plan the docs ({type(e).__name__}: {e}); docs left unchanged.", file=sys.stderr)
    sys.exit(WARN_EXIT)

# --- 3. WRITE (only pages whose inputs changed) ----------------------------
def page_files(globs):
    return [f for f in codemap if any(fnmatch.fnmatch(f, g) for g in globs)]

def needs(page):
    dest = pathlib.Path("docs") / page["path"]
    if not dest.exists() or page["path"] not in prior_paths:
        return True
    if not prior_map:                       # first map -> build everything
        return True
    return any(f in changed_files for f in page_files(page["globs"]))

def write_page(page):
    files = page_files(page["globs"]) or all_files
    summaries = "\n".join(f"- {f}: {codemap[f]['summary']}" for f in files if f in codemap)[:8000]
    # actual source of the few most relevant files, for real detail
    src = "\n\n".join(f"### {f}\n{read(f, 2500)}" for f in files[:5])[:12000]
    p = (
        f"Write the MkDocs page docs/{page['path']} for repository '{NAME}'. "
        f"This page covers: {page['summary'] or page['title']}. " + ANCHOR + " "
        "Write clear, factual Markdown from the README and the provided material ONLY; if something "
        "is not evident, omit it - never guess. No marketing tone. "
        f"Start with a single H1 titled '{page['title']}'. Keep under ~400 lines. "
        "Output raw Markdown only - no surrounding code fence, no ```markdown prefix.\n\n"
        + README_BLOCK + "\n\n## Relevant files (map)\n" + summaries + "\n\n## Source\n" + src
    )
    md = strip_code_fence(chat(p))
    if not md.lstrip().startswith("#"):
        md = f"# {page['title']}\n\n" + md
    dest = pathlib.Path("docs") / page["path"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(md + "\n")

built, skipped = [], []
for page in plan["pages"]:
    if needs(page):
        try:
            write_page(page); built.append(page["path"])
        except ModelUnavailable as e:
            print(f"docs model unavailable, stopping the run: {e}", file=sys.stderr, flush=True)
            sys.exit(WARN_EXIT)
        except Exception as e:
            print(f"  ! {page['path']}: {e}")
    else:
        skipped.append(page["path"])

PLAN_PATH.write_text(json.dumps(plan, indent=2) + "\n")

# --- 4. NAV + CATALOG ------------------------------------------------------
import yaml
mk = pathlib.Path("mkdocs.yml")
conf = {}
if mk.exists():
    try:
        conf = yaml.safe_load(mk.read_text()) or {}
    except Exception:
        conf = {}
conf.setdefault("site_name", NAME)
conf["nav"] = [{p["title"]: p["path"]} for p in plan["pages"]]
mk.write_text(yaml.safe_dump(conf, sort_keys=False, default_flow_style=False))

# Extract the HTTP API the service EXPOSES + its capabilities, from the map's
# likely route/handler files.
api_files = [f for f in codemap if any(
    k in (codemap[f]["summary"].lower() + " " + f.lower())
    for k in ("endpoint", "route", "router", " api", "handler", "controller",
              "fastapi", "flask", "express", "blueprint", "@app.", "@router."))]
api_src = "\n\n".join(f"### {f}\n{read(f, 3000)}" for f in api_files[:8])[:14000]
apis, caps = [], []
try:
    data = extract_json(chat(
        f"From the README (authoritative) and source below for repository '{NAME}', extract "
        "(1) the HTTP API endpoints it EXPOSES and (2) its main capabilities/functions. " + ANCHOR + " "
        'Return ONLY JSON: {"apis":[{"method":"GET","path":"/v1/x","summary":"..."}],'
        '"capabilities":["short capability", ...]}. If it exposes no HTTP API use "apis":[]. '
        "Only include endpoints/capabilities the code actually shows.\n\n"
        + README_BLOCK + "\n\n## API/handler source\n" + (api_src or "(none identified)"), temperature=0.1))
    apis = [a for a in data.get("apis", []) if a.get("path")][:60]
    caps = [str(c).strip() for c in data.get("capabilities", []) if str(c).strip()][:12]
except Exception as e:
    print(f"api/capabilities extraction skipped: {e}")

# Load/preserve the existing Component entity (catalog-info.yaml may be multi-doc).
component = {}
# Anything in catalog-info.yaml that is not OUR Component / API is somebody
# else's - a Location pointing at a hand-written catalog, a System, a Resource.
# It used to be silently dropped on every regen. Keep it, verbatim, after ours.
foreign = []
cat = pathlib.Path("catalog-info.yaml")
if cat.exists():
    try:
        for doc in yaml.safe_load_all(cat.read_text()):
            if not isinstance(doc, dict):
                continue
            if doc.get("kind") == "Component" and not component:
                component = doc
            elif doc.get("kind") == "API" and doc.get("metadata", {}).get("name", "").endswith("-api"):
                continue                      # ours - rebuilt below
            else:
                foreign.append(doc)
    except Exception:
        component = {}
if not component:
    component = {"apiVersion": "backstage.io/v1alpha1", "kind": "Component",
                 "metadata": {"name": NAME, "annotations": {"backstage.io/techdocs-ref": "dir:."}},
                 "spec": {"type": "service", "lifecycle": "production", "owner": "your-org"}}

try:
    r = chat(
        f"From the README (authoritative) and code map, describe the repository '{NAME}'. " + ANCHOR +
        "\nReply EXACTLY:\nDESC: <one factual sentence, max ~20 words, its real purpose>\n"
        "TAGS: <3-6 lowercase kebab-case tags, comma-separated>\n\n"
        + README_BLOCK + "\n\n## CODE MAP\n" + map_text[:4000], temperature=0.1)
    for line in r.splitlines():
        u = line.strip().upper()
        if u.startswith("DESC:"):
            component.setdefault("metadata", {})["description"] = line.split(":", 1)[1].strip()
        elif u.startswith("TAGS:"):
            component.setdefault("metadata", {})["tags"] = [t.strip() for t in line.split(":", 1)[1].split(",") if t.strip()][:6]
except Exception as e:
    print(f"desc/tags skipped: {e}")

meta = component.setdefault("metadata", {}); meta.setdefault("name", NAME)
spec = component.setdefault("spec", {})
entities = [component]
if caps:
    meta.setdefault("annotations", {})["example.com/capabilities"] = "; ".join(caps)
if apis:
    api_name = f"{meta['name']}-api"
    spec["providesApis"] = sorted(set(spec.get("providesApis", []) + [api_name]))
    openapi = {"openapi": "3.0.0", "info": {"title": f"{meta['name']} API", "version": "1.0.0"}, "paths": {}}
    for a in apis:
        m = str(a.get("method", "get")).lower()
        openapi["paths"].setdefault(a["path"], {})[m] = {
            "summary": str(a.get("summary", ""))[:200], "responses": {"200": {"description": "OK"}}}
    entities.append({"apiVersion": "backstage.io/v1alpha1", "kind": "API",
                     "metadata": {"name": api_name, "description": f"HTTP API exposed by {meta['name']}"},
                     "spec": {"type": "openapi", "lifecycle": spec.get("lifecycle", "production"),
                              "owner": spec.get("owner", "your-org"),
                              "definition": yaml.safe_dump(openapi, sort_keys=False)}})
cat.write_text("\n---\n".join(yaml.safe_dump(d, sort_keys=False) for d in entities + foreign))
print(f"catalog-info.yaml refreshed (desc/tags"
      f"{', %d capabilities' % len(caps) if caps else ''}"
      f"{', API %d endpoints' % len(apis) if apis else ''})")

print(f"pages built: {built or 'none'}")
print(f"pages unchanged: {skipped or 'none'}")
print(f"plan: {[p['path'] for p in plan['pages']]} (via {MODEL})")
