import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location('publication', Path(__file__).resolve().parents[1] / 'scripts/publish_container.py')
publication = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publication)
REVISION = 'a' * 40
IMAGE = 'sha256:' + 'b' * 64
REGISTRY = 'ghcr.io/hyperme-sh/controlplane-models/runtime'


def test_main_publication_targets_include_latest_and_sha():
    plan = publication.publication_plan(REVISION, IMAGE)
    assert plan['targets'] == [f'{REGISTRY}:sha-{REVISION}', f'{REGISTRY}:latest']


def test_sha_only_when_latest_disabled():
    plan = publication.publication_plan(REVISION, IMAGE, publish_latest=False)
    assert plan['targets'] == [f'{REGISTRY}:sha-{REVISION}']


@pytest.mark.parametrize('revision,image_id', [('short', IMAGE), ('G' * 40, IMAGE), (REVISION, 'sha256:short')])
def test_invalid_identity_fails(revision, image_id):
    with pytest.raises(ValueError):
        publication.publication_plan(revision, image_id)


def _run_mock(change, calls):
    def run(args, **kwargs):
        calls.append(args)
        check = kwargs.get('check', True)
        if args[1:3] == ['image', 'inspect']:
            local = args[-1] == IMAGE
            if local:
                id_val = 'wrong' if change == 'id' else IMAGE
            else:
                id_val = 'wrong' if change == 'remote' else IMAGE
            rev = REVISION if change != 'revision' else 'wrong'
            body = {'Id': id_val}
            if local:
                body['Config'] = {'Labels': {'org.opencontainers.image.revision': rev}}
            return SimpleNamespace(stdout=json.dumps([body]))
        if args[1:3] == ['manifest', 'inspect']:
            return SimpleNamespace(returncode=0 if change == 'reuse' else 1)
        if args[1] == 'push' and change == 'push':
            raise RuntimeError('push refused')
        if args[1] == 'push' and change == 'reuse' and args[-1].endswith(f':sha-{REVISION}'):
            raise AssertionError('immutable tag present but push was attempted')
        if check is False:
            return SimpleNamespace(returncode=0)
        return SimpleNamespace(returncode=0)
    return run


@pytest.mark.parametrize('change', [None, 'id', 'revision', 'push', 'remote', 'reuse'])
def test_publish_checks_identity_and_cleans_local_tag(change):
    calls = []
    plan = publication.publication_plan(REVISION, IMAGE)
    run = _run_mock(change, calls)
    if change in ('id', 'revision'):
        with pytest.raises(ValueError):
            publication.publish(plan, run)
        assert len(calls) == 1
        return
    if change == 'push':
        with pytest.raises(RuntimeError):
            publication.publish(plan, run)
        return
    if change == 'remote':
        with pytest.raises(ValueError):
            publication.publish(plan, run)
        return
    publication.publish(plan, run)
    if change == 'reuse':
        assert ['docker', 'manifest', 'inspect', plan['targets'][0]] in calls
        assert all(step[1] != 'push' or step[-1] == f'{REGISTRY}:latest' for step in calls if len(step) > 1 and step[1] == 'push')
    else:
        assert calls[2] == ['docker', 'tag', IMAGE, plan['targets'][0]]
    assert calls[-1] == ['docker', 'image', 'rm', plan['targets'][-1]]


def test_active_publication_is_main_only_with_latest_and_sha():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / '.github/workflows/ghcr-test.yml').read_text()
    triggers = workflow.split('\non:\n', 1)[1].split('\npermissions:', 1)[0]
    assert triggers == '  push:\n    branches: [main]'
    assert "github.ref == 'refs/heads/main'" in workflow
    assert 'scripts/publish_container.py --revision "$GITHUB_SHA" --image-id "$image_id" --publish' in workflow
    assert '--channel' not in workflow
    assert "|| 'ubuntu-24.04'" in workflow
    assert 'cancel-in-progress: false' in workflow
    assert workflow.index('bash scripts/check-container.sh') < workflow.index('docker login')
    assert 'upload-artifact' not in workflow


def test_stale_main_lookup_uses_scoped_authentication():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / '.github/workflows/ghcr-test.yml').read_text()
    assert 'git ls-remote' not in workflow
    assert 'https://api.github.com/repos/hyperme-sh/controlplane-models/git/ref/heads/main' in workflow
    assert "'Authorization': 'Bearer ' + os.environ['GHCR_TOKEN']" in workflow
    assert 'build_opener(NoRedirects())' in workflow
    assert '"$current" != "$GITHUB_SHA"' in workflow
    assert "if ! current=$(python3" in workflow