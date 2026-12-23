import asyncio
import readline
import json
import os
import re
from contextlib import AsyncExitStack

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# ====== 1. 配置本地 LLM 与 MCP Server ======
LLM_URL = "http://127.0.0.1:8080/v1/chat/completions"
MODEL_NAME = "mlx-community/gemma-4-12b-it-4bit"

# 要连接的 MCP Server（GemFire 监控）
MCP_COMMAND = "/Users/chun/Projects/my-llm/mcp/lab2-gemfire-mcp/.venv/bin/python"
MCP_ARGS = ["/Users/chun/Projects/my-llm/mcp/lab2-gemfire-mcp/gemfire_mcp_server.py"]
MCP_ENV = {
    **os.environ,
    "GF_URL": "http://127.0.0.1:7070",
    "GF_API_PREFIX": "/management/v1",
    "GF_USER": "",
    "GF_PASS": "",
    "GF_VERIFY_SSL": "false",
}

# 需要人工在终端输入 y/n 确认的危险工具
DANGEROUS_TOOLS = {"create_region", "delete_region", "create_queue", "delete_queue", "consume_messages"}

# 是否在终端打印工具返回的原始 JSON（方便排查问题，不需要时改成 False）
SHOW_TOOL_OUTPUT = True


def clean_thought(text: str) -> str:
    """过滤 Gemma 4 可能吐出的 <|channel|>thought 标签"""
    if not text:
        return ""
    text = re.sub(r"<\|?channel\|?>thought.*?<\|?channel\|?>", "", text, flags=re.S)
    text = re.sub(r"<\|?channel\|?>thought", "", text)
    return text.replace("<channel|>", "").replace("<|channel|>", "").strip()


async def call_llm(messages: list[dict], tools: list[dict]) -> dict:
    """调用本地 OpenAI 兼容接口（强制带 repetition_penalty）"""
    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
        "temperature": 0.2,
        "repetition_penalty": 1.15,
        "stream": False,
    }
    async with httpx.AsyncClient(timeout=180.0, trust_env=False) as client:
        resp = await client.post(LLM_URL, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]


async def main():
    server_params = StdioServerParameters(
        command=MCP_COMMAND,
        args=MCP_ARGS,
        env=MCP_ENV,
    )

    async with AsyncExitStack() as stack:
        # 启动并连接 MCP Server
        stdio_transport = await stack.enter_async_context(stdio_client(server_params))
        read_stream, write_stream = stdio_transport
        session = await stack.enter_async_context(ClientSession(read_stream, write_stream))
        await session.initialize()

        # 获取 MCP 工具列表并转换成 OpenAI tools 格式
        mcp_tools_resp = await session.list_tools()
        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description or "",
                    "parameters": t.input_schema,
                },
            }
            for t in mcp_tools_resp.tools
        ]

        print(f"✅ 已连接 MCP Server，加载工具：{', '.join(t.name for t in mcp_tools_resp.tools)}")
        print("输入 q 退出。\n")

        messages = [
            {
                "role": "system",
                "content": "你是一个 GemFire 运维助手，请使用提供的工具回答问题。回答简洁准确，直接输出中文结果。",
            }
        ]

        while True:
            user_input = input("你 > ").strip()
            if not user_input:
                continue
            if user_input.lower() in ("q", "exit", "quit"):
                break

            messages.append({"role": "user", "content": user_input})

            # 工具调用循环（最多 5 轮，防止死循环）
            for _ in range(5):
                assistant_msg = await call_llm(messages, openai_tools)
                tool_calls = assistant_msg.get("tool_calls") or []

                # 没有工具调用，直接输出最终回答
                if not tool_calls:
                    content = clean_thought(assistant_msg.get("content") or "")
                    print(f"\nAI > {content}\n")
                    messages.append({"role": "assistant", "content": content})
                    break

                # 把 assistant 的 tool_calls 记入上下文
                messages.append(
                    {
                        "role": "assistant",
                        "content": clean_thought(assistant_msg.get("content") or ""),
                        "tool_calls": tool_calls,
                    }
                )

                # 逐个执行工具调用
                for tc in tool_calls:
                    fn_name = tc["function"]["name"]
                    fn_args = json.loads(tc["function"].get("arguments") or "{}")

                    print(f"🔧 准备调用工具: {fn_name}({json.dumps(fn_args, ensure_ascii=False)})")

                    # 危险操作人工审批
                    if fn_name in DANGEROUS_TOOLS:
                        ans = input(f"⚠️  [{fn_name}] 属于写/危险操作，确认执行？(y/N): ").strip().lower()
                        if ans != "y":
                            result_text = json.dumps({"status": "cancelled_by_user"}, ensure_ascii=False)
                            print("⛔ 已取消执行。")
                        else:
                            if "confirm" in fn_args:
                                fn_args["confirm"] = True
                            res = await session.call_tool(fn_name, fn_args)
                            result_text = "\n".join(c.text for c in res.content if hasattr(c, "text"))
                    else:
                        res = await session.call_tool(fn_name, fn_args)
                        result_text = "\n".join(c.text for c in res.content if hasattr(c, "text"))

                    if SHOW_TOOL_OUTPUT:
                        print(f"📥 工具返回: {result_text}")

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": result_text,
                        }
                    )


if __name__ == "__main__":
    asyncio.run(main())
