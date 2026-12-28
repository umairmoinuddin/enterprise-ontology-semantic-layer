"""OpenAI Agents SDK runner with two verified MCP reads per decision."""

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Literal

from agents import Agent, Runner, RunConfig, GuardrailFunctionOutput, output_guardrail
from agents.mcp import MCPServerStdio
from pydantic import BaseModel, ConfigDict

from agent_tool import categories, revision
from revenue_mcp import Audit, Metric
from semantic import Context


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    decision: Literal["answer", "empty", "review"]
    net_usd: int | None


class EvidenceServer(MCPServerStdio):
    schemas = {"category_net": Metric, "reconcile_net": Audit}

    def __init__(self, ctx, category):
        super().__init__(
            params={
                "command": sys.executable,
                "args": [
                    str(Path(__file__).with_name("revenue_mcp.py").resolve()),
                    ctx.tenant,
                    category,
                ],
                "env": {},
            },
            name="revenue",
            cache_tools_list=True,
            use_structured_content=True,
            client_session_timeout_seconds=10,
            failure_error_function=None,
        )
        self.category = category
        self.receipts = {}
        self.calls = []
        self.version = revision()

    async def call_tool(self, tool_name, arguments, meta=None, **kwargs):
        if tool_name not in self.schemas or arguments not in ({}, None):
            raise ValueError("Unexpected tool or arguments")
        if tool_name in self.calls:
            raise ValueError("Repeated read")
        self.calls.append(tool_name)
        response = await super().call_tool(tool_name, {}, meta=None)
        if response.is_error:
            raise ValueError("Evidence unavailable")
        data = self.schemas[tool_name].model_validate(response.structured_content)
        if data.category != self.category or data.revision != self.version:
            raise ValueError("Scope mismatch")
        self.receipts[tool_name] = data
        return response

    def supports(self, proposal):
        if self.receipts.keys() != self.schemas.keys():
            return False
        m = self.receipts["category_net"]
        a = self.receipts["reconcile_net"]
        return (
            m.net_usd == a.net_usd == proposal.net_usd
            and m.paths == a.paths
            and (
                (
                    proposal.decision == "answer"
                    and m.net_usd is not None
                    and m.paths >= m.orders > 0
                )
                or (
                    proposal.decision == "empty"
                    and m.orders == m.paths == 0
                    and m.net_usd is None
                    and a.path_sum_usd is None
                )
            )
        )


@output_guardrail
async def agree(context, agent, output: Proposal):
    return GuardrailFunctionOutput(
        output_info="Require both sources and matching amounts",
        tripwire_triggered=not context.context.supports(output),
    )


async def investigate(ctx, category, model, metric="net revenue", timeout=45):
    if ctx.role != "analyst" or ctx.tenant not in {"atlas", "cedar"}:
        return {"decision": "denied"}
    if metric == "revenue":
        return {"decision": "clarify", "question": "Gross or net revenue?"}
    if metric != "net revenue" or category not in categories():
        return {"decision": "unsupported"}
    started = time.monotonic()
    server = EvidenceServer(ctx, category)
    try:
        async with asyncio.timeout(timeout):
            async with server:
                tools = await server.list_tools()
                if len(tools) != 2 or {t.name for t in tools} != set(server.schemas):
                    raise ValueError("Unexpected tool manifest")
                agent = Agent(
                    name="Revenue reviewer",
                    model=model,
                    instructions="Call category_net and reconcile_net exactly once each. "
                    "Answer with net_usd only if both agree. Never use path_sum_usd "
                    "as the answer. For no matching orders return empty with null. "
                    "For disagreement return review with null.",
                    mcp_servers=[server],
                    output_type=Proposal,
                    output_guardrails=[agree],
                )
                run = await Runner.run(
                    agent,
                    f"What is net revenue for {category}?",
                    context=server,
                    max_turns=4,
                    run_config=RunConfig(tracing_disabled=True),
                )
                m = server.receipts["category_net"]
                a = server.receipts["reconcile_net"]
                result = dict(
                    decision=run.final_output.decision,
                    net_usd=m.net_usd,
                    orders=m.orders,
                    paths=m.paths,
                    category=category,
                    path_sum_usd=a.path_sum_usd,
                    ontology_sha256=m.revision,
                    tokens=run.context_wrapper.usage.total_tokens,
                )
    except Exception as exc:
        result = dict(decision="review", failure=type(exc).__name__)
    return dict(
        **result,
        tools=server.calls,
        elapsed_ms=round((time.monotonic() - started) * 1000),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("category", choices=categories(), nargs="?", default="equipment")
    modes = p.add_mutually_exclusive_group()
    modes.add_argument(
        "--challenge",
        choices=["overcount", "skip-audit"],
        help="Inject a scripted reporting error",
    )
    modes.add_argument("--live-model", help="Explicitly opt into a billable OpenAI run")
    args = p.parse_args()
    model = args.live_model
    if not model:
        from scripted_model import ScriptedModel

        if args.category != "equipment":
            p.error("Offline demo is scripted for equipment only")
        if args.challenge == "overcount":
            model = ScriptedModel(350)
        elif args.challenge == "skip-audit":
            model = ScriptedModel(tools=("category_net",))
        else:
            model = ScriptedModel()
    result = asyncio.run(investigate(Context("atlas", "analyst"), args.category, model))
    result["mode"] = "live" if args.live_model else "scripted"
    print(json.dumps(result, indent=2))
    raise SystemExit(result["decision"] not in {"answer", "empty"})
