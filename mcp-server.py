from math import isfinite
from pathlib import Path

import requests
from fastmcp import FastMCP

from src.utils.secrets import is_stdio

server = FastMCP("Topic Experiment")
DATA = Path(__file__).resolve().parent / "src" / "data"


@server.prompt()
def explain_topic(topic: str, style: str = "beginner") -> str:
    """Составляет учебную инструкцию для модели."""
    topic = topic.strip()
    if not topic or not any(character.isalpha() for character in topic):
        raise ValueError("Введите тему, содержащую хотя бы одну букву.")
    instructions = {
        "beginner": "Объясни простыми словами. Дай короткое определение и один пример.",
        "analogy": "Объясни с бытовой аналогией и закончи тремя тезисами.",
    }
    if style not in instructions:
        raise ValueError("Выберите стиль beginner или analogy.")
    return f"Тема: {topic}. {instructions[style]}"


@server.resource("entry-weather-example://weather-letter", mime_type="text/markdown")
def write_3way_intro() -> str:
    """Как оформлять прогноз погоды."""
    return (DATA / "entry_letter.md").read_text(encoding="utf-8")


@server.resource("info-excursion://Paris-trips", mime_type="text/markdown")
def write_excursion_intro() -> str:
    """Учебная справка по прогулкам в Париже."""
    return (DATA / "paris_trips.md").read_text(encoding="utf-8")


@server.resource("info-excursion://Yekaterinburg-trips", mime_type="text/markdown")
def write_yekaterinburg_intro() -> str:
    """Учебная справка по прогулкам в Екатеринбурге."""
    return (DATA / "yekaterinburg_trips.md").read_text(encoding="utf-8")


@server.tool()
def add(a: int, b: int) -> str:
    """Складывает два целых числа."""
    return str(a + b)


@server.tool()
def convert_temperature(value: float | str, source: str, target: str) -> str:
    """Переводит градусы между Celsius (C), Fahrenheit (F) и Kelvin (K).

    Передавай value ровно так, как его написал пользователь, даже если это не число.
    """
    try:
        number = float(str(value).strip().replace(",", "."))
    except ValueError:
        return f"Ошибка: {value!r} не является числом."
    if not isfinite(number):
        return "Ошибка: укажите конечное числовое значение."
    source, target = source.strip().upper(), target.strip().upper()
    for unit in (source, target):
        if unit not in {"C", "F", "K"}:
            return f"Ошибка: неизвестная единица {unit!r}. Доступны C, F и K."
    celsius = {"C": number, "F": (number - 32) * 5 / 9, "K": number - 273.15}[source]
    if celsius < -273.15 - 1e-9:
        return "Ошибка: температура ниже абсолютного нуля."
    result = {"C": celsius, "F": celsius * 9 / 5 + 32, "K": celsius + 273.15}[target]
    return f"{number:g} {source} = {round(result, 2):g} {target}"


def weather_request(url, **params):
    response = requests.get(url, params=params, timeout=8)
    response.raise_for_status()
    return response.json()


@server.tool()
def get_weather(city: str) -> str:
    """Получает текущую погоду в городе через Open-Meteo."""
    city = city.strip()
    if not city:
        return "Укажите название города."
    try:
        locations = weather_request("https://geocoding-api.open-meteo.com/v1/search",
                                    name=city, count=1).get("results") or []
        if not locations:
            return f"Город {city!r} не найден."
        point = locations[0]
        weather = weather_request("https://api.open-meteo.com/v1/forecast",
                                  latitude=point["latitude"], longitude=point["longitude"],
                                  current_weather="true")["current_weather"]
        return f"{point['name']}: {weather['temperature']}°C, ветер {weather['windspeed']} км/ч."
    except requests.Timeout:
        return "Сервис погоды не ответил вовремя. Повторите запрос позже."
    except requests.exceptions.JSONDecodeError:
        return "Сервис погоды вернул неполные данные."
    except requests.RequestException:
        return "Не удалось связаться с сервисом погоды. Повторите запрос позже."
    except (AttributeError, KeyError, TypeError, ValueError):
        return "Сервис погоды вернул неполные данные."


if __name__ == "__main__":
    if str(is_stdio).casefold() == "true":
        server.run(transport="stdio")
    else:
        server.run(transport="streamable-http", host="127.0.0.1", port=8000)
