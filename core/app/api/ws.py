from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from app.core.state import AppState, get_state

router = APIRouter(tags=["ws"])


@router.websocket("/api/ws")
async def ws_events(websocket: WebSocket, state: Annotated[AppState, Depends(get_state)]):
    await websocket.accept()
    q = state.manager.events.subscribe()
    try:
        while True:
            event = await q.get()
            await websocket.send_json(event)
    except WebSocketDisconnect:
        pass
    finally:
        state.manager.events.unsubscribe(q)