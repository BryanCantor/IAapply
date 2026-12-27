import asyncio
import json
import re
import sys
import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

MODELO = "qwen2.5-coder:7b"

def extraer_tool_call_de_texto(texto: str):
    """Si el modelo escribió un JSON de herramienta en texto, lo extrae."""
    match = re.search(r'\{.*"name"\s*:\s*".+?".*"arguments"\s*:\s*\{.*?\}.*\}', texto, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
        if "name" in data and "arguments" in data:
            return {"function": {"name": data["name"], "arguments": data["arguments"]}}
    except json.JSONDecodeError:
        return None
    return None

async def ejecutar_chat():
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["mcp-server/server.py"],
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            mcp_tools = await session.list_tools()

            ollama_tools = []
            for t in mcp_tools.tools:
                ollama_tools.append({
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description or "",
                        "parameters": t.input_schema,
                    },
                })

            print(f"[OK] Conectado al MCP. Herramientas disponibles: {[t.name for t in mcp_tools.tools]}")
            print("Escribe tu pregunta sobre los datos (o 'salir' para terminar):\n")

            mensajes = [
                {
                    "role": "system",
                    "content": (
                        "Eres un analista de datos experto. Tienes acceso a una base de datos PostgreSQL "
                        "con precios diarios de USD, EUR, ETH y DOGE usando las herramientas proporcionadas. "
                        "SIEMPRE consulta las herramientas para obtener datos reales antes de responder. "
                        "Responde de forma clara, concisa y en español."
                    ),
                }
            ]

            while True:
                pregunta = input("Tú > ").strip()
                if pregunta.lower() in ("salir", "exit", "quit"):
                    break
                if not pregunta:
                    continue

                mensajes.append({"role": "user", "content": pregunta})

                respuesta = ollama.chat(model=MODELO, messages=mensajes, tools=ollama_tools)
                msg = respuesta["message"]
                mensajes.append(msg)

                # 1. Revisamos si llegó en tool_calls nativo
                llamadas = msg.get("tool_calls") or []

                # 2. Si no, revisamos si el modelo escribió el JSON en el texto
                if not llamadas and msg.get("content"):
                    extraida = extraer_tool_call_de_texto(msg["content"])
                    if extraida:
                        llamadas = [extraida]

                if llamadas:
                    for call in llamadas:
                        nombre_tool = call["function"]["name"]
                        args_tool = call["function"]["arguments"]
                        print(f"  [IA -> MCP] Usando '{nombre_tool}' con {args_tool}...")

                        resultado = await session.call_tool(nombre_tool, arguments=args_tool)
                        contenido = "\n".join(
                            c.text for c in resultado.content if hasattr(c, "text")
                        )

                        mensajes.append({
                            "role": "tool",
                            "content": contenido,
                        })

                    respuesta_final = ollama.chat(model=MODELO, messages=mensajes)
                    texto_final = respuesta_final["message"]["content"]
                    mensajes.append(respuesta_final["message"])
                    print(f"\nIA > {texto_final}\n")
                else:
                    print(f"\nIA > {msg.get('content', '')}\n")

if __name__ == "__main__":
    asyncio.run(ejecutar_chat())
