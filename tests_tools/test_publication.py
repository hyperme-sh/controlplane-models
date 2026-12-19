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
REMOTE_IMAGE = 'sha256:' + 'c' * 64
REGISTRY = 'ghcr.io/hyperme-sh/controlplane-models/runtime'
SHA_TARGET = f'{REGISTRY}:sha-{REVISION}'
LATEST_TARGET = f'{REGISTRY}:latest'


def test_main_publication_targets_include_latest_and_sha():
    plan = publication.publication_plan(REVISION, IMAGE)
    assert plan['targets'] == [SHA_TARGET, LATEST_TARGET]


def test_sha_only_when_latest_disabled():
    plan = publication.publication_plan(REVISION, IMAGE, publish_latest=False)
    assert plan['targets'] == [SHA_TARGET]


@pytest.mark.parametrize('revision,image_id', [('short', IMAGE), ('G' * 40, IMAGE), (REVISION, 'sha256:short')])
def test_invalid_identity_fails(revision, image_id):
    with pytest.raises(ValueError):
        publication.publication_plan(revision, image_id)


@pytest.mark.parametrize('detail', ['manifest unknown', 'Error: no such manifest', '404 not found'])
def test_registry_lookup_absent_only_on_not_found(detail):
    def run(args, **kwargs):
        return SimpleNamespace(returncode=1, stderr=detail, stdout='')
    assert publication.registry_tag_present(SHA_TARGET, run) is False


def test_registry_lookup_transient_error_aborts():
    def run(args, **kwargs):
        return SimpleNamespace(returncode=1, stderr='unauthorized: access denied', stdout='')
    with pytest.raises(RuntimeError, match='Registry lookup failed'):
        publication.registry_tag_present(SHA_TARGET, run)


def _image_body(image_id, revision=REVISION, remote=False):
    body = {'Id': image_id, 'Config': {'Labels': {'org.opencontainers.image.revision': revision}}}
    return body


def _run_mock(change, calls, *, remote_id=REMOTE_IMAGE):
    def run(args, **kwargs):
        calls.append(args)
        check = kwargs.get('check', True)
        if args[1:3] == ['image', 'inspect']:
            if args[-1] == IMAGE:
                id_val = 'wrong' if change == 'id' else IMAGE
                rev = REVISION if change != 'revision' else 'wrong'
                return SimpleNamespace(stdout=json.dumps([_image_body(id_val, rev)]))
            if args[-1] == SHA_TARGET:
                rev = 'wrong' if change == 'registry-revision' else REVISION
                img = remote_id if change == 'reuse-registry' else IMAGE
                return SimpleNamespace(stdout=json.dumps([_image_body(img, rev, remote=True)]))
            if args[-1] == LATEST_TARGET:
                if change == 'remote':
                    id_val = 'wrong'
                elif change == 'reuse-registry':
                    id_val = remote_id
                else:
                    id_val = IMAGE
                return SimpleNamespace(stdout=json.dumps([_image_body(id_val)]))
            return SimpleNamespace(stdout=json.dumps([_image_body(IMAGE)]))
        if args[1:3] == ['manifest', 'inspect']:
            if change in ('reuse', 'reuse-registry', 'registry-revision'):
                return SimpleNamespace(returncode=0, stderr='', stdout='{}')
            if change == 'manifest-error':
                return SimpleNamespace(returncode=1, stderr='i/o timeout', stdout='')
            return SimpleNamespace(returncode=1, stderr='manifest unknown', stdout='')
        if args[1] == 'push' and change == 'push':
            raise RuntimeError('push refused')
        if args[1] == 'push' and change in ('reuse', 'reuse-registry', 'registry-revision') and args[-1] == SHA_TARGET:
            raise AssertionError('immutable tag present but sha push was attempted')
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
        assert [step for step in calls if step[1:3] == ['image', 'rm']] == [['docker', 'image', 'rm', SHA_TARGET]]
        return
    if change == 'remote':
        with pytest.raises(ValueError):
            publication.publish(plan, run)
        return
    publication.publish(plan, run)
    if change == 'reuse':
        assert ['docker', 'manifest', 'inspect', SHA_TARGET] in calls
        assert all(step[1] != 'push' or step[-1] == LATEST_TARGET for step in calls if len(step) > 1 and step[1] == 'push')
    else:
        assert calls[2] == ['docker', 'tag', IMAGE, SHA_TARGET]
    rm_calls = [step for step in calls if step[1:3] == ['image', 'rm']]
    assert rm_calls == [['docker', 'image', 'rm', SHA_TARGET], ['docker', 'image', 'rm', LATEST_TARGET]]


