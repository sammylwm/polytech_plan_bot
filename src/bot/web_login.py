import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from html import escape

from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from bot.api_errors import error_text
from bot.preferences import preferences
from core.api import ApiError, ApiErrorCode, AuthResult, LoginLink, PolytechApi

logger = logging.getLogger(__name__)
POLL_INTERVAL = 2
OnSuccess = Callable[[Message, AuthResult], Awaitable[None]]
pending: dict[int, asyncio.Task] = {}


def login_keyboard(link: LoginLink, private: bool) -> InlineKeyboardMarkup:
    button = (
        InlineKeyboardButton(
            text="🔐 Войти в ЛК", web_app=WebAppInfo(url=link.login_url)
        )
        if private
        else InlineKeyboardButton(text="🔐 Войти в ЛК", url=link.login_url)
    )
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


async def default_success(ms: Message, result: AuthResult) -> None:
    await ms.answer(
        f"✅ <b>Вход выполнен!</b>\n\n👤 {escape(result.fio)}\n"
        f"🎓 Твоя группа или ID: <b>{escape(str(result.group))}</b>\n\n"
        "Время и статус уведомлений можно изменить кнопками в /profile.",
        parse_mode="HTML",
    )


async def start_web_login(
    ms: Message,
    api: PolytechApi,
    owner: int,
    user_id: int,
    on_success: OnSuccess = default_success,
) -> None:
    private = ms.chat.type == ChatType.PRIVATE
    try:
        link = await api.create_login(owner, user_id if private else None)
    except ApiError as exc:
        await ms.answer(error_text(exc, "Не удалось начать вход"))
        return
    minutes = max(link.expires_in // 60, 1)
    sent = await ms.answer(
        "🔐 Нажми кнопку и введи логин и пароль от личного кабинета.\n\n"
        "Пароль вводится на защищённой странице и не попадает в переписку с ботом. "
        f"Ссылка действует {minutes} мин."
        + (
            ""
            if private
            else "\n\nВ группе вход выполнит тот, кто первым откроет ссылку."
        ),
        reply_markup=login_keyboard(link, private),
    )
    previous = pending.pop(owner, None)
    if previous is not None:
        previous.cancel()
    task = asyncio.create_task(
        wait_login(sent, api, owner, link, on_success), name=f"login:{owner}"
    )
    pending[owner] = task
    task.add_done_callback(
        lambda done: pending.pop(owner, None) if pending.get(owner) is done else None
    )


async def wait_login(
    sent: Message,
    api: PolytechApi,
    owner: int,
    link: LoginLink,
    on_success: OnSuccess,
) -> None:
    status = "expired"
    deadline = asyncio.get_running_loop().time() + link.expires_in + POLL_INTERVAL
    while asyncio.get_running_loop().time() < deadline:
        await asyncio.sleep(POLL_INTERVAL)
        try:
            result = await api.login_status(link.id)
        except ApiError as exc:
            if exc.code == ApiErrorCode.BOT_FORBIDDEN:
                with suppress(TelegramAPIError):
                    await sent.edit_reply_markup(reply_markup=None)
                await sent.answer(error_text(exc, "Не удалось проверить вход"))
                return
            if exc.status in (404, 410):
                break
            continue
        status = result.status
        if status != "pending":
            break
    with suppress(TelegramAPIError):
        await sent.edit_reply_markup(reply_markup=None)
    if status == "ready" and result.fio is not None and result.group is not None:
        auth = AuthResult(group=result.group, fio=result.fio)
        await preferences.set_credentials(owner, str(auth.group), auth.fio)
        await on_success(sent, auth)
    elif status == "failed":
        await sent.answer("Слишком много неудачных попыток. Отправь /login ещё раз.")
    else:
        await sent.answer(
            "Время на вход истекло. Отправь /login, чтобы получить новую ссылку."
        )
