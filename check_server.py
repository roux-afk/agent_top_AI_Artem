"""Reproduce the server-side homework cases for stdio and Streamable HTTP."""

import argparse
import asyncio
import json
import os
from pathlib import Path
from statistics import median
import sys
import time

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

ROOT = Path(__file__).resolve().parent
RESOURCES = (
    "entry-weather-example://weather-letter",
    "info-excursion://Paris-trips",
    "info-excursion://Yekaterinburg-trips",
)


def print_result(**output):
    print(json.dumps(output, ensure_ascii=False), flush=True)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Use Streamable HTTP when a URL is provided.")
    args = parser.parse_args()
    transport = args.url or StdioTransport(
        command=sys.executable, args=[str(ROOT / "mcp-server.py")],
        env={**os.environ, "IS_STDIO": "True"}, cwd=str(ROOT),
    )
    started = time.perf_counter()
    async with Client(transport) as client:
        durations = []
        print_result(experiment="connection", transport="http" if args.url else "stdio",
                     milliseconds=round((time.perf_counter() - started) * 1000, 3))
        for _ in range(10):
            start = time.perf_counter()
            result = await client.call_tool("add", {"a": 2, "b": 3})
            assert result.content[0].text == "5"
            durations.append((time.perf_counter() - start) * 1000)
        print_result(experiment="add_latency", median_ms=round(median(durations), 3),
                     samples_ms=[round(value, 3) for value in durations])

        for topic, style in [("круговорот воды", "beginner"),
                             ("механизм внимания в трансформерах", "beginner"),
                             ("механизм внимания в трансформерах", "analogy"), ("", "beginner")]:
            try:
                result = await client.get_prompt("explain_topic", {"topic": topic, "style": style})
            except Exception as error:
                print_result(experiment="prompt", topic=topic, style=style, error=str(error))
            else:
                print_result(experiment="prompt", topic=topic, style=style,
                             result=result.messages[0].content.text)
        for uri in RESOURCES:
            items = await client.read_resource(uri)
            print_result(experiment="resource", uri=uri, result=items[0].text)
        for name, inputs in {
            "add": [{"a": 2, "b": 3}, {"a": -5, "b": 2}, {"a": "2", "b": 3}, {"a": "abc", "b": 3}],
            "get_weather": [{"city": city} for city in
                            ("Paris", "PARIS", "paris", "Yekaterinburg", "Учебноград-404", "")],
            "convert_temperature": [
                {"value": 100, "source": "C", "target": "F"},
                {"value": 0, "source": "K", "target": "C"},
                {"value": -1, "source": "K", "target": "C"},
            ],
        }.items():
            for case in inputs:
                result = await client.call_tool(name, case, raise_on_error=False)
                print_result(experiment=name, input=case, is_error=result.is_error,
                             result=[getattr(item, "text", str(item)) for item in result.content])


if __name__ == "__main__":
    asyncio.run(main())
