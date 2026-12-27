import asyncio
import getpass
import sys

sys.path.insert(0, "backend")

from app.mcp_server import TwiggyTokenVerifier

async def main():
    token = getpass.getpass("Paste your JWT token (input hidden): ")

    verifier = TwiggyTokenVerifier()
    result = await verifier.verify_token(token)

    if result:
        print("\nSUCCESS: MCP authentication accepted.")
        print("Authenticated user ID:", result.subject)
    else:
        print("\nFAILED: MCP rejected the token.")

asyncio.run(main())