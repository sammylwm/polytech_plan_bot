from aiogram import Router
from aiogram.filters import Command, StateFilter
from aiogram.types import InputRichMessage, Message

from bot.identity import account_id
from bot.web_login import start_web_login
from core.api import PolytechApi

from .filters import UnregisteredUser

router = Router()


@router.message(Command("login"), StateFilter(None))
async def command_login(ms: Message, api: PolytechApi):
    if ms.from_user is None:
        return
    await start_web_login(ms, api, account_id(ms, ms.from_user.id), ms.from_user.id)


@router.message(StateFilter(None), UnregisteredUser())
async def not_sign(ms: Message, api: PolytechApi):
    if ms.from_user is None:
        return
    await ms.answer_rich(
        InputRichMessage(
            markdown=(
                "# 🎓 Давай познакомимся!\n\n"
                "Войди в личный кабинет, чтобы продолжить. "
                "Логин и пароль не нужно отправлять в чат."
            )
        )
    )
    await start_web_login(ms, api, account_id(ms, ms.from_user.id), ms.from_user.id)
