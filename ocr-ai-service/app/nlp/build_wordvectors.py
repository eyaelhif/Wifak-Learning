# -*- coding: utf-8 -*-
"""Reconstruit models/embeddings/wordvec_{fr,en}.npz à partir des modèles spaCy officiels.

Source (licence MIT) : https://github.com/explosion/spacy-models/releases
  fr_core_news_md-3.8.0-py3-none-any.whl · en_core_web_md-3.8.0-py3-none-any.whl
On lit directement dans l'archive : vocab/vectors (tableau numpy 20 000 × 300), vocab/key2row
(msgpack : empreinte du mot -> ligne) et vocab/strings.json (les mots). L'empreinte d'un mot est
le MurmurHash64A (graine 1) de son UTF-8, comme dans spaCy. spaCy n'est pas nécessaire.

    python -m app.nlp.build_wordvectors fr_core_news_md-3.8.0-py3-none-any.whl en_core_web_md-3.8.0-py3-none-any.whl
"""
from __future__ import annotations

import json
import struct
import sys
import zipfile
from pathlib import Path

import numpy as np

M=0xc6a4a7935bd1e995; R=47; MASK=(1<<64)-1
def mmh64a(data: bytes, seed=1):
    h=(seed ^ (len(data)*M)) & MASK
    n=len(data)//8
    for i in range(n):
        k=struct.unpack_from('<Q',data,i*8)[0]
        k=(k*M)&MASK; k^=k>>R; k=(k*M)&MASK
        h^=k; h=(h*M)&MASK
    rem=data[n*8:]
    if rem:
        for i,b in enumerate(rem): h^=b<<(8*i)
        h=(h*M)&MASK
    h^=h>>R; h=(h*M)&MASK; h^=h>>R
    return h
def read_key2row(b):
    assert b[0]==0xdf; n=struct.unpack('>I',b[1:5])[0]; i=5; out={}
    def rd(i):
        t=b[i]
        if t<=0x7f: return t,i+1
        if t==0xcc: return b[i+1],i+2
        if t==0xcd: return struct.unpack('>H',b[i+1:i+3])[0],i+3
        if t==0xce: return struct.unpack('>I',b[i+1:i+5])[0],i+5
        if t==0xcf: return struct.unpack('>Q',b[i+1:i+9])[0],i+9
        raise ValueError(hex(t))
    for _ in range(n):
        k,i=rd(i); v,i=rd(i); out[k]=v
    return out


def build(wheel: str, out_dir: Path) -> Path:
    import io
    z = zipfile.ZipFile(wheel)
    name = lambda suffix: next(n for n in z.namelist() if n.endswith(suffix))
    vec = np.load(io.BytesIO(z.read(name("vocab/vectors"))))
    k2r = read_key2row(z.read(name("vocab/key2row")))
    strings = json.loads(z.read(name("vocab/strings.json")))
    lang = "fr" if any(n.startswith("fr_core") for n in z.namelist()) else "en"
    words = {}
    for s in strings:
        r = k2r.get(mmh64a(s.encode("utf-8")))
        if r is not None:
            low = s.lower()
            if low not in words or s == low:
                words[low] = r
    ws = sorted(words)
    out = out_dir / f"wordvec_{lang}.npz"
    np.savez_compressed(out, vectors=vec.astype(np.float16), words=np.array("\n".join(ws)),
                        rows=np.array([words[w] for w in ws], dtype=np.int32))
    print(f"[wordvec] {lang}: {len(ws)} mots, {vec.shape[0]} vecteurs -> {out}")
    return out


if __name__ == "__main__":
    dest = Path(__file__).resolve().parents[2] / "models" / "embeddings"
    dest.mkdir(parents=True, exist_ok=True)
    for w in sys.argv[1:]:
        build(w, dest)
