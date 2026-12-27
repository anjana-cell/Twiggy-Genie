import asyncio
import getpass
import httpx2

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main():
    token = getpass.getpass("Enter your access token: ")

    headers = {
        "Authorization": f"Bearer {token}"
    }

    async with httpx2.AsyncClient(headers=headers) as http_client:

        async with streamable_http_client(
            "http://127.0.0.1:8000/mcp",
            http_client=http_client
        ) as (read_stream, write_stream):

            async with ClientSession(read_stream, write_stream) as session:

                await session.initialize()

                print("\nMCP connection successful!")

                tools = await session.list_tools()

                print("\nAvailable tools:")
                for tool in tools.tools:
                    print("-", tool.name)

                print("\nTesting search_restaurants...")

                result = await session.call_tool(
                    "search_restaurants",
                    arguments={"city": "Bengaluru"}
                )

                for content in result.content:
                    if hasattr(content, "text"):
                        print(content.text)


if __name__ == "__main__":
    asyncio.run(main())