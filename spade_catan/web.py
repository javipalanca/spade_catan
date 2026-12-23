"""What the pages of the agents share: they are only for this computer."""

import json
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlsplit

from aiohttp import web

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


def refuse(status: type[web.HTTPException], reason: str) -> web.HTTPException:
    return status(text=json.dumps({"error": reason}), content_type="application/json")


def guarded(handler: Handler) -> Handler:
    """Only for the page itself: not for other webs open in the same browser."""

    async def answer(request: web.Request) -> web.StreamResponse:
        try:
            name = urlsplit(f"//{request.host}").hostname
        except ValueError:
            name = None
        if name not in ("localhost", "127.0.0.1", "::1"):
            raise refuse(web.HTTPForbidden, "this page is only for this computer")
        if request.method == "POST":
            # browsers do not let other webs send JSON without asking first
            if request.content_type != "application/json":
                raise refuse(web.HTTPUnsupportedMediaType, "only JSON")
            origin = request.headers.get("Origin")
            if origin and urlsplit(origin).netloc != request.host:
                raise refuse(web.HTTPForbidden, "another web cannot launch games")
        return await handler(request)

    return answer


async def read_json(request: web.Request) -> dict[str, Any]:
    try:
        data = await request.json()
    except ValueError as error:
        raise refuse(web.HTTPBadRequest, f"that is not JSON: {error}") from None
    if not isinstance(data, dict):
        raise refuse(web.HTTPBadRequest, "that is not an object")
    return data
