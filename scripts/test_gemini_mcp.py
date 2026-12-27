import asyncio
import os
from getpass import getpass

import httpx2
from dotenv import load_dotenv
from google import genai
from google.genai import types
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL")
MCP_URL = "http://127.0.0.1:8000/mcp"


async def main():
    if not API_KEY or not MODEL:
        raise RuntimeError("GEMINI_API_KEY or GEMINI_MODEL is missing.")

    token = getpass("Enter your fresh Twiggy Genie bearer token: ")

    if not token.strip():
        raise RuntimeError("Bearer token cannot be empty.")

    gemini = genai.Client(api_key=API_KEY)

    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {token.strip()}"},
        timeout=60,
    ) as http_client:

        async with streamable_http_client(
            MCP_URL,
            http_client=http_client,
        ) as (read_stream, write_stream):

            async with ClientSession(
                read_stream,
                write_stream,
            ) as session:

                await session.initialize()

                available_tools = await session.list_tools()

                print("\nAuthenticated MCP connection successful.")
                print("Available tools:")
                for tool in available_tools.tools:
                    print("-", tool.name)

                print("\nAsking Gemini to search Bengaluru restaurants...")

                response = await gemini.aio.models.generate_content(
                    model=MODEL,
                    contents=(
                        "Use the search_restaurants MCP tool to find "
                        "restaurants in Bengaluru. Return the first "
                        "five restaurant names and their ratings. "
                        "Do not add anything to the cart or place an order."
                    ),
                    config=types.GenerateContentConfig(
                        tools=[session],
                        temperature=0.2,
                    ),
                )

                print("\nGEMINI RESPONSE:")
                print(response.text)


if __name__ == "__main__":
    asyncio.run(main())