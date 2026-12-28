# MCP compatibility for model consumers

[HM-023](https://github.com/hyperme-sh/docs/blob/main/planning/roadmap.md) keeps
MCP protocol negotiation separate from Python packaging. Core and wallet consumers
do not need MCP. Consumers importing the gRPC converters install the grpc extra.
Its pydantic-rpc dependency imports Content from mcp.types, so this environment
keeps mcp<2. Run any MCP 2.x adapter outside that Python environment.

Component CI installs a core wheel in a clean environment and checks that importing
models works without MCP or RPC packages. The package job checks the installed
MCP major, imports the wire models and runs the existing protobuf round trips
against source, wheel and rebuilt distribution.

Models maintainers keep the legacy path until pydantic-rpc supports MCP 2 or a
compatible replacement passes the same consumer tests. Then publish migration
instructions and give consumers at least 30 days of notice before retirement.
