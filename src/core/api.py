from datetime import date
from enum import StrEnum
from typing import Any, Literal

from aiohttp import ClientError, ClientSession
from pydantic import BaseModel, Field, TypeAdapter, ValidationError


class ApiErrorCode(StrEnum):
    NETWORK = "NETWORK"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    VALIDATION = "VALIDATION"
    UNKNOWN = "UNKNOWN"
    END_AFTER_START = "END_AFTER_START"
    LESSON_REQUIRES_DATE = "LESSON_REQUIRES_DATE"
    GROUP_NOT_FOUND = "GROUP_NOT_FOUND"
    TEACHER_NOT_FOUND = "TEACHER_NOT_FOUND"
    SCHEDULE_NOT_READY = "SCHEDULE_NOT_READY"
    UPSTREAM_UNAVAILABLE = "UPSTREAM_UNAVAILABLE"
    INVALID_SCHEDULE = "INVALID_SCHEDULE"
    SUBJECT_REQUIRED = "SUBJECT_REQUIRED"
    SUBJECT_NOT_FOUND = "SUBJECT_NOT_FOUND"
    DEADLINE_NOT_FOUND = "DEADLINE_NOT_FOUND"
    DATE_OR_TASK_REQUIRED = "DATE_OR_TASK_REQUIRED"
    AI_NOT_CONFIGURED = "AI_NOT_CONFIGURED"
    AI_UNAVAILABLE = "AI_UNAVAILABLE"
    INVALID_AI_RESPONSE = "INVALID_AI_RESPONSE"
    FIO_NOT_FOUND = "FIO_NOT_FOUND"
    AUTH_GROUP_NOT_FOUND = "AUTH_GROUP_NOT_FOUND"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    LOGIN_NOT_FOUND = "LOGIN_NOT_FOUND"
    INIT_DATA_INVALID = "INIT_DATA_INVALID"
    TOO_MANY_ATTEMPTS = "TOO_MANY_ATTEMPTS"
    LK_UNAVAILABLE = "LK_UNAVAILABLE"
    BOT_FORBIDDEN = "BOT_FORBIDDEN"


ERROR_CODES: dict[tuple[int, str], ApiErrorCode] = {
    (422, "end should be >= start"): ApiErrorCode.END_AFTER_START,
    (422, "Lesson requires a date or weekday"): ApiErrorCode.LESSON_REQUIRES_DATE,
    (404, "Группа не найдена"): ApiErrorCode.GROUP_NOT_FOUND,
    (404, "Преподаватель не найден"): ApiErrorCode.TEACHER_NOT_FOUND,
    (
        404,
        "Расписание для группы ещё не опубликовано",
    ): ApiErrorCode.SCHEDULE_NOT_READY,
    (502, "Сервис расписания недоступен"): ApiErrorCode.UPSTREAM_UNAVAILABLE,
    (
        502,
        "Сервис расписания вернул некорректные данные",
    ): ApiErrorCode.INVALID_SCHEDULE,
    (
        422,
        "Не удалось определить предмет. По какому предмету этот дедлайн?",
    ): ApiErrorCode.SUBJECT_REQUIRED,
    (404, "Предмет не найден в расписании"): ApiErrorCode.SUBJECT_NOT_FOUND,
    (404, "Дедлайн не найден"): ApiErrorCode.DEADLINE_NOT_FOUND,
    (
        422,
        "Не удалось определить дату или задание. Укажи их в тексте дедлайна.",
    ): ApiErrorCode.DATE_OR_TASK_REQUIRED,
    (503, "AI-сервис не настроен"): ApiErrorCode.AI_NOT_CONFIGURED,
    (502, "AI-сервис недоступен"): ApiErrorCode.AI_UNAVAILABLE,
    (502, "AI-сервис вернул некорректный ответ"): ApiErrorCode.INVALID_AI_RESPONSE,
    (404, "Фамилия не найдена"): ApiErrorCode.FIO_NOT_FOUND,
    (404, "Номер группы не найден"): ApiErrorCode.AUTH_GROUP_NOT_FOUND,
    (401, "Неверный логин или пароль"): ApiErrorCode.INVALID_CREDENTIALS,
    (
        410,
        "Ссылка для входа устарела. Запроси новую в боте",
    ): ApiErrorCode.LOGIN_NOT_FOUND,
    (
        403,
        "Открой ссылку кнопкой из бота в своём Telegram",
    ): ApiErrorCode.INIT_DATA_INVALID,
    (
        429,
        "Слишком много попыток. Запроси новую ссылку в боте",
    ): ApiErrorCode.TOO_MANY_ATTEMPTS,
    (
        502,
        "Личный кабинет не отвечает, попробуй позже",
    ): ApiErrorCode.LK_UNAVAILABLE,
    (403, "Неверный секрет бота"): ApiErrorCode.BOT_FORBIDDEN,
}


class ApiError(Exception):
    def __init__(self, status: int, detail: str = "", code: ApiErrorCode | None = None):
        super().__init__(detail or f"Polytech Plan API error ({status})")
        self.status = status
        self.detail = detail
        self.code = code or self.resolve(status, detail)

    @staticmethod
    def resolve(status: int, detail: str) -> ApiErrorCode:
        if status == 0:
            return ApiErrorCode.NETWORK
        if code := ERROR_CODES.get((status, detail)):
            return code
        if status == 422:
            return ApiErrorCode.VALIDATION
        return ApiErrorCode.UNKNOWN


