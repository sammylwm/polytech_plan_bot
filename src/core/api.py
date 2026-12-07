from datetime import date
import json
from typing import Literal

from aiohttp import ClientError, ClientSession, FormData
from pydantic import BaseModel, Field, TypeAdapter


class ApiError(Exception):
    def __init__(self, status: int, detail: str = ""):
        super().__init__(detail or f"Polytech Plan API error ({status})")
        self.status = status
        self.detail = detail


class DeadlinePreview(BaseModel):
    group: str
    date: date
    subject: str
    deadline: str


class Attachment(BaseModel):
    file_id: str = ""
    unique_id: str = ""
    name: str
    content_type: str = "application/octet-stream"
    size: int
    media_type: Literal["photo", "document"] = "document"
    url: str | None = None


class Deadline(DeadlinePreview):
    id: int
    attachments: list[Attachment] = Field(default_factory=list)


class Confirmation(BaseModel):
    status: Literal["created", "updated", "unchanged"]
    deadline: Deadline


class Schedule(BaseModel):
    lessons: list[dict]
    deadlines: list[dict] = Field(default_factory=list)


class AuthResult(BaseModel):
    group: str | int
    fio: str


class SessionTaskText(BaseModel):
    group: str
    semester: str
    text: str


class SessionTaskDraft(SessionTaskText):
    subject: str
    due_date: date | None = None


class SessionTask(SessionTaskDraft):
    id: int


class SessionSubject(BaseModel):
    subject: str
    text: str
    tasks: list[SessionTask]


class PolytechApi:
    def __init__(self, session: ClientSession, base_url: str):
        self.session = session
        self.base_url = base_url.rstrip("/").removesuffix("/api") + "/api"

    async def request(self, method: str, path: str, response_type, **kwargs):
        try:
            async with self.session.request(
                method, self.base_url + path, **kwargs
            ) as response:
                if not response.ok:
                    try:
                        body = await response.json()
                    except (ValueError, ClientError):
                        body = None
                    detail = body.get("detail") if isinstance(body, dict) else None
                    raise ApiError(
                        response.status,
                        detail
                        if isinstance(detail, str)
                        else json.dumps(body, ensure_ascii=False)
                        if body is not None
                        else "",
                    )
                return TypeAdapter(response_type).validate_python(await response.json())
        except (ClientError, TimeoutError, ValueError) as exc:
            raise ApiError(0) from exc

    async def authenticate(self, login: str, password: str) -> AuthResult:
        return await self.request(
            "POST",
            "/user/auth/",
            AuthResult,
            json={"login": login, "password": password},
        )

    @staticmethod
    def period(group: str, start: date, end: date) -> dict[str, str]:
        return {"group": group, "start": start.isoformat(), "end": end.isoformat()}

    async def schedule(self, group: str, start: date, end: date) -> Schedule:
        return await self.request(
            "GET", "/schedule/", Schedule, params=self.period(group, start, end)
        )

    async def deadlines(self, group: str, start: date, end: date) -> list[Deadline]:
        return await self.request(
            "GET", "/deadline/", list[Deadline], params=self.period(group, start, end)
        )

    async def parse(self, group: str, text: str) -> DeadlinePreview:
        return await self.request(
            "POST",
            "/deadline/parse/",
            DeadlinePreview,
            json={"group": group, "text": text},
        )

    async def confirm(
        self,
        preview: DeadlinePreview,
        attachments: list[dict] | None = None,
    ) -> Confirmation:
        fields = preview.model_dump(mode="json")
        if not attachments:
            return await self.request(
                "POST", "/deadline/confirm/", Confirmation, json=fields
            )

        def multipart():
            form = FormData()
            for name, value in fields.items():
                form.add_field(name, value)
            for filename, content_type, file_obj in attachments:
                form.add_field(
                    "attachments",
                    file_obj,
                    filename=filename,
                    content_type=content_type,
                )
            return form()

        return await self.request(
            "POST", "/deadline/confirm/", Confirmation, data=multipart
        )

    async def delete(self, deadline_id: int) -> None:
        await self.request(
            "DELETE", "/deadline/", dict[str, str], params={"id": deadline_id}
        )

    async def session_tasks(self, group: str, semester: str) -> list[SessionSubject]:
        return await self.request(
            "GET",
            "/session-task/",
            list[SessionSubject],
            params={"group": group, "semester": semester},
        )

    async def add_session_task(self, task: SessionTaskDraft) -> SessionTask:
        return await self.request(
            "POST", "/session-task/", SessionTask, json=task.model_dump(mode="json")
        )

    async def add_session_tasks_from_text(
        self, task: SessionTaskText
    ) -> SessionSubject:
        return await self.request(
            "POST", "/session-task/", SessionSubject, json=task.model_dump(mode="json")
        )
