from html import escape

from aiogram import Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InputRichMessage, Message

from bot.identity import account_id
from bot.preferences import preferences
from core.api import ApiError, PolytechApi

from .filters import UnregisteredUser

router = Router()


class Authorization(StatesGroup):
    waiting_for_login = State()
    waiting_for_password = State()


@router.message(Authorization.waiting_for_login)
async def receive_login(ms: Message, state: FSMContext):
    if ms.from_user is None:
        return
    login = (ms.text or "").strip()
    if not login:
        await ms.answer("Отправь логин.")
        return
    await state.update_data(login=login)
    await state.set_state(Authorization.waiting_for_password)
    await ms.answer("Теперь отправь пароль.")


@router.message(Authorization.waiting_for_password)
async def receive_password(ms: Message, state: FSMContext, api: PolytechApi):
    if ms.from_user is None:
        return
    password = ms.text or ""
    data = await state.get_data()
    try:
        result = await api.authenticate(data.get("login", ""), password)
    except ApiError as exc:
        if exc.status in (400, 401, 403, 422):
            await state.set_state(Authorization.waiting_for_login)
            await state.update_data(login=None)
            await ms.answer("Логин или пароль неверны. Попробуй ещё раз, отправив логин.")
            return
        await ms.answer("Не удалось связаться с сервисом авторизации. Попробуй позже.")
        return
    owner = account_id(ms, ms.from_user.id)
    group = str(result.group)
    await preferences.set_credentials(owner, group, result.fio)

    await state.clear()
    await ms.answer(
        f"✅ <b>Вход выполнен!</b>\n\n👤 {escape(result.fio)}\n🎓 Твоя группа или ID: <b>{escape(group)}</b>\n\n"
        "Время и статус уведомлений можно изменить кнопками в /profile.",
        parse_mode="HTML",
    )


@router.message(StateFilter(None), UnregisteredUser())
async def not_sign(ms: Message, state: FSMContext):
    await state.set_state(Authorization.waiting_for_login)
    await ms.answer_rich(
        InputRichMessage(
            markdown=(
                "# 🎓 Давай познакомимся!\n\n"
                "Войди в аккаунт, чтобы продолжить.\n\n"
                "Отправь логин, затем пароль."
            )
        )
    )
