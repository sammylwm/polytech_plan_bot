import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from aiohttp import ClientError

from core.api import ApiError, ApiErrorCode, DeadlineDraft, PolytechApi


class ApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.session = MagicMock()
        self.request = self.session.request
        self.api = PolytechApi(self.session, "https://example.com/api/")
        self.day = date(2026, 11, 19)
        self.deadline = {
            "group": "261-329",
            "date": "2026-11-19",
            "subject": "Физика",
            "homework": "Сдать отчёт",
            "attachments": ["photo:abc", "document:def"],
        }

    def respond(self, body, status=200):
        self.request.return_value.__aenter__.return_value = SimpleNamespace(
            ok=status < 400, status=status, json=AsyncMock(return_value=body)
        )

    async def test_web_login_uses_auth_api_and_bot_secret(self):
        api = PolytechApi(
            self.session, "https://example.com/api/", "https://auth.example.com", "s"
        )
        self.respond({"id": "t", "login_url": "https://x/login?s=t", "expires_in": 600})
        link = await api.create_login(-100, None)
        self.assertEqual(link.id, "t")
        self.request.assert_called_with(
            "POST",
            "https://auth.example.com/api/auth/sessions/",
            json={"owner": -100, "user_id": None},
            headers={"X-Bot-Secret": "s"},
        )
        self.respond({"status": "ready", "fio": "Иван Иванов", "group": "261-329"})
        result = await api.login_status("t")
        self.assertEqual(result.group, "261-329")
        self.request.assert_called_with(
            "GET",
            "https://auth.example.com/api/auth/sessions/t/",
            headers={"X-Bot-Secret": "s"},
        )

    async def test_schedule_converts_lessons(self):
        params = {"group": "261-329", "start": "2026-11-19", "end": "2026-11-19"}
        self.respond(
            {
                "lessons": [
                    {
                        "subject": "Физика",
                        "pair": 2,
                        "pair_time": {"start": "10:40", "end": "12:10"},
                        "rooms": ["Н-405"],
                        "weekday": 4,
                        "date_lesson": "2026-11-19",
                    }
                ]
            }
        )
        result = await self.api.schedule("261-329", self.day, self.day)
        self.request.assert_called_with(
            "GET", "https://example.com/api/schedule/", params=params
        )
        lesson = result.lessons[0]
        self.assertEqual(lesson["start"], "10:40")
        self.assertEqual(lesson["end"], "12:10")
        self.assertEqual(lesson["date"], "2026-11-19")
        self.assertEqual(lesson["weekday"], 4)

    async def test_deadlines_parse_create_delete(self):
        params = {"group": "261-329", "start": "2026-11-19", "end": "2026-11-19"}
        self.respond([{"id": 42, **self.deadline}])
        result = await self.api.deadlines("261-329", self.day, self.day)
        self.assertEqual(result[0].attachments, ["photo:abc", "document:def"])
        self.request.assert_called_with(
            "GET", "https://example.com/api/deadlines/", params=params
        )

        self.respond({"subject": "Физика", "date": "2026-11-19", "homework": "Отчёт"})
        draft = await self.api.parse("261-329", "Сдать отчёт")
        self.assertEqual(draft.group, "261-329")
        self.assertEqual(draft.attachments, [])
        self.request.assert_called_with(
            "POST",
            "https://example.com/api/deadlines/parse/",
            json={"group": "261-329", "text": "Сдать отчёт"},
        )

        self.respond({"id": 42, **self.deadline}, status=201)
        saved = await self.api.create(DeadlineDraft.model_validate(self.deadline))
        self.assertEqual(saved.id, 42)
        self.request.assert_called_with(
            "POST", "https://example.com/api/deadlines/", json=self.deadline
        )

        self.respond(None, status=204)
        await self.api.delete(42)
        self.request.assert_called_with(
            "DELETE", "https://example.com/api/deadlines/42/"
        )

    async def test_known_errors_are_resolved(self):
        cases = [
            (404, "Группа не найдена", ApiErrorCode.GROUP_NOT_FOUND),
            (
                404,
                "Расписание для группы ещё не опубликовано",
                ApiErrorCode.SCHEDULE_NOT_READY,
            ),
            (502, "Сервис расписания недоступен", ApiErrorCode.UPSTREAM_UNAVAILABLE),
            (404, "Дедлайн не найден", ApiErrorCode.DEADLINE_NOT_FOUND),
            (503, "AI-сервис не настроен", ApiErrorCode.AI_NOT_CONFIGURED),
            (500, "boom", ApiErrorCode.UNKNOWN),
        ]
        for status, detail, code in cases:
            self.respond({"detail": detail}, status=status)
            with self.assertRaises(ApiError) as caught:
                await self.api.parse("261-329", "Сдать отчёт")
            self.assertEqual(caught.exception.status, status)
            self.assertEqual(caught.exception.detail, detail)
            self.assertEqual(caught.exception.code, code)

    async def test_validation_and_network_errors(self):
        self.respond({"detail": [{"loc": ["query", "group"]}]}, status=422)
        with self.assertRaises(ApiError) as caught:
            await self.api.deadlines("bad", self.day, self.day)
        self.assertEqual(caught.exception.code, ApiErrorCode.VALIDATION)

        self.respond({"lessons": "oops"})
        with self.assertRaises(ApiError) as caught:
            await self.api.schedule("261-329", self.day, self.day)
        self.assertEqual(caught.exception.code, ApiErrorCode.INVALID_RESPONSE)

        self.request.side_effect = ClientError()
        with self.assertRaises(ApiError) as caught:
            await self.api.schedule("261-329", self.day, self.day)
        self.assertEqual(caught.exception.code, ApiErrorCode.NETWORK)