def test_existing_sha_reused_for_latest_when_local_rebuild_differs():
    calls = []
    plan = publication.publication_plan(REVISION, IMAGE)
    publication.publish(plan, _run_mock('reuse-registry', calls))
    assert ['docker', 'tag', REMOTE_IMAGE, LATEST_TARGET] in calls
    assert ['docker', 'push', LATEST_TARGET] in calls
    assert all(step != ['docker', 'push', SHA_TARGET] for step in calls)


def test_reused_sha_not_removed_before_latest_is_tagged():
    """Pulled sha- tag must survive until :latest is tagged from canonical_id."""
    calls = []
    sha_removed = False

    def run(args, **kwargs):
        nonlocal sha_removed
        calls.append(args)
        check = kwargs.get('check', True)
        if args[1:3] == ['image', 'inspect']:
            if args[-1] == IMAGE:
                return SimpleNamespace(stdout=json.dumps([_image_body(IMAGE)]))
            if args[-1] == SHA_TARGET:
                return SimpleNamespace(stdout=json.dumps([_image_body(REMOTE_IMAGE)]))
            if args[-1] == LATEST_TARGET:
                return SimpleNamespace(stdout=json.dumps([_image_body(REMOTE_IMAGE)]))
            if args[-1] == REMOTE_IMAGE:
                if sha_removed:
                    raise RuntimeError('No such image')
                return SimpleNamespace(stdout=json.dumps([_image_body(REMOTE_IMAGE)]))
        if args[1:3] == ['manifest', 'inspect']:
            return SimpleNamespace(returncode=0, stderr='', stdout='{}')
        if args[1:3] == ['image', 'rm'] and args[-1] == SHA_TARGET:
            sha_removed = True
        if args[1] == 'tag' and len(args) > 3 and args[2] == REMOTE_IMAGE and sha_removed:
            raise RuntimeError('No such image: reused tag removed before latest publish')
        if check is False:
            return SimpleNamespace(returncode=0)
        return SimpleNamespace(returncode=0)

    plan = publication.publication_plan(REVISION, IMAGE)
    publication.publish(plan, run)
    tag_latest = calls.index(['docker', 'tag', REMOTE_IMAGE, LATEST_TARGET])
    first_sha_rm = next(i for i, step in enumerate(calls) if step == ['docker', 'image', 'rm', SHA_TARGET])
    assert tag_latest < first_sha_rm


def test_existing_sha_mismatched_revision_label_fails():
    calls = []
    plan = publication.publication_plan(REVISION, IMAGE)
    with pytest.raises(ValueError, match='revision label'):
        publication.publish(plan, _run_mock('registry-revision', calls))


def test_cleanup_runs_when_verify_fails_after_local_tag():
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        check = kwargs.get('check', True)
        if args[1:3] == ['image', 'inspect']:
            if args[-1] == IMAGE:
                return SimpleNamespace(stdout=json.dumps([_image_body(IMAGE)]))
            if args[-1] == SHA_TARGET and kwargs.get('capture_output'):
                return SimpleNamespace(stdout=json.dumps([_image_body('sha256:' + 'd' * 64)]))
            if args[-1] == SHA_TARGET:
                return SimpleNamespace(stdout=json.dumps([_image_body(IMAGE)]))
        if args[1:3] == ['manifest', 'inspect']:
            return SimpleNamespace(returncode=1, stderr='manifest unknown', stdout='')
        if check is False:
            return SimpleNamespace(returncode=0)
        return SimpleNamespace(returncode=0)

    plan = publication.publication_plan(REVISION, IMAGE)
    with pytest.raises(ValueError, match='differs from qualified image'):
        publication.publish(plan, run)
    assert [step for step in calls if step[1:3] == ['image', 'rm']] == [['docker', 'image', 'rm', SHA_TARGET]]


def test_manifest_lookup_error_aborts_before_publish():
    calls = []
    plan = publication.publication_plan(REVISION, IMAGE)
    with pytest.raises(RuntimeError, match='Registry lookup failed'):
        publication.publish(plan, _run_mock('manifest-error', calls))
    assert not any(len(step) > 2 and step[1] == 'tag' for step in calls)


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