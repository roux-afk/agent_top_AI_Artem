import os
from pathlib import Path
import sys

from langchain_core.messages import ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI

from src.utils.secrets import OPENROUTER_API_KEY

PROJECT = Path(__file__).resolve().parents[1]


def get_tools_used(response):
    return [{"name": message.name, "result": message.content}
            for message in response["messages"] if isinstance(message, ToolMessage)]


def get_resource_content(resources):
    return {str(blob.metadata["uri"]): blob.as_string() for blob in resources}


def client_setup():
    return MultiServerMCPClient({
        "main": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [str(PROJECT / "mcp-server.py")],
            "cwd": str(PROJECT),
            "env": {**os.environ, "IS_STDIO": "True"},
        },
        "web_search": {
            "transport": "stdio",
            "command": "uvx",
            "args": ["duckduckgo-mcp-server"],
        },
    })


def model_setup():
    url = os.getenv("LLM_BASE_URL")
    if url:
        return ChatOpenAI(model=os.getenv("LLM_MODEL", "local-homework"),
                          base_url=url, api_key=os.getenv("LLM_API_KEY", "local"),
                          temperature=0, max_tokens=150, timeout=60)
    if not OPENROUTER_API_KEY:
        raise RuntimeError("Укажите LLM_BASE_URL или OPENROUTER_API_KEY в окружении.")
    return ChatOpenAI(
        model=os.getenv("OPENROUTER_MODEL", "nvidia/nemotron-3.5-super-vl:free"),
        base_url="https://openrouter.ai/api/v1",
        api_key=OPENROUTER_API_KEY,
        temperature=0,
        max_tokens=200,
        timeout=45,
    )
