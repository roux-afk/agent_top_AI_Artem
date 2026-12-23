# Установка зависимостей 
setup:
	uv sync

# Запуск MCP сервера STDIO
mcp_stdio:
	npx @modelcontextprotocol/inspector -e IS_STDIO=True uv run mcp-server.py

# Запуск MCP сервера Streamable HTTP, необходимо выполнить две команды: mcp, inspector
mcp:
	IS_STDIO=False uv run mcp-server.py

# Запуск MCP Inspector
inspector:
	npx @modelcontextprotocol/inspector

# Запуск агента, который будет взаимодействовать с MCP сервером
agent:
	uv run main.py
	
