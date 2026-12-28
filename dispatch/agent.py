"""Propose a dispatch review queue. No warehouse mutations."""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from agents import Agent, Runner, RunConfig, GuardrailFunctionOutput, output_guardrail
from agents.mcp import MCPServerStdio
from pydantic import BaseModel, ConfigDict
from scripted_model import ScriptedModel
from .engine import ROOT, read
from .server import evidence


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    request_hold: list[str]
    escalate: list[str]
    monitor: list[str]
    exposure_usd: int
    staged_usd: int


def expected(data):
    def ids(state):
        return sorted(x["id"] for x in data["shipments"] if x["state"] == state)

    return Plan(
        request_hold=ids("staged"),
        escalate=ids("departed"),
        monitor=ids("held"),
        exposure_usd=data["exposure_usd"],
        staged_usd=data["staged_usd"],
    )


class Dispatch(MCPServerStdio):
    def __init__(self, path, site, lot, data):
        self.args = (path, site, lot)
        self.records = evidence(data)
        self.expected = expected(data)
        self.receipts = {}
        super().__init__(
            params={
                "command": sys.executable,
                "args": ["-m", "dispatch.server", str(path), site, lot],
                "cwd": str(ROOT.parent),
                "env": {},
            },
            name="dispatch",
            use_structured_content=True,
            cache_tools_list=True,
            failure_error_function=None,
            client_session_timeout_seconds=10,
        )

    async def call_tool(self, tool_name, arguments, meta=None, **kwargs):
        if (
            tool_name not in self.records
            or arguments not in (None, {})
            or tool_name in self.receipts
        ):
            raise ValueError("Invalid read")
        self.receipts[tool_name] = None
        response = await super().call_tool(tool_name, {}, meta=None)
        if response.is_error or response.structured_content != self.records[tool_name]:
            raise ValueError("Inconsistent evidence")
        self.receipts[tool_name] = response.structured_content
        return response

    def current(self):
        return evidence(read(*self.args)) == self.records


@output_guardrail
async def verify(context, agent, output: Plan):
    host = context.context
    ok = host.receipts == host.records and output == host.expected and host.current()
    return GuardrailFunctionOutput(
        output_info="Require complete, current dispatch evidence",
        tripwire_triggered=not ok,
    )


def scripted(**changes):
    # Hand-labelled answer for the bundled fixture, independent of the calculation.
    result = dict(
        request_hold=["S103"],
        escalate=["S102"],
        monitor=["S101"],
        exposure_usd=1040000,
        staged_usd=240000,
    )
    result.update(changes)
    return ScriptedModel(result, ("trace_lot", "shipment_state"))


async def investigate(
    model, path=ROOT / "events.jsonl", site="west", lot="Q17", role="dispatcher"
):
    if role != "dispatcher" or site not in {"west", "east"}:
        return {"status": "denied"}
    path = Path(path).resolve()
    try:
        data = read(path, site, lot)
        if data["status"] != "advisory":
            return data
        if len(data["paths"]) > 100:
            return {"status": "review", "reason": "evidence exceeds agent budget"}
        host = Dispatch(path, site, lot, data)
        async with asyncio.timeout(45):
            async with host:
                agent = Agent(
                    name="Dispatch analyst",
                    model=model,
                    mcp_servers=[host],
                    output_type=Plan,
                    output_guardrails=[verify],
                    instructions="Read trace_lot and shipment_state once each. "
                    "List shipment IDs sorted ascending, staged in request_hold, departed in escalate, held in monitor. "
                    "Report total exposure and staged USD once per order line. Return only the requested structured plan.",
                )
                result = await Runner.run(
                    agent,
                    "Which shipments need action before cutoff?",
                    context=host,
                    run_config=RunConfig(tracing_disabled=True),
                    max_turns=4,
                )
        if not host.current():
            return {"status": "review", "reason": "snapshot changed"}
        return dict(
            status="human review required",
            snapshot=data["snapshot"],
            site=site,
            lot=lot,
            tools=list(host.receipts),
            **result.final_output.model_dump(),
        )
    except Exception as exc:
        return dict(status="review", reason=type(exc).__name__)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--feed",
        type=Path,
        default=ROOT / "events.jsonl",
        help="Trusted local JSONL snapshot",
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--live-model")
    modes.add_argument("--challenge", choices=["departed", "duplicate"])
    args = parser.parse_args()
    changes = {
        "departed": dict(request_hold=["S102", "S103"], escalate=[]),
        "duplicate": dict(exposure_usd=1520000),
    }
    answer = asyncio.run(
        investigate(
            args.live_model or scripted(**changes.get(args.challenge, {})),
            path=args.feed,
        )
    )
    print(
        json.dumps(
            dict(mode="live" if args.live_model else "scripted", **answer), indent=2
        )
    )
    sys.exit(answer["status"] != "human review required")
