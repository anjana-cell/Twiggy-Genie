import asyncio
import getpass
import httpx2
import json

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def call_tool(session, tool_name, arguments=None):
    result = await session.call_tool(
        tool_name,
        arguments=arguments or {}
    )

    for item in result.content:
        if hasattr(item, "text"):
            print(item.text)

    if result.is_error:
        raise RuntimeError(f"{tool_name} failed")

    if not result.content or not hasattr(result.content[0], "text"):
        raise RuntimeError(f"No response received from {tool_name}")

    return json.loads(result.content[0].text)


async def main():
    token = getpass.getpass("Enter your access token: ")

    headers = {"Authorization": f"Bearer {token}"}

    async with httpx2.AsyncClient(headers=headers) as http_client:

        async with streamable_http_client(
            "http://127.0.0.1:8000/mcp",
            http_client=http_client
        ) as (read_stream, write_stream):

            async with ClientSession(
                read_stream,
                write_stream
            ) as session:

                await session.initialize()

                print("\n1. Checking restaurant menu...")

                await call_tool(
                    session,
                    "get_menu",
                    {"restaurant_id": "R001"}
                )

               
                print("\n3. Viewing cart...")

                await call_tool(session, "view_cart")

                print("\n4. Generating order preview...")

                preview = await call_tool(
                    session,
                    "preview_order"
                )

                confirmation_id = preview["confirmation_id"]

                print("\nOrder preview generated.")
                print("Total amount: ₹", preview["total_amount"])
                print("Confirmation ID:", confirmation_id)

                print("\n5. Waiting for your confirmation...")

                confirmation = input(
                    "Type YES to place this simulated test order: "
                ).strip().upper()

                if confirmation != "YES":
                    print("Order placement cancelled by user.")
                    return

                print("\n6. Placing order...")

                order = await call_tool(
                    session,
                    "place_order",
                    {"confirmation_id": confirmation_id}
                )

                order_id = order.get("order_id")

                if not order_id:
                    print("Order ID not found. Check the response above.")
                    return

                print("\nOrder ID:", order_id)

                print("\n7. Tracking order...")

                await call_tool(
                    session,
                    "track_order",
                    {"order_id": order_id}
                )

                print("\n8. Cancelling order...")

                await call_tool(
                    session,
                    "cancel_order",
                    {"order_id": order_id}
                )

                print("\n9. Verifying cancellation...")

                await call_tool(
                    session,
                    "track_order",
                    {"order_id": order_id}
                )

                print("\nORDER FLOW TEST COMPLETED.")


if __name__ == "__main__":
    asyncio.run(main())