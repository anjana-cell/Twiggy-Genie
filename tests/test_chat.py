import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from google.genai.errors import APIError

from app.routes.chat import (
    ChatServiceError,
    ChatResponse,
    _conversation_for,
    _format_order_preview,
    _is_explicit_confirmation,
    _conversations,
    OrderConfirmationRequired,
    TrackingClientSession,
    router,
)


class ChatEndpointTests(unittest.TestCase):
    def setUp(self):
        self.app = FastAPI()
        self.app.include_router(router)
        self.user = SimpleNamespace(id="test-user")
        self.client = TestClient(self.app)
        _conversations.clear()

    def tearDown(self):
        self.client.close()
        _conversations.clear()

    def test_chat_uses_authenticated_user_and_bearer_token(self):
        expected = ChatResponse(
            assistant_message="Here are some options.",
            tool_activity=[{
                "tool_name": "search_restaurants",
                "arguments": {},
                "status": "success",
            }],
        )
        with patch(
            "app.routes.chat._run_chat",
            new=AsyncMock(return_value=expected),
        ) as run_chat:
            with patch(
                "app.routes.chat.get_current_user",
                return_value=self.user,
            ) as authenticate:
                response = self.client.post(
                    "/api/chat",
                    headers={"Authorization": "Bearer test-access-token"},
                    json={"message": "Find restaurants"},
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["assistant_message"], expected.assistant_message)
        run_chat.assert_awaited_once()
        args = run_chat.await_args.args
        self.assertEqual(args[0].id, "test-user")
        self.assertEqual(args[1], "test-access-token")
        self.assertEqual(args[2], "Find restaurants")
        self.assertEqual(
            authenticate.call_args.args[0].credentials,
            "test-access-token",
        )

    def test_chat_rejects_missing_bearer_token(self):
        with patch("app.routes.chat._run_chat", new=AsyncMock()) as run_chat:
            response = self.client.post(
                "/api/chat",
                json={"message": "Find restaurants"},
            )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "authentication_required")
        run_chat.assert_not_awaited()

    def test_chat_rejects_frontend_user_id(self):
        with patch(
            "app.routes.chat.get_current_user",
            return_value=self.user,
        ):
            response = self.client.post(
                "/api/chat",
                headers={"Authorization": "Bearer test-access-token"},
                json={"message": "Find restaurants", "user_id": "another-user"},
            )

        self.assertEqual(response.status_code, 422)

    def test_conversations_are_separate_per_authenticated_user(self):
        first = _conversation_for("user-one")
        second = _conversation_for("user-two")

        first.pending_confirmation_id = "confirmation-one"

        self.assertIsNot(first, second)
        self.assertIsNone(second.pending_confirmation_id)

    def test_order_preview_is_formatted_from_tool_data_without_exposing_id(self):
        preview = _format_order_preview({
            "confirmation_id": "private-confirmation-id",
            "items": [{
                "dish_name": "Veggie bowl",
                "quantity": 2,
                "item_total": 500,
            }],
            "total_amount": 500,
        })

        self.assertIn('"Veggie bowl" x 2: 500', preview)
        self.assertIn("Total: 500", preview)
        self.assertNotIn("private-confirmation-id", preview)

    def test_malformed_preview_is_not_fabricated(self):
        with self.assertRaises(ChatServiceError):
            _format_order_preview({"items": []})

    def test_only_explicit_short_confirmation_phrases_are_accepted(self):
        self.assertTrue(_is_explicit_confirmation("Yes, please!"))
        self.assertTrue(_is_explicit_confirmation("I confirm."))
        self.assertFalse(_is_explicit_confirmation("Yes, but change the order"))
        self.assertFalse(_is_explicit_confirmation("Please preview the order"))


class OrderConfirmationTests(unittest.IsolatedAsyncioTestCase):
    async def test_unconfirmed_order_tool_call_never_reaches_mcp(self):
        conversation = _conversation_for("order-user")
        session = object.__new__(TrackingClientSession)
        session.conversation = conversation
        session.allow_place_order = False
        session.expected_confirmation_id = None

        with self.assertRaises(OrderConfirmationRequired):
            await session.call_tool(
                "place_order",
                {"confirmation_id": "untrusted-id"},
            )

        self.assertEqual(conversation.tool_activity[0]["status"], "blocked")


class ChatIdentityTests(unittest.TestCase):
    def test_invalid_token_is_a_structured_authentication_error(self):
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)
        try:
            with patch(
                "app.routes.chat.get_current_user",
                side_effect=HTTPException(
                    status_code=401,
                    detail="Invalid token",
                ),
            ):
                response = client.post(
                    "/api/chat",
                    headers={"Authorization": "Bearer invalid-token"},
                    json={"message": "Find restaurants"},
                )
        finally:
            client.close()

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "invalid_token")
        self.assertNotIn("invalid-token", response.text)

    def test_gemini_rate_limit_is_returned_as_429_without_provider_details(self):
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)
        try:
            with patch(
                "app.routes.chat.get_current_user",
                return_value=SimpleNamespace(id="rate-limited-user"),
            ), patch(
                "app.routes.chat._run_chat",
                new=AsyncMock(
                    side_effect=APIError(
                        429,
                        {"error": {"message": "provider-secret-detail"}},
                    )
                ),
            ):
                response = client.post(
                    "/api/chat",
                    headers={"Authorization": "Bearer test-token"},
                    json={"message": "Find restaurants"},
                )
        finally:
            client.close()

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["error"]["code"], "gemini_rate_limited")
        self.assertNotIn("provider-secret-detail", response.text)


if __name__ == "__main__":
    unittest.main()
