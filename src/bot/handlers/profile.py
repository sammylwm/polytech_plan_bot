import re
from dataclasses import replace
from datetime import time

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InputRichBlockButtons,
    InputRichBlockParagraph,
    InputRichBlockSectionHeading,
    InputRichMessage,
    Message,
    RichMessageButton,
)

from bot.identity import account_id
from bot.preferences import ProfileSettings, preferences
from bot.web_login import start_web_login
from core.api import AuthResult, PolytechApi

from .filters import LOGIN_REQUIRED

router = Router()


class Profile(StatesGroup):
    waiting_for_time = State()


def render_profile(user: ProfileSettings) -> InputRichMessage:
    enabled = user.reminders_enabled
    return InputRichMessage(
        blocks=[
            InputRichBlockSectionHeading(text="👤 Твой профиль", size=1),
            InputRichBlockParagraph(text=f"Имя: {user.fio}"),
            InputRichBlockParagraph(text=f"🎓 Группа: {user.group}"),
            InputRichBlockParagraph(
                text=(
                    f"⏰ Уведомления включены: ежедневно в {user.reminder_time:%H:%M} по Москве."
                    if enabled
                    else "🔕 Напоминания отключены."
                )
            ),
            InputRichBlockButtons(
                buttons=[
                    RichMessageButton(
                        text="🔐 Изменить аккаунт",
                        callback_data=f"profile:group:{user.telegram_id}",
                    ),
                ]
            ),
            InputRichBlockButtons(
                buttons=[
                    RichMessageButton(
                        text=f"⏰ Время: {user.reminder_time:%H:%M}",
                        callback_data=f"profile:time:{user.telegram_id}",
                    ),
                    RichMessageButton(
                        text="🔔 Включено" if enabled else "🔕 Выключено",
                        callback_data=f"profile:{'off' if enabled else 'on'}:{user.telegram_id}",
                    ),
                ]
            ),
        ]
    )


@router.message(Command("profile"), StateFilter(None))
async def command_profile(ms: Message):
    if ms.from_user is None:
        return
    profile = await preferences.profile(account_id(ms, ms.from_user.id))
    if profile is None:
        await ms.answer(LOGIN_REQUIRED)
        return
    await ms.answer_rich(render_profile(profile))


async def show_changed_profile(ms: Message, result: AuthResult) -> None:
    profile = await preferences.profile(account_id(ms, ms.chat.id))
    if profile is not None:
        await ms.answer_rich(render_profile(profile))


@router.callback_query(F.data.startswith("profile:"))
async def profile_action(cb: CallbackQuery, state: FSMContext, api: PolytechApi):
    _, action, owner = (cb.data or "").split(":", 2)
    if owner != str(account_id(cb.message, cb.from_user.id)):
        await cb.answer(
            "Это профиль другого пользователя. Открой свой через /profile.",
            show_alert=True,
        )
        return
    if not isinstance(cb.message, Message):
        await cb.answer()
        return
    if await state.get_state() is not None:
        await cb.answer(
            "Сначала заверши текущий ввод или отправь /cancel.", show_alert=True
        )
        return
    profile = await preferences.profile(account_id(cb.message, cb.from_user.id))
    if profile is None:
        await cb.answer(LOGIN_REQUIRED, show_alert=True)
        return
    if action == "group":
        await cb.answer()
        await start_web_login(
            cb.message,
            api,
            profile.telegram_id,
            cb.from_user.id,
            show_changed_profile,
        )
    elif action == "time":
        await state.set_state(Profile.waiting_for_time)
        await cb.answer()
        await cb.message.answer(
            "Отправь время уведомления в формате hh:mm, например 09:30. Часовой пояс: Москва. Отмена: /cancel"
        )
    elif action in ("on", "off"):
        await preferences.update_profile(
            profile.telegram_id, reminders_enabled=action == "on"
        )
        profile = replace(profile, reminders_enabled=action == "on")
        await cb.answer("Настройка сохранена")
        await cb.message.answer_rich(render_profile(profile))
    else:
        await cb.answer()


@router.message(Profile.waiting_for_time, Command("cancel"))
async def cancel_time_change(ms: Message, state: FSMContext):
    await state.clear()
    await ms.answer("Изменение времени отменено. Настройки: /profile")


@router.message(Profile.waiting_for_time)
async def change_time(ms: Message, state: FSMContext):
    if ms.from_user is None:
        return
    value = (ms.text or "").strip()
    if re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value) is None:
        await ms.answer(
            "Введи время в формате hh:mm от 00:00 до 23:59, например 09:30. Отмена: /cancel"
        )
        return
    profile = await preferences.profile(account_id(ms, ms.from_user.id))
    if profile is None:
        await state.clear()
        await ms.answer(LOGIN_REQUIRED)
        return
    reminder_time = time.fromisoformat(value)
    await preferences.update_profile(profile.telegram_id, reminder_time=reminder_time)
    profile = replace(profile, reminder_time=reminder_time)
    await state.clear()
    await ms.answer_rich(render_profile(profile))
