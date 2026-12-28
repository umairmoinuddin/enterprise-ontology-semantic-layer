"""Process-local, read-only evidence tools for a single host-bound incident."""

import sys
from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from .engine import read


def evidence(data):
    if data["status"] != "advisory":
        raise ValueError("No complete dispatch snapshot")
    return {
        name: {k: data[k] for k in ("snapshot", "site", "lot", *fields)}
        for name, fields in {
            "trace_lot": ["paths"],
            "shipment_state": ["shipments", "exposure_usd", "staged_usd"],
        }.items()
    }


def serve(path, site, lot):
    records = evidence(read(path, site, lot))
    server = MCPServer("dispatch", log_level="WARNING")
    hints = ToolAnnotations(read_only_hint=True, destructive_hint=False)

    @server.tool(annotations=hints)
    def trace_lot() -> dict[str, object]:
        """Get paths from flagged lot to module, rack, order line and shipment."""
        return records["trace_lot"]

    @server.tool(annotations=hints)
    def shipment_state() -> dict[str, object]:
        """Get affected shipment states, unique line values and staged exposure."""
        return records["shipment_state"]

    server.run(transport="stdio")


if __name__ == "__main__":
    serve(*sys.argv[1:])
