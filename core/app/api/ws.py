from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.state import AppState

router = APIRouter(tags=["ws"])


@router.websocket("/api/ws")
async def ws_events(websocket: WebSocket):
    await websocket.accept()
    state: AppState = websocket.app.state.localstem
    q = state.manager.events.subscribe()
    try:
        while True:
            event = await q.get()
            await websocket.send_json(event)
    except WebSocketDisconnect:
        pass
    finally:
        state.manager.events.unsubscribe(q)