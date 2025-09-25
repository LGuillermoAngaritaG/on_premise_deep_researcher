from pydantic_ai import Agent
from models.db_models import ChatMessage
from models.deep_research import Message
from pydantic_ai import ModelRequestNode, CallToolsNode, UserPromptNode
from pydantic_ai.messages import ToolReturnPart, TextPart, ToolCallPart
from pydantic_graph import End

def node_to_message(node):
    """Parses agent nodes into Message objects"""
    if isinstance(node, UserPromptNode):
        return ChatMessage(role="user", content=node.user_prompt)
    elif isinstance(node, ModelRequestNode):
        parts = node.request.parts
        for part in parts:
            if isinstance(part, ToolReturnPart):
                return ChatMessage(role="tool_result", content={"tool_name": part.tool_name, "content": part.content})
            else: 
                # return Message(type="thoughts", content={"content": part})
                pass
    elif isinstance(node, CallToolsNode):
        parts = node.model_response.parts
        for part in parts:
            if isinstance(part, ToolCallPart):
                return ChatMessage(role="tool_call", content={"tool_name": part.tool_name, "args": part.args})
    elif isinstance(node, End):
        return ChatMessage(role="end_node", content={"output": node.data.output.model_dump()})
    else:
        pass
        # return ChatMessage(role="error", content=f"Error processing node: {str(node)}")




def message_parser(message: Message):
    """Convert a planning agent node into a Message"""
    if message.type == "user_prompt":
        pass

    elif message.type == "model_request":
        pass

    elif message.type == "tool_call":
        tool_name = message.content["tool_name"]
        if tool_name == "final_result":
            pass
        else:
            yield f"🛠️ Using tool: {tool_name} with args {message.content["args"]}"

    elif message.type == "tool_result":
        tool_name = message.content["tool_name"]
        if len(message.content["content"]) > 1000:
            content = f"{message.content["content"][:1000]} ... [truncated]"
        else:
            content = message.content["content"]
        yield f"🔍 Result from tool: {tool_name} {content}"

    elif message.type == "end_node":
        final_result = message.content["output"]
        if hasattr(final_result, "response"):
            yield f"📝 Final Plan:"
            yield final_result.response
        elif hasattr(final_result, "sections"):
            pass
        elif hasattr(final_result, "report"):
            yield f"📝 Final Report:"
            yield final_result.report
        else:
            yield str(final_result)

