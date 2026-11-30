# -*- coding: utf-8 -*-
"""Génère la voix off de la vidéo (une piste MP3 par phrase) avec edge-tts.

    _voix_env\\Scripts\\python docs\\voix\\gen_voix.py
"""
import asyncio
import json
from pathlib import Path

import edge_tts

HERE = Path(__file__).resolve().parent
VOICE = "fr-FR-DeniseNeural"


async def main() -> None:
    items = json.loads((HERE / "narration.json").read_text(encoding="utf-8"))
    out = HERE / "mp3"
    out.mkdir(exist_ok=True)
    for key, text in items:
        target = out / f"{key}.mp3"
        if target.exists() and target.stat().st_size > 1000:
            continue
        for attempt in range(3):
            try:
                await edge_tts.Communicate(text, VOICE, rate="+0%").save(str(target))
                print("ok", key)
                break
            except Exception as exc:  # noqa: BLE001
                print("nouvel essai", key, exc)
                await asyncio.sleep(2)
    print("Terminé :", len(list(out.glob("*.mp3"))), "fichiers dans", out)


asyncio.run(main())
