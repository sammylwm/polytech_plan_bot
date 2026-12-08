import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram.types import Chat, Message, User

from bot.handlers.deadline_buttons import show_schedule_deadlines
from bot.handlers.filters import UnregisteredUser
from bot.identity import account_id
from bot.preferences import ProfileSettings, preferences
from bot.web_login import wait_login
from core.api import LoginLink, LoginStatus


def message(chat_id, chat_type, sender=123):
    return Message(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=chat_id, type=chat_type),
        from_user=User(id=sender, is_bot=False, first_name="Test"),
        text="261-329",
    )


class ChatIdentityTests(unittest.IsolatedAsyncioTestCase):
    def test_private_and_group_identity(self):
        for chat_type, chat_id in (
            ("private", 123),
            ("group", -456),
            ("supergroup", -100456),
        ):
            for sender in (123, 789):
                ms = message(chat_id, chat_type, sender)
                self.assertEqual(
                    account_id(ms, sender),
                    sender if chat_type == "private" else chat_id,
                )

    async def test_registration_is_shared_in_a_group_only(self):
        member = message(-100456, "supergroup")
        another_member = message(-100456, "supergroup", 789)
        private = message(123, "private")
        checker = UnregisteredUser()
        profile = ProfileSettings(-100456, "261-329", fio="Иван Иванов")
        with (
            patch.object(
                preferences, "profile", side_effect=[None, profile, None]
            ) as load,
            patch.object(preferences, "set_credentials") as save,
            patch.object(Message, "edit_reply_markup", new_callable=AsyncMock),
            patch("bot.web_login.POLL_INTERVAL", 0),
        ):
            self.assertTrue(await checker(member))
            api = AsyncMock()
            api.login_status.return_value = LoginStatus(
                status="ready", group="261-329", fio="Иван Иванов"
            )
            success = AsyncMock()
            link = LoginLink(id="t", login_url="https://x/login?s=t", expires_in=600)
            await wait_login(member, api, -100456, link, success)
            self.assertFalse(await checker(another_member))
            self.assertTrue(await checker(private))
        api.login_status.assert_awaited_once_with("t")
        success.assert_awaited_once()
        save.assert_awaited_once_with(-100456, "261-329", "Иван Иванов")
        self.assertEqual(
            [call.args[0] for call in load.await_args_list], [-100456, -100456, 123]
        )

    async def test_deadline_button_requires_the_current_group(self):
        ms = message(-100456, "supergroup")
        callback = SimpleNamespace(
            data="schedule_tasks:261-329:2026-11-09:2026-11-10",
            message=ms,
            from_user=ms.from_user,
            answer=AsyncMock(),
        )
        api = AsyncMock()
        with patch.object(preferences, "profile", return_value=None):
            await show_schedule_deadlines(callback, api)
        api.deadlines.assert_not_awaited()
        callback.answer.assert_awaited_once()