class Lesson(BaseModel):
    class PairTime(BaseModel):
        start: str
        end: str

    subject: str
    pair: int
    pair_time: PairTime
    teacher: str = ""
    groups: list[str] = Field(default_factory=list)
    rooms: list[str] = Field(default_factory=list)
    type: str = ""
    weekday: int | None = None
    date_from: date | None = None
    date_to: date | None = None
    date_lesson: date | None = None
    link: str | None = None

    def as_dict(self) -> dict:
        return {
            "subject": self.subject,
            "pair": self.pair,
            "start": self.pair_time.start,
            "end": self.pair_time.end,
            "teacher": self.teacher,
            "groups": self.groups,
            "rooms": self.rooms,
            "type": self.type,
            "weekday": self.weekday,
            "date": self.date_lesson.isoformat() if self.date_lesson else None,
            "date_from": self.date_from.isoformat() if self.date_from else None,
            "date_to": self.date_to.isoformat() if self.date_to else None,
            "link": self.link,
        }


class ScheduleResponse(BaseModel):
    lessons: list[Lesson]


class Schedule(BaseModel):
    lessons: list[dict]


class ParsedDeadline(BaseModel):
    subject: str
    date: date
    homework: str


class DeadlineDraft(ParsedDeadline):
    group: str
    attachments: list[str] = Field(default_factory=list)


class Deadline(DeadlineDraft):
    id: int


class AuthResult(BaseModel):
    group: str | int
    fio: str


class LoginLink(BaseModel):
    id: str
    login_url: str
    expires_in: int


class LoginStatus(BaseModel):
    status: Literal["pending", "ready", "failed", "expired"]
    fio: str | None = None
    group: str | None = None


class PolytechApi:
    def __init__(
        self,
        session: ClientSession,
        base_url: str,
        auth_url: str = "",
        bot_secret: str = "",
    ):
        self.session = session
        self.base_url = self.api_root(base_url)
        self.auth_url = self.api_root(auth_url or base_url)
        self.bot_secret = bot_secret

    @staticmethod
    def api_root(url: str) -> str:
        return url.rstrip("/").removesuffix("/api") + "/api"

    @staticmethod
    async def error(response) -> ApiError:
        try:
            body = await response.json(content_type=None)
        except (ValueError, ClientError):
            body = None
        detail = body.get("detail") if isinstance(body, dict) else None
        if isinstance(detail, str):
            return ApiError(response.status, detail)
        if response.status == 422:
            return ApiError(response.status, code=ApiErrorCode.VALIDATION)
        return ApiError(response.status)

    async def request(
        self, method: str, path: str, response_type, base: str | None = None, **kwargs
    ) -> Any:
        try:
            async with self.session.request(
                method, (base or self.base_url) + path, **kwargs
            ) as response:
                if not response.ok:
                    raise await self.error(response)
                if response_type is None:
                    return None
                status = response.status
                try:
                    body = await response.json(content_type=None)
                except ValueError as exc:
                    raise ApiError(status, code=ApiErrorCode.INVALID_RESPONSE) from exc
        except (ClientError, TimeoutError) as exc:
            raise ApiError(0) from exc
        try:
            return TypeAdapter(response_type).validate_python(body)
        except ValidationError as exc:
            raise ApiError(status, code=ApiErrorCode.INVALID_RESPONSE) from exc

    async def create_login(self, owner: int, user_id: int | None) -> LoginLink:
        return await self.request(
            "POST",
            "/auth/sessions/",
            LoginLink,
            base=self.auth_url,
            json={"owner": owner, "user_id": user_id},
            headers={"X-Bot-Secret": self.bot_secret},
        )

    async def login_status(self, login_id: str) -> LoginStatus:
        return await self.request(
            "GET",
            f"/auth/sessions/{login_id}/",
            LoginStatus,
            base=self.auth_url,
            headers={"X-Bot-Secret": self.bot_secret},
        )

    @staticmethod
    def period(group: str, start: date, end: date) -> dict[str, str]:
        return {"group": group, "start": start.isoformat(), "end": end.isoformat()}

    async def schedule(
        self, group: str, start: date, end: date, session: bool = False
    ) -> Schedule:
        params = self.period(group, start, end)
        if session:
            params["session"] = "true"
        response = await self.request(
            "GET", "/schedule/", ScheduleResponse, params=params
        )
        return Schedule(lessons=[lesson.as_dict() for lesson in response.lessons])

    async def deadlines(self, group: str, start: date, end: date) -> list[Deadline]:
        return await self.request(
            "GET", "/deadlines/", list[Deadline], params=self.period(group, start, end)
        )

    async def parse(self, group: str, text: str) -> DeadlineDraft:
        parsed = await self.request(
            "POST",
            "/deadlines/parse/",
            ParsedDeadline,
            json={"group": group, "text": text},
        )
        return DeadlineDraft(group=group, **parsed.model_dump())

    async def create(self, draft: DeadlineDraft) -> Deadline:
        return await self.request(
            "POST", "/deadlines/", Deadline, json=draft.model_dump(mode="json")
        )

    async def delete(self, deadline_id: int) -> None:
        await self.request("DELETE", f"/deadlines/{deadline_id}/", None)
