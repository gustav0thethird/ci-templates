"""Deploy an image tag through GitOps: open (or update) an MR on the GitOps repo
that sets a kustomize images[].newTag, and merge it (with [skip ci]:
GitLab will not let a project bot's pipeline read the ci-templates includes). Stdlib only. Run from deploy-bump.yml; see that file for the variables.

One branch per app (deploy/<app>), rebuilt from the default branch on every
run; an older open deploy MR is closed as superseded, so they never stack.
"""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime

API = os.environ.get('CI_API_V4_URL', 'https://gitlab.example.com/api/v4').rstrip('/')
TOKEN = os.environ.get('DEPLOY_BOT_TOKEN', '')
REPO = os.environ.get('DEPLOY_PROJECT', 'your-group/deploy-repo')
FILE = os.environ['DEPLOY_FILE']                     # e.g. apps/command-deck/kustomization.yaml
NAME = os.environ['DEPLOY_IMAGE_NAME']               # kustomize images[].name
TAG = os.environ.get('DEPLOY_TAG') or os.environ['CI_COMMIT_SHORT_SHA']
APP = os.environ.get('DEPLOY_APP') or os.environ.get('CI_PROJECT_NAME', NAME)
SRC = f"{os.environ.get('CI_PROJECT_PATH', '?')}@{os.environ.get('CI_COMMIT_SHORT_SHA', TAG)}"
BRANCH = f'deploy/{APP}'
PID = urllib.parse.quote(REPO, safe='')


