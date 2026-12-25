# EnariLab Fon Voice Bridge

A phone hotline that lets a French speaker hear and learn Fon. The caller dials a Twilio number, speaks French, and the agent answers with the Fon translation using EnariLab's fine-tuned NLLB-200 model.

Built for the **Twilio Voice AI Hackathon** (Track 1: The Voice AI Agent).

## How it works

```mermaid
sequenceDiagram
    participant C as Caller
    participant T as Twilio Conversation Relay
    participant S as FastAPI WebSocket
    participant M as EnariLab MT (NLLB-200 600M)
    C->>T: "Comment dit-on merci en fon ?"
    T->>S: prompt {voicePrompt, last: true}
    S->>M: translate fr -> fon
    M-->>S: "kú nú mì"
    S-->>T: text token {token, last: true}
    T-->>C: TTS: "En fon, on dit : kú nú mì."
```

- Twilio Conversation Relay handles telephony, French speech-to-text, turn-taking, and text-to-speech.
- The FastAPI WebSocket server receives the caller's French transcript, extracts the phrase to translate, runs EnariLab's fine-tuned NLLB-200 600M model, and sends the reply back as a text token.
- The agent can also end the call politely when the caller says "au revoir".

## Why it matters

Fon (Fɔngbe) is spoken by millions of people in Benin and Togo, but it is poorly served by voice assistants and translation tools. This prototype gives learners, diaspora families, and local services a simple way to hear Fon translations over an ordinary phone call, without installing an app. It is also a first step toward a full Fon voice→French hotline using EnariLab's FastConformer ASR and MADLAD-400 QLoRA translation models.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn server:app --host 127.0.0.1 --port 8000
```

Expose the server with a public HTTPS/WSS URL:

```bash
cloudflared tunnel --url http://127.0.0.1:8000
```

Set the public WebSocket URL and start the server:

```bash
export PUBLIC_WSS_URL="wss://<your-tunnel-host>/ws"
uvicorn server:app --host 127.0.0.1 --port 8000
```

In the Twilio Console, open the phone number you want to use and set its **Voice webhook** to:

```text
https://<your-tunnel-host>/twiml
```

Call the number and try:

- "Comment dit-on bonjour en fon ?"
- "Comment dit-on merci en fon ?"
- "Traduis je m'appelle Fernandez en fon."
- "Au revoir."

## Endpoints

- `GET /health` — health check.
- `GET /twiml` — returns the `<ConversationRelay>` TwiML for inbound calls.
- `WS /ws` — Conversation Relay WebSocket.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `PUBLIC_WSS_URL` | `wss://example.com/ws` | Public WebSocket URL passed to Conversation Relay |
| `ENARILAB_MT_MODEL` | `~/Labs/005/nllb-ffr/modele_nllb_ffr` | Path to the fine-tuned NLLB-200 model |

## Limitations

- **TTS pronunciation.** Twilio speaks the Fon text with a French voice. Tone marks and Fon phonology are only approximated. A production version should use a Fon TTS voice or pre-recorded audio.
- **French STT only.** Conversation Relay transcribes French, not Fon. A future version can use Twilio Media Streams + EnariLab's FastConformer ASR to accept Fon speech directly.
- **Model license.** The fine-tuned NLLB-200 600M model is CC-BY-NC-4.0 and is used here as a research/demo model, not a commercial release. EnariLab's MADLAD-400 3B QLoRA model (Apache 2.0) is the intended commercial path.
- **Prototype security.** The WebSocket endpoint does not yet validate `X-Twilio-Signature`; add Twilio request validation before exposing it publicly for production.

## License

Code: Apache 2.0. Model weights and datasets remain subject to their own licenses (NLLB-200: CC-BY-NC-4.0; FFR corpus license being clarified).
