"""Keep synchronous database work off the HTTP streaming event loop."""

import asyncio
import concurrent.futures
import contextlib

from db import SessionLocal
from models import Conversation, User
import commerce
import genie


async def execute_chat(user_id, message, conversation_id=None, on_event=None):
    http_loop = asyncio.get_running_loop()
    started = concurrent.futures.Future()

    async def turn():
        started.set_result((asyncio.get_running_loop(), asyncio.current_task()))

        async def publish(update):
            # asyncio.Queue is not thread-safe; deliver progress on its owner's loop.
            http_loop.call_soon_threadsafe(on_event, update)

        # This session and all ORM objects belong exclusively to this worker.
        with SessionLocal() as db:
            user = db.get(User, user_id)
            if user is None:
                raise commerce.CommerceError("Account not found.", 401)
            async with asyncio.timeout(75):
                result = await genie.chat_turn(db, user, message, conversation_id,
                                               on_event=publish if on_event else None)
            from api import conversation_view

            snapshot = conversation_view(db, user, db.get(Conversation, result["conversation_id"]))
            result["approval"] = snapshot["approval"]
            result["order"] = snapshot["messages"][-1].get("order") if snapshot["messages"] else None
            return result

    operation = asyncio.create_task(asyncio.to_thread(lambda: asyncio.run(turn())))
    try:
        return await asyncio.shield(operation)
    except asyncio.CancelledError:
        def stop(future):
            loop, task = future.result()
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(task.cancel)

        # Also handles a disconnect before the worker has started.
        started.add_done_callback(stop)
        with contextlib.suppress(asyncio.CancelledError):
            await operation
        raise