def call(method, path, data=None, ok404=False):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(f'{API}/projects/{PID}{path}', data=body, method=method,
                                 headers={'PRIVATE-TOKEN': TOKEN, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        if ok404 and e.code == 404:
            return None
        sys.exit(f'{method} {path}: HTTP {e.code} {e.read()[:300]!r}')


def raw(ref):
    q = urllib.parse.quote(FILE, safe='')
    req = urllib.request.Request(f'{API}/projects/{PID}/repository/files/{q}/raw?ref={urllib.parse.quote(ref, safe="")}', headers={'PRIVATE-TOKEN': TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode()
    except urllib.error.HTTPError as e:
        sys.exit(f'{FILE} at {ref}: HTTP {e.code}')


def set_tag(text):
    """Return text with images[name=NAME].newTag set to TAG (format kept), and the old tag."""
    lines = text.split('\n')
    for i, line in enumerate(lines):
        m = re.match(r'^(\s*)-\s*name:\s*["\']?([^"\'\s]+)["\']?\s*$', line)
        if not m or m.group(2) != NAME:
            continue
        ind = len(m.group(1))
        for j in range(i + 1, len(lines)):
            nxt = lines[j]
            if nxt.strip() and (len(nxt) - len(nxt.lstrip()) <= ind):
                break                                   # left the list item
            t = re.match(r'^(\s*newTag:\s*)["\']?([^"\'\s#]*)["\']?(.*)$', nxt)
            if t:
                lines[j] = f'{t.group(1)}"{TAG}"{t.group(3)}'
                return '\n'.join(lines), t.group(2)
        sys.exit(f'{FILE}: image {NAME} has no newTag line')
    sys.exit(f'{FILE}: no images entry named {NAME}')


def superseded():
    """True when this pipeline's commit is no longer the tip of the app's default branch.

    Two pipelines for the same app can finish out of order: an older commit's
    build is slower, its deploy job runs last, and because it reads the current
    default branch and writes *its own* tag, it silently rolls the deployment
    backwards. That happened on 2026-11-03 - CI pinned 89add6c2 over a healthy
    b5f20450 and the pod spent hours on a broken image.

    Tags are SHAs, so nothing about them is ordered; the only thing that says
    which build is current is the app repo's default branch. If the tip has
    moved past our commit, a newer pipeline owns the deployment and this one
    bows out. Re-running an old pipeline to roll back is deliberate, so
    DEPLOY_FORCE=1 skips the check.
    """
    if os.environ.get('DEPLOY_FORCE') == '1':
        return False
    project = urllib.parse.quote(os.environ.get('CI_PROJECT_PATH', ''), safe='')
    branch = urllib.parse.quote(os.environ.get('CI_DEFAULT_BRANCH', 'main'), safe='')
    ours = os.environ.get('CI_COMMIT_TIMESTAMP', '')
    req = urllib.request.Request(
        f'{API}/projects/{project}/repository/commits?ref_name={branch}&per_page=1',
        headers={'JOB-TOKEN': os.environ.get('CI_JOB_TOKEN', '')})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            head = json.loads(r.read())
    except urllib.error.HTTPError as e:
        print(f'cannot read {os.environ.get("CI_PROJECT_PATH")} default branch (HTTP {e.code}); deploying')
        return False
    if not head or not ours:
        return False
    tip = head[0].get('committed_date') or ''
    if not tip:
        return False
    try:
        newer = datetime.fromisoformat(tip.replace('Z', '+00:00')) > datetime.fromisoformat(ours)
    except ValueError:
        return False
    if newer:
        print(f'superseded: {branch} is at {head[0]["short_id"]} ({tip}), this pipeline built '
              f'{os.environ.get("CI_COMMIT_SHORT_SHA")} ({ours}); not deploying')
        return True
    return False


def main():
    if not TOKEN:
        sys.exit('DEPLOY_BOT_TOKEN is not set (protected, masked CI variable)')
    if superseded():
        return
    default = call('GET', '')['default_branch']
    current = raw(default)
    new, old = set_tag(current)
    if old == TAG:
        print(f'{APP}: {REPO} already deploys {TAG}; nothing to do')
        return

    # Start from the default branch every time: the change is one line, and an
    # older deploy branch can conflict with anything merged since.
    eb = urllib.parse.quote(BRANCH, safe="")
    for old_mr in call('GET', f'/merge_requests?state=opened&source_branch={eb}') or []:
        call('PUT', f'/merge_requests/{old_mr["iid"]}', {'state_event': 'close'})
        print(f'superseded !{old_mr["iid"]}')
    if call('GET', f'/repository/branches/{eb}', ok404=True):
        call('DELETE', f'/repository/branches/{eb}')
    call('POST', f'/repository/branches?branch={eb}&ref={default}')
    title = f'deploy({APP}): {TAG}'
    call('POST', '/repository/commits', {'branch': BRANCH, 'commit_message': f'{title} [skip ci]\n\nImage built by {SRC}.',
                                         'actions': [{'action': 'update', 'file_path': FILE, 'content': new}]})
    desc = f'Sets `{NAME}` to `{TAG}` in `{FILE}` (was `{old}`).\n\nBuilt by {os.environ.get("CI_PIPELINE_URL", SRC)}. Opened and merged by the deploy-bump CI template ([skip ci]: Argo rolls it out).'
    mr = call('POST', '/merge_requests', {'source_branch': BRANCH, 'target_branch': default, 'title': title,
                                          'description': desc, 'remove_source_branch': True, 'squash': True})
    iid = mr['iid']
    # Merge straight away. Pipelines the bot triggers on the GitOps repo cannot
    # run: GitLab does not let a project bot read the ci-templates includes
    # ("project bots cannot be added to other groups / projects"). The change
    # is one tag that the image job pushed moments ago; Argo validates and
    # rolls it out, and the factory's deploy check verifies the rollout.
    # A fresh MR is 'checking'/'preparing' for a few seconds; merging then is a 405.
    for _ in range(40):
        m = call('GET', f'/merge_requests/{iid}')
        if m.get('detailed_merge_status') == 'mergeable':
            break
        if m.get('detailed_merge_status') in ('conflict', 'need_rebase', 'not_open'):
            sys.exit(f'!{iid}: {m["detailed_merge_status"]}; not merging')
        time.sleep(3)
    else:
        sys.exit(f'!{iid}: still {m.get("detailed_merge_status")} after 2 min; not merging')
    call('PUT', f'/merge_requests/{iid}/merge', {'sha': m['sha'], 'should_remove_source_branch': True,
                                                'squash_commit_message': f'{title} [skip ci]\n\nImage built by {SRC}.',
                                                'merge_commit_message': f'Merge {BRANCH}: {title} [skip ci]'})
    print(f'{APP}: {old} -> {TAG} merged ({m["web_url"]})')


if __name__ == '__main__':
    main()
