from datetime import date

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from bot.api_errors import error_text
from bot.identity import account_id
from bot.preferences import group_for_account
from core.api import ApiError, ApiErrorCode, PolytechApi

from .add import deadline_details
from .filters import LOGIN_REQUIRED

router = Router()


@router.message(Command("delete_deadline"), StateFilter(None))
async def command_delete_deadline(ms: Message, api: PolytechApi):
    if ms.from_user is None:
        return
    group = await group_for_account(account_id(ms, ms.from_user.id))
    if group is None:
        await ms.answer(LOGIN_REQUIRED)
        return
    try:
        deadlines = await api.deadlines(group, date.min, date.max)
    except ApiError as exc:
        await ms.answer(error_text(exc, "Не удалось загрузить ДЗ"))
        return
    if not deadlines:
        await ms.answer("В твоей группе нет ДЗ для удаления.")
        return
    await ms.answer("Выбери ДЗ для удаления:")
    for task in deadlines:
        await ms.answer(
            deadline_details(task),
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="Удалить",
                            callback_data=f"delete_ask:{task.id}:{task.date}",
                        ),
                    ]
                ]
            ),
        )


@router.callback_query(
    F.data.startswith("delete_ask:")
    | F.data.startswith("delete_yes:")
    | (F.data == "delete_no")
)
async def delete_deadline(callback: CallbackQuery, api: PolytechApi):
    ms = callback.message
    if not isinstance(ms, Message):
        await callback.answer()
        return
    if callback.data == "delete_no":
        await callback.answer("Удаление отменено.")
        await ms.edit_reply_markup(reply_markup=None)
        return
    try:
        action, raw_id, raw_date = callback.data.split(":")
        deadline_id, day = int(raw_id), date.fromisoformat(raw_date)
    except ValueError:
        await callback.answer("Кнопка устарела. Открой /delete_deadline.")
        return

    group = await group_for_account(account_id(ms, callback.from_user.id))
    if group is None:
        await callback.answer(LOGIN_REQUIRED, show_alert=True)
        return
    await callback.answer()
    try:
        tasks = await api.deadlines(group, day, day)
        task = next(
            (task for task in tasks if task.id == deadline_id and task.group == group),
            None,
        )
        if task is None:
            await ms.answer("ДЗ уже удалено или недоступно.")
            return
        if action == "delete_ask":
            await ms.answer(
                f"Удалить ДЗ для всей группы?\n{deadline_details(task)}",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="Да, удалить",
                                callback_data=f"delete_yes:{task.id}:{task.date}",
                            ),
                            InlineKeyboardButton(
                                text="Отмена", callback_data="delete_no"
                            ),
                        ]
                    ]
                ),
            )
            return
        await api.delete(deadline_id)
    except ApiError as exc:
        message = error_text(exc, "Не удалось удалить ДЗ")
        if exc.code == ApiErrorCode.DEADLINE_NOT_FOUND:
            await ms.edit_reply_markup(reply_markup=None)
        await ms.answer(message)
        return
    await ms.edit_reply_markup(reply_markup=None)
    await ms.answer("ДЗ удалено.")
