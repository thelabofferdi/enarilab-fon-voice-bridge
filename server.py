"""EnariLab Fon Voice Bridge — Twilio Conversation Relay server.

Endpoints:
  GET  /twiml  -> TwiML that connects an inbound call to Conversation Relay
  WS   /ws     -> Conversation Relay WebSocket; translates French speech to Fon

Run locally:
  uvicorn server:app --host 127.0.0.1 --port 8000
Expose with:
  cloudflared tunnel --url http://127.0.0.1:8000
Then set PUBLIC_WSS_URL=wss://<tunnel-host>/ws and point the Twilio number's
voice webhook to https://<tunnel-host>/twiml.
"""

from __future__ import annotations

import json
import logging
import os
from xml.sax.saxutils import escape

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response

from translator import Translator, build_reply

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("enarilab-voice-bridge")

app = FastAPI(title="EnariLab Fon Voice Bridge")
translator = Translator()

WELCOME = (
    "Bonjour, bienvenue chez EnariLab. Je suis votre guide pour apprendre le fon. "
    "Dites-moi une phrase en français, par exemple : comment dit-on bonjour en fon ?"
)


def twiml_response() -> str:
    ws_url = os.environ.get("PUBLIC_WSS_URL", "wss://example.com/ws")
    attrs = {
        "url": ws_url,
        "welcomeGreeting": WELCOME,
        "language": "fr-FR",
        "ttsProvider": "Google",
        "voice": "fr-FR-Chirp3-HD-Aoede",
        "transcriptionProvider": "Deepgram",
        "speechTimeout": "auto",
        "interruptible": "any",
    }
    attr_text = " ".join(f'{key}="{escape(value)}"' for key, value in attrs.items())
    return f"<Response><Connect><ConversationRelay {attr_text} /></Connect></Response>"


@app.get("/health")
async def health() -> dict:
    return {"ok": True, "service": "enarilab-fon-voice-bridge"}


@app.get("/twiml")
async def twiml() -> Response:
    return Response(content=twiml_response(), media_type="application/xml")


@app.websocket("/ws")
async def conversation_relay(ws: WebSocket) -> None:
    await ws.accept()
    session_id = None
    try:
        while True:
            raw = await ws.receive_text()
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                log.warning("non-JSON message: %s", raw[:200])
                continue

            msg_type = message.get("type")
            if msg_type == "setup":
                session_id = message.get("sessionId")
                log.info("setup session=%s from=%s to=%s", session_id, message.get("from"), message.get("to"))
                continue

            if msg_type == "prompt":
                if not message.get("last", True):
                    continue
                caller_text = (message.get("voicePrompt") or "").strip()
                log.info("prompt session=%s text=%r", session_id, caller_text)
                try:
                    reply = build_reply(caller_text, translator)
                except Exception:
                    log.exception("translation failed")
                    reply = "Désolé, je n'ai pas réussi à traduire. Pouvez-vous répéter ?"
                await ws.send_json(
                    {
                        "type": "text",
                        "token": reply,
                        "last": True,
                        "interruptible": True,
                        "preemptible": True,
                    }
                )
                continue

            if msg_type == "interrupt":
                log.info("interrupt session=%s", session_id)
                continue

            if msg_type == "dtmf":
                log.info("dtmf session=%s digit=%s", session_id, message.get("digit"))
                continue

            if msg_type == "error":
                log.error("twilio error session=%s: %s", session_id, message.get("description"))
                continue

            log.info("unhandled message type=%s", msg_type)
    except WebSocketDisconnect:
        log.info("websocket disconnected session=%s", session_id)
    except Exception:
        log.exception("websocket error session=%s", session_id)
