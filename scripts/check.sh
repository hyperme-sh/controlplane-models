#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
unset PYTHONPATH UV_NO_SYNC
python3 scripts/check_open_boundary.py src pyproject.toml
extras=(--extra wallet)
export_options=()
sync_options=()
run_options=()
fixture_wheel=
case "${1:-}" in
  '') ;;
  --grpc) extras+=(--extra grpc); export_options=(--no-emit-package controlplane-proto) ;;
  --grpc-fixture) extras+=(--extra grpc); export_options=(--no-emit-package controlplane-proto); sync_options=(--no-install-package controlplane-proto); run_options=(--no-sync) ;;
  *) echo 'Usage: bash scripts/check.sh [--grpc|--grpc-fixture]' >&2; exit 2 ;;
esac
if (( $# > 1 )); then echo 'Unexpected arguments' >&2; exit 2; fi
uv sync --frozen "${extras[@]}" "${sync_options[@]}"
if [[ "${1:-}" == --grpc-fixture ]]; then
  fixture_wheel=$(uv run --no-sync python scripts/verify_protocol_fixture.py "$root")
  uv pip install --python "${UV_PROJECT_ENVIRONMENT:-$root/.venv}/bin/python" --no-deps --reinstall "$fixture_wheel"
fi
if [[ -n ${1:-} ]]; then
  # Unlike the base test lane, the integration lane may not skip a missing proto.
  uv run --frozen "${extras[@]}" "${run_options[@]}" python -c 'import contractecho_pb2; assert contractecho_pb2.DESCRIPTOR.package == "spanopticon.v1"'
fi
check_tmp=$(mktemp -d)
trap 'rm -rf "$check_tmp"' EXIT
uv run --frozen "${extras[@]}" "${run_options[@]}" pytest -q --junitxml="$check_tmp/source.xml"
uv run --frozen "${extras[@]}" "${run_options[@]}" pytest -q tests_tools
uv build --no-sources --out-dir "$check_tmp/dist"
uv run --frozen "${extras[@]}" "${run_options[@]}" python scripts/verify_wheel.py "$check_tmp/dist"
python3 - "$check_tmp"/dist/*.whl <<'PYTHON'
import hashlib, pathlib, sys
print('Built wheel SHA256: ' + hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())
PYTHON
uv venv "$check_tmp/venv" --python 3.13
uv export --frozen --no-dev --no-emit-project --format requirements-txt --output-file "$check_tmp/base.txt" >/dev/null
uv pip sync --python "$check_tmp/venv/bin/python" --require-hashes "$check_tmp/base.txt"
uv pip install --python "$check_tmp/venv/bin/python" --no-deps "$check_tmp"/dist/*.whl
uv pip check --python "$check_tmp/venv/bin/python"
"$check_tmp/venv/bin/python" -I - <<'PYTHON'
from importlib.util import find_spec

from spanopticon_models import CryptoBudget, PaymentIntent

assert find_spec('solana') is None and find_spec('solders') is None
assert 'owner' in CryptoBudget.model_json_schema()['properties']
assert PaymentIntent.model_json_schema()['properties']
try:
    CryptoBudget(owner='1' * 32, mint='1' * 32, allocated_lamports=0, ceiling_lamports=0)
except ImportError as exc:
    assert 'spanopticon-models[wallet]' in str(exc)
else:
    raise AssertionError('Solana validation requires the wallet extra')
PYTHON

uv export --frozen "${extras[@]}" "${export_options[@]}" --no-emit-project --format requirements-txt --output-file "$check_tmp/requirements.txt" >/dev/null
uv pip sync --python "$check_tmp/venv/bin/python" --require-hashes "$check_tmp/requirements.txt"
if [[ -n ${1:-} ]]; then
  if [[ -n "$fixture_wheel" ]]; then
    uv pip install --python "$check_tmp/venv/bin/python" --no-deps "$fixture_wheel"
  else
  # VCS requirements cannot be hash-verified like registry archives. Build the
  # reviewed exact commit separately, then install its wheel without resolution.
  protocol_ref=$(uv run --frozen "${extras[@]}" "${run_options[@]}" python - <<'PYTHON'
import re, tomllib
with open('pyproject.toml', 'rb') as stream:
    dependencies = tomllib.load(stream)['project']['optional-dependencies']['grpc']
prefix = 'controlplane-proto @ git+https://github.com/hyperme-sh/controlplane-proto.git@'
refs = [d.removeprefix(prefix) for d in dependencies if d.startswith(prefix)]
ref_pattern = re.compile(r'(?:[0-9a-f]{40}|v\d+\.\d+\.\d+(?:\.\d+)?)')
if len(refs) != 1 or not ref_pattern.fullmatch(refs[0]):
    raise ValueError('Expected one immutable protocol dependency pin (commit or version tag)')
print(refs[0])
PYTHON
)
  git init -q "$check_tmp/protocol"
  git -C "$check_tmp/protocol" fetch --depth=1 https://github.com/hyperme-sh/controlplane-proto.git "$protocol_ref"
  git -C "$check_tmp/protocol" checkout -q --detach FETCH_HEAD
  if [[ "$protocol_ref" =~ ^[0-9a-f]{40}$ ]]; then
    [[ "$(git -C "$check_tmp/protocol" rev-parse HEAD)" = "$protocol_ref" ]]
  else
    [[ "$(git -C "$check_tmp/protocol" rev-parse HEAD)" = "$(git -C "$check_tmp/protocol" rev-parse "FETCH_HEAD^{commit}")" ]]
  fi
  uv build --wheel "$check_tmp/protocol" --no-sources --out-dir "$check_tmp/protocol-dist"
  uv pip install --python "$check_tmp/venv/bin/python" --no-deps "$check_tmp"/protocol-dist/*.whl
  fi
  "$check_tmp/venv/bin/python" -I -c 'import contractecho_pb2; assert contractecho_pb2.DESCRIPTOR.package == "spanopticon.v1"'
fi
uv pip install --python "$check_tmp/venv/bin/python" --no-deps "$check_tmp"/dist/*.whl
if [[ -n ${1:-} ]]; then
  "$check_tmp/venv/bin/python" -I - <<'PYTHON'
from importlib.metadata import version
from spanopticon_models.grpc import UserWire
assert UserWire.model_json_schema()["properties"]

if version('mcp').split('.')[0] != '1':
    raise RuntimeError('The gRPC compatibility lane requires MCP 1.x')
PYTHON
fi
cp -R tests "$check_tmp/tests"
(cd "$check_tmp" && "$check_tmp/venv/bin/python" -I -m pytest -c /dev/null tests -q --junitxml="$check_tmp/wheel.xml")
uv run --frozen "${extras[@]}" "${run_options[@]}" python - "$check_tmp" <<'PYTHON'
import pathlib, sys, tarfile
root = pathlib.Path(sys.argv[1])
with tarfile.open(next((root / 'dist').glob('*.tar.gz'))) as archive:
    archive.extractall(root / 'sdist', filter='data')
PYTHON
uv build --wheel "$check_tmp"/sdist/* --no-sources --out-dir "$check_tmp/rebuilt"
uv run --frozen "${extras[@]}" "${run_options[@]}" python scripts/verify_wheel.py "$check_tmp/rebuilt"
python3 - "$check_tmp"/dist/*.whl "$check_tmp"/rebuilt/*.whl <<'CHECK'
from sys import argv
from zipfile import ZipFile

with ZipFile(argv[1]) as fresh, ZipFile(argv[2]) as rebuilt:
    def payload(archive):
        return [name for name in sorted(archive.namelist()) if ".dist-info/" not in name]

    names = payload(fresh)
    if names != payload(rebuilt) or any(fresh.read(name) != rebuilt.read(name) for name in names):
        raise SystemExit("The rebuilt wheel differs from the fresh wheel")
CHECK
uv pip install --python "$check_tmp/venv/bin/python" --no-deps --reinstall "$check_tmp"/rebuilt/*.whl
(cd "$check_tmp" && "$check_tmp/venv/bin/python" -I -m pytest -c /dev/null tests -q --junitxml="$check_tmp/sdist.xml")

# Retain the exact validated bytes for the release channel; never rebuild them.
if [[ -n "${RELEASE_ARTIFACT_DIR:-}" ]]; then
  mkdir -p "$RELEASE_ARTIFACT_DIR"
  cp "$check_tmp/dist"/* "$RELEASE_ARTIFACT_DIR/"
fi

# Full CI qualification includes the optional protocol fixture and permits no skips.
if [[ -n ${1:-} ]]; then
  python3 scripts/verify-test-results.py "$check_tmp/source.xml" "$check_tmp/wheel.xml" "$check_tmp/sdist.xml"
fi
if [[ -n "${TEST_EVIDENCE_DIR:-}" ]]; then
  mkdir -p "$TEST_EVIDENCE_DIR"
  cp "$check_tmp"/*.xml "$TEST_EVIDENCE_DIR/"
fi
