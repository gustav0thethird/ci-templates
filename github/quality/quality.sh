#!/usr/bin/env bash
# The checks of gitlab/quality.yml for GitHub Actions: the same tools, images and versions (keep
# them in step), each run only when the repo has matching files. Run by github/quality/action.yml.
#
#   secrets_gitleaks  sast_semgrep  vuln_trivy  py_ruff  py_vulture  py_audit  js_quality
#   sh_shellcheck  docker_hadolint  yaml_lint  k8s_kubeconform
#
# QUALITY_ENFORCE=1 fails on findings (default here: 1); QUALITY_SKIP is a comma list of checks to
# skip; VULTURE_MIN_CONFIDENCE (default 80).
set -uo pipefail
cd "${GITHUB_WORKSPACE:-.}" || exit 1

ENFORCE=${QUALITY_ENFORCE:-1}
SKIP=",${QUALITY_SKIP:-},"
failed=()
dk() { docker run --rm -v "$PWD:/src" -w /src "$@"; }
has() { [ -n "$(git ls-files -- "$@" | head -1)" ]; }
run() {
  local name=$1; shift
  case "$SKIP" in *",$name,"*) echo "::notice::$name skipped (QUALITY_SKIP)"; return;; esac
  echo "::group::$name"
  if "$@"; then echo "$name: ok"; else echo "::error::$name: findings"; failed+=("$name"); fi
  echo "::endgroup::"
}

secrets_gitleaks() { dk zricethezav/gitleaks:v8.24.3 dir /src --redact --no-banner; }

sast_semgrep() {
  local rules=/tmp/semgrep-rules cfg=""
  [ -d "$rules" ] || git clone -q --depth 1 https://github.com/semgrep/semgrep-rules "$rules"
  rm -rf "$rules/stats" "$rules/.github" "$rules/scripts"
  for l in python javascript typescript generic dockerfile yaml bash; do [ -d "$rules/$l" ] && cfg="$cfg --config /rules/$l"; done
  # The target `.` is required: with no target path semgrep 1.119 exits 2 before scanning.
  # shellcheck disable=SC2086
  docker run --rm -v "$PWD:/src" -v "$rules:/rules:ro" -w /src semgrep/semgrep:1.119.0 \
    semgrep scan $cfg --metrics off --error --jobs 2 --timeout 20 \
    --exclude node_modules --exclude vendor --exclude "*.min.js" --exclude .next --exclude "*.test.*" .
}

vuln_trivy() {
  dk -e TRIVY_NO_PROGRESS=true aquasec/trivy:0.62.1 fs --scanners vuln,misconfig --severity HIGH,CRITICAL \
    --ignore-unfixed --skip-dirs node_modules --exit-code 1 .
}

py() { dk python:3.12-slim sh -c "pip install --quiet --disable-pip-version-check --root-user-action=ignore $1 >/dev/null && $2"; }
py_ruff() { py ruff==0.11.10 "ruff check --output-format concise . && ruff format --check --diff ."; }
py_vulture() {
  py vulture==2.14 "vulture . --min-confidence ${VULTURE_MIN_CONFIDENCE:-80} --exclude '*/node_modules/*,*/.venv/*,*/venv/*,*/tests/*,*/test_*'"
}
py_audit() {
  local rc=0 f
  for f in $(git ls-files '*requirements*.txt'); do echo "== $f"; py pip-audit==2.9.0 "pip-audit -r '$f' --progress-spinner off" || rc=1; done
  return $rc
}

