import asyncio
import json
import logging
import re
from uuid import uuid4

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, hook_config
from langchain_core.messages import AIMessage, ToolMessage

from src.process import client_setup, get_resource_content, get_tools_used, model_setup

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

WEATHER = "entry-weather-example://weather-letter"
PARIS = "info-excursion://Paris-trips"
YEKATERINBURG = "info-excursion://Yekaterinburg-trips"


class InputAudit(AgentMiddleware):
    def __init__(self, resources, allowed):
        self.resources = resources
        self.allowed = allowed

    async def aafter_model(self, state, runtime):
        # Некоторые локальные chat templates возвращают вызов как текст.
        last = state["messages"][-1]
        if not isinstance(last, AIMessage) or last.tool_calls or not isinstance(last.content, str):
            return None
        match = re.fullmatch(r"<tool_call>\s*(.*?)\s*</tool_call>", last.content.strip(), re.DOTALL)
        if not match:
            return None
        try:
            spec = json.loads(match[1])
        except json.JSONDecodeError:
            return None
        if not isinstance(spec, dict):
            return None
        name, arguments = spec.get("name"), spec.get("arguments")
        if name not in self.allowed or not isinstance(arguments, dict):
            return None
        previous = next((message for message in reversed(state["messages"][:-1])
                         if isinstance(message, ToolMessage)), None)
        if previous is not None:
            return {"messages": [AIMessage(content=str(previous.content), id=last.id)]}
        return {"messages": [AIMessage(content="", id=last.id, tool_calls=[{
            "name": name, "args": arguments, "id": uuid4().hex, "type": "tool_call",
        }])]}

    @hook_config(can_jump_to=["end"])
    async def abefore_agent(self, state, runtime):
        text = str(state["messages"][-1].content).strip()
        logger.info("Вход: %s | ресурсы: %s", text, self.resources)
        if not text or len(text) > 400:
            return {"messages": [AIMessage(content="Введите непустой запрос до 400 символов.")],
                    "jump_to": "end"}
        return None

    async def aafter_agent(self, state, runtime):
        logger.info("Ответ: %s | инструменты: %s", state["messages"][-1].content, get_tools_used(state))
        return None


async def run_case(client, model, tools, label, query, *, topic=None, style="beginner",
                   uris=(), allowed=()):
    system = ("Отвечай по-русски кратко. Для текущей погоды вызывай get_weather. "
              "Для сложения вызывай add. Для перевода температуры вызывай convert_temperature "
              "и передавай значения без изменений; если инструмент вернул ошибку, сообщи её. ")
    if uris and WEATHER not in uris:
        known = ", ".join(uri.split("//")[1].split("-")[0] for uri in uris)
        system += (f"Справки есть только по городам: {known}. Отвечай строго по тексту справок, "
                   "ничего не добавляй от себя. Для любого другого города из вопроса "
                   "напиши: «<город>: нет данных в справке».")
    if topic:
        messages = await client.get_prompt("main", "explain_topic",
                                           arguments={"topic": topic, "style": style})
        system += "\n\n" + "\n".join(str(message.content) for message in messages)
    if uris:
        resources = await client.get_resources("main", uris=list(uris))
        resource_text = get_resource_content(resources)
        system += "\n\n" + "\n\n".join(f"{uri}\n{text}" for uri, text in resource_text.items())
    chosen = [tool for tool in tools if tool.name in allowed]
    agent = create_agent(model=model, tools=chosen, system_prompt=system, middleware=[InputAudit(uris, allowed)])
    response = await agent.ainvoke({"messages": [{"role": "user", "content": query}]})
    print(json.dumps({"experiment": label, "input": query,
                      "output": response["messages"][-1].content,
                      "tools": get_tools_used(response), "resources": uris}, ensure_ascii=False), flush=True)


async def main():
    client = client_setup()
    model = model_setup()
    tools = await client.get_tools(server_name="main")
    topic = "кеш"
    for style in ("beginner", "analogy"):
        await run_case(client, model, tools, f"Промпт {style}", "Объясни эту тему.", topic=topic, style=style)
    comparison = "Что посетить на прогулке в Париже и Екатеринбурге? До двух предложений."
    await run_case(client, model, tools, "Один ресурс", comparison, uris=(PARIS,))
    await run_case(client, model, tools, "Два ресурса", comparison, uris=(PARIS, YEKATERINBURG))
    await run_case(client, model, tools, "Фильтрация", "   ")
    await run_case(client, model, tools, "Математика", "Через инструмент add сложи 17 и −9.",
                   allowed=("add",))
    await run_case(client, model, tools, "Погода", "Вызови get_weather для Paris и передай результат.",
                   uris=(WEATHER,), allowed=("get_weather",))
    await run_case(client, model, tools, "Новый ресурс", "Что посетить в Екатеринбурге?",
                   uris=(YEKATERINBURG,))
    for label, query in (
        ("Конвертер", "Переведи 25 градусов Цельсия в Фаренгейты."),
        ("Неизвестная единица", "Переведи 10 из единицы X в C."),
        ("Не число", "Переведи значение 'abc' из C в F."),
        ("Ниже абсолютного нуля", "Переведи -5 K в C."),
    ):
        await run_case(client, model, tools, label, query, allowed=("convert_temperature",))


if __name__ == "__main__":
    asyncio.run(main())
