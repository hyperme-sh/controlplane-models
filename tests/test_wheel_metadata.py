import importlib.metadata

from packaging.requirements import Requirement


def test_grpc_dependency_retains_immutable_protocol_reference():
    requirements = importlib.metadata.requires('spanopticon-models')
    protocol = [r for r in requirements if r.lower().startswith('controlplane-proto')]
    assert len(protocol) == 1
    assert 'git+https://github.com/hyperme-sh/controlplane-proto.git@v0.2.0' in protocol[0]
    assert 'grpc' in protocol[0]


def test_grpc_extra_excludes_mcp_2_until_pydantic_rpc_supports_it():
    requirements = [
        Requirement(value) for value in importlib.metadata.requires('spanopticon-models')
    ]
    mcp, = (requirement for requirement in requirements if requirement.name == 'mcp')
    assert mcp.marker is not None
    assert mcp.marker.evaluate({'extra': 'grpc'})
    assert not mcp.marker.evaluate({'extra': ''})
    assert '<2' in {str(specifier) for specifier in mcp.specifier}