js_quality() {
  dk node:20-alpine sh -c '
    apk add --no-cache git >/dev/null 2>&1 || true
    mkdir -p /tmp/qt && (cd /tmp/qt && npm init -y >/dev/null && npm install --no-audit --no-fund --silent knip@5.50.5 dependency-cruiser@16.10.2 typescript@5.8.3 >/dev/null)
    rc=0
    for pj in $(find . -maxdepth 3 -name package.json -not -path "*/node_modules/*"); do
      d=$(dirname "$pj"); echo "===== $d"
      ( cd "$d" || exit 1
        { [ -f package-lock.json ] && npm ci --ignore-scripts --no-audit --no-fund >/dev/null 2>&1; } || npm install --ignore-scripts --no-audit --no-fund >/dev/null 2>&1
        if ls .eslintrc* eslint.config.* >/dev/null 2>&1 || grep -q "\"eslintConfig\"" package.json; then echo "--- eslint"; npx --yes eslint . --max-warnings=0 || exit 1; fi
        echo "--- knip"; node /tmp/qt/node_modules/knip/bin/knip.js --no-progress || exit 1
        echo "--- dependency-cruiser"; src=$( [ -d src ] && echo src || echo . ); tsc=$( [ -f tsconfig.json ] && echo "--ts-config tsconfig.json" )
        node /tmp/qt/node_modules/dependency-cruiser/bin/dependency-cruise.mjs --no-config $tsc --do-not-follow node_modules --exclude "^(node_modules|\.next|dist|\.test-build)" --validate --output-type err "$src" || exit 1
        echo "--- npm audit"; npm audit --omit=dev --audit-level=high ) || rc=1
    done
    exit $rc'
}

sh_shellcheck() { git ls-files -z '*.sh' | xargs -0 -r docker run --rm -v "$PWD:/src" -w /src koalaman/shellcheck-alpine:v0.10.0 shellcheck -S warning; }

docker_hadolint() {
  git ls-files -z '*Dockerfile' '*Dockerfile.*' | xargs -0 -r docker run --rm -v "$PWD:/src" -w /src hadolint/hadolint:v2.12.0-alpine hadolint --failure-threshold error
}

yaml_lint() {
  local cfg=/tmp/yamllint.yml
  if [ -f .yamllint ] || [ -f .yamllint.yml ] || [ -f .yamllint.yaml ]; then cfg=""; else
    cat > "$cfg" <<'Y'
extends: relaxed
ignore: |
  node_modules/
  **/templates/**
  vendor/
rules:
  line-length: disable
  truthy: disable
  document-start: disable
  indentation: { spaces: consistent, indent-sequences: whatever }
Y
  fi
  docker run --rm -v "$PWD:/src" -v /tmp:/cfg:ro -w /src python:3.12-slim sh -c \
    "pip install --quiet --disable-pip-version-check --root-user-action=ignore yamllint==1.37.1 >/dev/null && yamllint ${cfg:+-c /cfg/yamllint.yml} -f parsable ."
}

k8s_kubeconform() {
  local files dirs="" d
  # Only the folders that exist: find exits 1 on a missing one (Helm-only repos have no apps/).
  for d in apps deploy; do [ -d "$d" ] && dirs="$dirs $d"; done
  [ -z "$dirs" ] && return 0
  # shellcheck disable=SC2086
  files=$(find $dirs -name "*.yaml" -not -path "*/templates/*" -not -name "kustomization.yaml" -not -name "values*.yaml" -not -name "Chart.yaml")
  [ -z "$files" ] && return 0
  # shellcheck disable=SC2086
  dk ghcr.io/yannh/kubeconform:v0.7.0-alpine -summary -strict=false -ignore-missing-schemas -schema-location default \
    -schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json' $files
}

run secrets_gitleaks secrets_gitleaks
run sast_semgrep sast_semgrep
run vuln_trivy vuln_trivy
has '*.py' && run py_ruff py_ruff
has '*.py' && run py_vulture py_vulture
has '*requirements*.txt' && run py_audit py_audit
has '*package.json' && run js_quality js_quality
has '*.sh' && run sh_shellcheck sh_shellcheck
has '*Dockerfile' '*Dockerfile.*' && run docker_hadolint docker_hadolint
has '*.yaml' '*.yml' && run yaml_lint yaml_lint
has 'apps/*.yaml' 'deploy/*.yaml' && run k8s_kubeconform k8s_kubeconform

if [ ${#failed[@]} -gt 0 ]; then
  if [ "$ENFORCE" = 1 ]; then echo "::error::quality checks with findings: ${failed[*]}"; exit 1; fi
  echo "::warning::quality checks with findings (report-only): ${failed[*]}"
fi
echo "quality: done"
