"""Receipt upload endpoint: POST /api/koszyk/receipt, requires Home Assistant authentication."""

from __future__ import annotations

from http import HTTPStatus

from aiohttp import web

from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant

from . import messages
from .const import DOMAIN, RECEIPT_MAX_BYTES
from .receipts import detect_type


class ReceiptUploadView(HomeAssistantView):
    """Accepts one file (multipart, field `file`). Type from magic bytes, name given by the server."""

    url = "/api/koszyk/receipt"
    name = "api:koszyk:receipt"
    requires_auth = True

    def _error(self, hass: HomeAssistant, key: str, status: HTTPStatus) -> web.Response:
        """Text in the Home Assistant language and the key from which the card takes its translation."""
        return self.json_message(messages.text(key, messages.language(hass.config.language)), status, message_code=key)

    async def post(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        coordinator = hass.data.get(DOMAIN, {}).get("coordinator")
        if coordinator is None:
            return self._error(hass, "not_configured", HTTPStatus.SERVICE_UNAVAILABLE)
        if not coordinator.ai_status()["receipt"]:
            return self._error(hass, "no_ai_entity", HTTPStatus.BAD_REQUEST)
        if request.content_length and request.content_length > RECEIPT_MAX_BYTES + 64 * 1024:
            return self._error(hass, "file_too_big", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)

        reader = await request.multipart()
        field = await reader.next()
        while field is not None and getattr(field, "name", None) != "file":
            field = await reader.next()
        if field is None:
            return self._error(hass, "no_file", HTTPStatus.BAD_REQUEST)
        chunks: list[bytes] = []
        size = 0
        while chunk := await field.read_chunk(256 * 1024):
            size += len(chunk)
            if size > RECEIPT_MAX_BYTES:
                return self._error(hass, "file_too_big", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            chunks.append(chunk)
        content = b"".join(chunks)
        kind = detect_type(content[:16])
        if kind is None:
            return self._error(hass, "bad_file_type", HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
        receipt_id = await coordinator.async_receipt_uploaded(content, kind[0], kind[1])
        return self.json({"receipt_id": receipt_id})
