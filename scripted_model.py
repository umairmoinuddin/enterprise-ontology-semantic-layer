"""Recorded-style synthetic model turns. No API calls or model quality claims."""

from agents import Model, ModelResponse, Usage
from openai.types.responses import (
    ResponseFunctionToolCall,
    ResponseOutputText,
    ResponseOutputMessage,
)


class ScriptedModel(Model):
    def __init__(self, output=220, tools=("category_net", "reconcile_net")):
        self.output = output
        self.tools = iter(tools)
        self.turn = 0

    async def get_response(self, *args, **kwargs):
        import json

        self.turn += 1
        tool = next(self.tools, None)
        if tool:
            item = ResponseFunctionToolCall(
                type="function_call",
                name=tool,
                arguments="{}",
                call_id=f"step{self.turn}",
            )
        else:
            text = json.dumps(
                self.output
                if isinstance(self.output, dict)
                else {
                    "decision": "answer" if self.output is not None else "empty",
                    "net_usd": self.output,
                }
            )
            item = ResponseOutputMessage(
                type="message",
                id="msg",
                role="assistant",
                status="completed",
                content=[
                    ResponseOutputText(type="output_text", text=text, annotations=[])
                ],
            )
        return ModelResponse(output=[item], usage=Usage(), response_id=None)

    async def stream_response(self, *args, **kwargs):
        raise NotImplementedError
