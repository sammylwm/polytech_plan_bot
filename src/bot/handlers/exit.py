import logging

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot.identity import account_id
from bot.preferences import preferences
from .auth_errors import clear_invalid_token, invalid_token_message
from core.api import ApiError, PolytechApi

router = Router()
logger = logging.getLogger(__name__)


@router.message(Command("exit"))
async def exit_account(ms: Message, api: PolytechApi):
    if ms.from_user is None:
        return
    owner = account_id(ms, ms.from_user.id)
    profile = await preferences.profile(owner)
    if profile is None or not profile.token:
        await ms.answer("Ты не вошёл в личный кабинет.")
        return
    try:
        await api.exit()
    except ApiError as exc:
        if exc.status == 401:
            await clear_invalid_token(exc)
            await ms.answer(invalid_token_message(exc))
            return
        logger.exception("Failed to exit Polytech account")
        await ms.answer("Не удалось выйти из личного кабинета. Попробуй позже.")
        return
    await preferences.clear_token(owner, profile.token)
    await ms.answer("Ты вышел из личного кабинета. Для входа отправь /start.")
