import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from google.genai.errors import APIError
from mcp import ClientSession

from app.routes.chat import (
    ChatServiceError,
    ChatResponse,
    ConversationState,
    CancellationTargetRequired,
    _conversation_for,
    _active_confirmation_id,
    _format_order_preview,
    _explicit_cancel_order_id,
    _is_explicit_confirmation,
    _requests_latest_cancellation,
    _redact_internal_ids,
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

    def test_internal_confirmation_and_order_ids_are_redacted_from_chat(self):
        state = ConversationState(
            confirmation_ids={"confirmation-secret"},
            order_ids={"actual-order-reference"},
        )

        message = _redact_internal_ids(
            "Confirmation confirmation-secret; order actual-order-reference.",
            state,
        )

        self.assertNotIn("confirmation-secret", message)
        self.assertNotIn("actual-order-reference", message)

    def test_expired_confirmation_is_cleared_before_it_can_be_reused(self):
        state = ConversationState(
            pending_confirmation_id="expired-confirmation",
            pending_confirmation_expires_at=(
                datetime.now(timezone.utc) - timedelta(seconds=1)
            ),
        )

        self.assertIsNone(_active_confirmation_id(state))
        self.assertIsNone(state.pending_confirmation_id)
        self.assertIsNone(state.pending_confirmation_expires_at)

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

    def test_latest_cancellation_and_explicit_order_id_are_recognized_safely(self):
        order_id = "12345678-1234-5678-9abc-123456789abc"
        self.assertTrue(_requests_latest_cancellation("Cancel my latest order"))
        self.assertTrue(_requests_latest_cancellation("Cancel my most recent order"))
        self.assertFalse(_requests_latest_cancellation("Do not cancel my latest order"))
        self.assertEqual(
            _explicit_cancel_order_id(f"Cancel order {order_id}"),
            order_id,
        )
        self.assertIsNone(
            _explicit_cancel_order_id(f"Do not cancel order {order_id}")
        )
        self.assertIsNone(
            _explicit_cancel_order_id(
                f"Cancel either {order_id} or 87654321-4321-8765-cba9-abcdef123456"
            )
        )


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

    async def test_confirmation_id_is_forwarded_internally_but_not_activity(self):
        confirmation_id = "valid-confirmation"
        conversation = ConversationState(
            pending_confirmation_id=confirmation_id,
            pending_confirmation_expires_at=(
                datetime.now(timezone.utc) + timedelta(minutes=5)
            ),
        )
        session = object.__new__(TrackingClientSession)
        session.conversation = conversation
        session.allow_place_order = True
        session.expected_confirmation_id = confirmation_id
        session.track_latest_order = False
        result = SimpleNamespace(
            is_error=False,
            structured_content={
                "order_id": "actual-order-id",
                "status": "placed",
                "total_amount": 120,
            },
            content=[],
        )

        with patch.object(
            ClientSession,
            "call_tool",
            new_callable=AsyncMock,
            return_value=result,
        ) as call_tool:
            await session.call_tool(
                "place_order",
                {"confirmation_id": confirmation_id},
            )

        self.assertEqual(
            call_tool.await_args.kwargs["arguments"]["confirmation_id"],
            confirmation_id,
        )
        self.assertEqual(
            conversation.tool_activity,
            [{"tool_name": "place_order", "status": "success"}],
        )
        self.assertEqual(
            conversation.order_confirmation["order_id"],
            "actual-order-id",
        )

    async def test_a_different_confirmation_id_is_blocked(self):
        session = object.__new__(TrackingClientSession)
        session.conversation = ConversationState()
        session.allow_place_order = True
        session.expected_confirmation_id = "user-one-confirmation"
        session.track_latest_order = False

        with patch.object(
            ClientSession,
            "call_tool",
            new_callable=AsyncMock,
        ) as call_tool:
            with self.assertRaises(OrderConfirmationRequired):
                await session.call_tool(
                    "place_order",
                    {"confirmation_id": "user-two-confirmation"},
                )

        call_tool.assert_not_awaited()
        self.assertEqual(
            session.conversation.tool_activity,
            [{"tool_name": "place_order", "status": "blocked"}],
        )

    async def test_latest_order_tracking_uses_backend_stored_order_id(self):
        conversation = ConversationState(last_order_id="actual-latest-order")
        session = object.__new__(TrackingClientSession)
        session.conversation = conversation
        session.allow_place_order = False
        session.expected_confirmation_id = None
        session.track_latest_order = True
        result = SimpleNamespace(
            is_error=False,
            structured_content={"order_id": "actual-latest-order", "status": "placed"},
            content=[],
        )

        with patch.object(
            ClientSession,
            "call_tool",
            new_callable=AsyncMock,
            return_value=result,
        ) as call_tool:
            await session.call_tool(
                "track_order",
                {"order_id": "model-supplied-id"},
            )

        self.assertEqual(
            call_tool.await_args.kwargs["arguments"]["order_id"],
            "actual-latest-order",
        )
        self.assertEqual(
            conversation.tool_activity,
            [{"tool_name": "track_order", "status": "success"}],
        )

    async def test_latest_cancellation_uses_authenticated_latest_lookup(self):
        session = object.__new__(TrackingClientSession)
        session.conversation = ConversationState()
        session.cancel_latest_order = True
        session.cancel_order_id = None
        result = SimpleNamespace(is_error=False, structured_content={"status": "cancelled"})

        with patch.object(
            ClientSession,
            "call_tool",
            new_callable=AsyncMock,
            return_value=result,
        ) as call_tool:
            await session.call_tool(
                "cancel_order",
                {"order_id": "model-guessed-id"},
            )

        self.assertEqual(
            call_tool.await_args.kwargs["arguments"],
            {"latest": True},
        )

    async def test_explicit_cancellation_uses_only_order_id_from_user_message(self):
        order_id = "12345678-1234-5678-9abc-123456789abc"
        session = object.__new__(TrackingClientSession)
        session.conversation = ConversationState()
        session.cancel_latest_order = False
        session.cancel_order_id = order_id
        result = SimpleNamespace(is_error=False, structured_content={"status": "cancelled"})

        with patch.object(
            ClientSession,
            "call_tool",
            new_callable=AsyncMock,
            return_value=result,
        ) as call_tool:
            await session.call_tool(
                "cancel_order",
                {"order_id": "different-model-supplied-id"},
            )

        self.assertEqual(
            call_tool.await_args.kwargs["arguments"],
            {"order_id": order_id},
        )

    async def test_ambiguous_cancellation_is_blocked_without_calling_mcp(self):
        session = object.__new__(TrackingClientSession)
        session.conversation = ConversationState()
        session.cancel_latest_order = False
        session.cancel_order_id = None

        with patch.object(
            ClientSession,
            "call_tool",
            new_callable=AsyncMock,
        ) as call_tool:
            with self.assertRaises(CancellationTargetRequired):
                await session.call_tool("cancel_order", {"order_id": "guessed-id"})

        call_tool.assert_not_awaited()
        self.assertEqual(
            session.conversation.tool_activity,
            [{"tool_name": "cancel_order", "status": "blocked"}],
        )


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
