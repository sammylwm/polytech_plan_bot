from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot.identity import account_id
from bot.preferences import preferences

router = Router()


@router.message(Command("exit"))
async def exit_account(ms: Message):
    if ms.from_user is None:
        return
    owner = account_id(ms, ms.from_user.id)
    profile = await preferences.profile(owner)
    if profile is None:
        await ms.answer("Ты не вошёл в личный кабинет.")
        return
    await preferences.delete_profile(owner)
    await ms.answer("Ты вышел из личного кабинета. Для входа отправь любое сообщение.")
