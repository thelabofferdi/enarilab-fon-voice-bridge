"""French <-> Fon translation for the EnariLab voice bridge.

Uses the fine-tuned NLLB-200 600M model from EnariLab. The model is loaded
lazily so the web server can start quickly.
"""

from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

DEFAULT_MODEL_DIR = Path(
    os.environ.get(
        "ENARILAB_MT_MODEL",
        str(Path.home() / "Labs/005/nllb-ffr/modele_nllb_ffr"),
    )
)


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip()


class Translator:
    def __init__(self, model_dir: str | Path = DEFAULT_MODEL_DIR, device: str = "cpu") -> None:
        self.model_dir = Path(model_dir)
        self.device = device
        self._tok = None
        self._model = None

    def _load(self) -> None:
        if self._model is not None:
            return
        if not self.model_dir.exists():
            raise FileNotFoundError(f"MT model not found: {self.model_dir}")
        torch.set_num_threads(max(1, min(8, os.cpu_count() or 1)))
        self._tok = AutoTokenizer.from_pretrained(str(self.model_dir), src_lang="fra_Latn")
        self._model = AutoModelForSeq2SeqLM.from_pretrained(str(self.model_dir), torch_dtype=torch.float32)
        self._model.to(self.device)
        self._model.eval()
        self._model.config.use_cache = True

    def _translate(self, text: str, src_lang: str, tgt_lang: str, max_new_tokens: int = 64) -> str:
        self._load()
        assert self._tok is not None and self._model is not None
        self._tok.src_lang = src_lang
        encoded = self._tok(text, return_tensors="pt", truncation=True, max_length=128).to(self.device)
        forced_bos = self._tok.convert_tokens_to_ids(tgt_lang)
        with torch.inference_mode():
            generated = self._model.generate(
                **encoded,
                forced_bos_token_id=forced_bos,
                num_beams=4,
                max_new_tokens=max_new_tokens,
                early_stopping=True,
            )
        return nfc(self._tok.batch_decode(generated, skip_special_tokens=True)[0])

    def fr_to_fon(self, text: str) -> str:
        return self._translate(nfc(text), "fra_Latn", "fon_Latn")

    def fon_to_fr(self, text: str) -> str:
        return self._translate(nfc(text), "fon_Latn", "fra_Latn")


def extract_phrase(text: str) -> str:
    """Extract the phrase to translate from a French voice command."""
    text = nfc(text)
    quoted = re.search(r"[\"“”«»']([^\"“”«»']{2,})[\"“”«»']", text)
    if quoted:
        return quoted.group(1).strip()
    text = re.sub(r"\s+en\s+fon\s*\??$", "", text, flags=re.I).strip()
    patterns = [
        r"comment\s+(?:on\s+)?dit[- ]on\s+(.+)$",
        r"comment\s+on\s+dit\s+(.+)$",
        r"comment\s+dit\s+(.+)$",
        r"traduis\s+(?:moi\s+)?(.+)$",
        r"traduire\s+(.+)$",
        r"en\s+fon[, ]+(.+)$",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            return match.group(1).strip(" ?.,!")
    return text.strip(" ?.,!")


def build_reply(text: str, translator: Translator) -> str:
    """Turn a French caller utterance into a spoken French reply with Fon."""
    text = nfc(text)
    lower = text.lower()
    if not text:
        return "Je n'ai pas bien entendu. Pouvez-vous répéter ?"
    is_translation_request = any(
        key in lower for key in ("comment dit", "comment on dit", "traduis", "traduire", "en fon")
    )
    if not is_translation_request and any(
        word in lower for word in ("au revoir", "à bientôt", "bonne journée", "merci beaucoup au revoir")
    ):
        return "Au revoir, et à bientôt sur EnariLab. Merci d'avoir appelé."

    phrase = extract_phrase(text)
    if not phrase:
        return "Je n'ai pas compris la phrase à traduire. Dites par exemple : comment dit-on bonjour en fon ?"

    fon = translator.fr_to_fon(phrase)
    if not fon:
        return "Je n'ai pas réussi à traduire cette phrase. Essayez une phrase plus courte."
    return (
        f"En fon, on dit : {fon}. "
        f"Je répète : {fon}. "
        "Vous pouvez demander une autre phrase, ou dire au revoir."
    )
