#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
uv build --wheel --no-sources --out-dir "$scratch/dist"
uv venv "$scratch/core" --python 3.13
python="$scratch/core/bin/python"
uv export --frozen --no-dev --no-emit-project --format requirements-txt --output-file "$scratch/core.txt" >/dev/null
uv pip sync --python "$python" --require-hashes "$scratch/core.txt"
uv pip install --python "$python" --no-deps "$scratch"/dist/*.whl
uv pip check --python "$python"
"$python" -I - <<'PY'
from importlib.util import find_spec
from spanopticon_models import PaymentIntent

assert PaymentIntent.model_json_schema()['properties']
for package in ('mcp', 'pydantic_rpc', 'grpc'):
    if find_spec(package) is not None:
        raise RuntimeError(f'Core wheel unexpectedly provides {package}')
PY
