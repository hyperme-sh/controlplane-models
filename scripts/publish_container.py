"""Publish a previously qualified image; authentication is supplied only by CI."""
import argparse
import json
import re
import subprocess

REGISTRY_IMAGE = 'ghcr.io/hyperme-sh/controlplane-models/runtime'


def publication_plan(revision, image_id, publish_latest=True):
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('Expected full qualified source revision')
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', image_id):
        raise ValueError('Expected qualified local image ID')
    tags = [f'sha-{revision}']
    if publish_latest:
        tags.append('latest')
    return {'image_id': image_id, 'revision': revision,
            'targets': [REGISTRY_IMAGE + ':' + tag for tag in tags]}


def registry_tag_present(target, run=subprocess.run):
    return run(['docker', 'manifest', 'inspect', target],
               capture_output=True).returncode == 0


def verify_published_bytes(target, image_id, run=subprocess.run):
    run(['docker', 'pull', target], check=True)
    remote = run(['docker', 'image', 'inspect', target],
                 check=True, capture_output=True, text=True)
    published, = json.loads(remote.stdout)
    if published['Id'] != image_id:
        raise ValueError('Published tag differs from qualified image')
    return published


def publish(plan, run=subprocess.run):
    result = run(['docker', 'image', 'inspect', plan['image_id']],
                 check=True, capture_output=True, text=True)
    inspected, = json.loads(result.stdout)
    if (inspected['Id'] != plan['image_id'] or
            inspected['Config'].get('Labels', {}).get('org.opencontainers.image.revision') != plan['revision']):
        raise ValueError('Qualified image identity or revision changed')
    for target in plan['targets']:
        tag = target.rsplit(':', 1)[-1]
        immutable = tag.startswith('sha-')
        try:
            reused = immutable and registry_tag_present(target, run)
            if not reused:
                run(['docker', 'tag', plan['image_id'], target], check=True)
                run(['docker', 'push', target], check=True)
            published = verify_published_bytes(target, plan['image_id'], run)
            print(json.dumps({'published': target, 'reused': reused, 'image_id': published['Id'],
                              'registry_digests': published.get('RepoDigests', []),
                              'revision': plan['revision']}))
        finally:
            run(['docker', 'image', 'rm', target], check=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--revision', required=True)
    parser.add_argument('--image-id', required=True)
    parser.add_argument('--no-latest', action='store_true',
                        help='Publish only the immutable sha- tag (not used on main publication).')
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    plan = publication_plan(args.revision, args.image_id, publish_latest=not args.no_latest)
    print(json.dumps(plan, indent=2))
    if args.publish:
        publish(plan)