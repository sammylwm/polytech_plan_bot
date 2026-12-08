import asyncio
import logging
from html import escape

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message, Update

from core.api import Deadline

MAX_FILES = 5
MAX_FILE_SIZE = 20 * 1024 * 1024
logger = logging.getLogger(__name__)


class AlbumMiddleware(BaseMiddleware):
    def __init__(self):
        self.albums: dict[tuple[int, str], list[Message]] = {}
        self.pending: dict[tuple[int, int | None], asyncio.Future[None]] = {}

    async def __call__(self, handler, event: Update, data):
        message = event.message
        if message is None:
            return await handler(event, data)
        sender = (message.chat.id, message.from_user.id if message.from_user else None)
        previous = self.pending.get(sender)
        if not message.media_group_id:
            if previous is not None:
                await asyncio.shield(previous)
            return await handler(event, data)
        key = (message.chat.id, message.media_group_id)
        if key in self.albums:
            self.albums[key].append(message)
            return
        messages = self.albums[key] = [message]
        completed = self.pending[sender] = asyncio.get_running_loop().create_future()
        try:
            await asyncio.sleep(1)
            self.albums.pop(key, None)
            if previous is not None:
                await asyncio.shield(previous)
            data["album"] = sorted(messages, key=lambda item: item.message_id)
            return await handler(event, data)
        finally:
            if self.albums.get(key) is messages:
                self.albums.pop(key)
            if self.pending.get(sender) is completed:
                self.pending.pop(sender)
            completed.set_result(None)


def attachment_from_message(message: Message) -> tuple[str, int] | None:
    if message.document:
        return f"document:{message.document.file_id}", message.document.file_size or 0
    if message.photo:
        photo = message.photo[-1]
        return f"photo:{photo.file_id}", photo.file_size or 0
    return None


async def send_attachments(message: Message, deadlines: list[Deadline]) -> None:
    for deadline in deadlines:
        caption = f"📎 {escape(deadline.subject)} · {deadline.date:%d.%m.%Y}"
        for attachment in deadline.attachments:
            kind, _, file_id = attachment.partition(":")
            sender = {
                "photo": message.answer_photo,
                "document": message.answer_document,
            }.get(kind)
            if sender is None or not file_id:
                logger.warning("Unknown deadline attachment %s", attachment)
                continue
            try:
                await sender(file_id, caption=caption)
            except TelegramAPIError:
                logger.exception("Failed to send deadline attachment %s", attachment)
                await message.answer(f"Не удалось отправить вложение к ДЗ: {caption}")
