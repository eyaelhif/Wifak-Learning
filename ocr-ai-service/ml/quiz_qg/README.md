# Voie B — Génération de questions (QG) par un modèle DL fine-tuné (français)

Ce dossier implémente la **voie B** du plan `QUIZ_ML_ROADMAP.md` : entraîner un
modèle seq2seq (mT5 ou Barthez) à générer des questions à partir d'un passage de
cours et d'une réponse (approche *answer-aware*, réponse surlignée `<hl>`).

Il s'exécute sur ta **machine GPU** (l'entraînement ne tourne pas dans le cloud).

## 0. Environnement

```bash
python -m venv .venv-qg
.venv-qg\Scripts\activate            # Windows
pip install torch --index-url https://download.pytorch.org/whl/cu121   # adapte à ta CUDA
pip install -r requirements.txt
```

Vérifie le GPU : `python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"`

## 1. Préparer les données (SQuAD-FR -> answer-aware QG)

```bash
python prepare_data.py --datasets piaf --out_dir data_qg
# plusieurs sources :
python prepare_data.py --datasets piaf,squad_fr --out_dir data_qg
# FQuAD en local (format SQuAD JSON, non téléchargeable librement) :
python prepare_data.py --datasets piaf --local_squad_json fquad_train.json --out_dir data_qg
```

Produit `data_qg/train.jsonl` et `data_qg/validation.jsonl`
(`{input_text, target_text}`).

## 2. Entraîner (fine-tuning)

Barthez (léger, français natif — bon défaut) :
```bash
python train_qg.py --model moussaKam/barthez --data_dir data_qg \
  --output_dir models/qg-barthez-fr --epochs 4 --train_bs 8 --grad_accum 4 --lr 3e-4 --fp16
```

mT5-base (multilingue, plus lourd) :
```bash
python train_qg.py --model google/mt5-base --data_dir data_qg \
  --output_dir models/qg-mt5-fr --epochs 3 --train_bs 4 --grad_accum 8 --lr 1e-3 --bf16
```

Smoke test rapide (quelques centaines d'exemples) avant le vrai run :
```bash
python train_qg.py --model moussaKam/barthez --data_dir data_qg \
  --output_dir models/_smoke --epochs 1 --train_bs 4 --max_train_samples 300 --fp16
```

Repères VRAM : Barthez tient sur ~6-8 Go ; mT5-base sur ~12-16 Go (baisse
`--train_bs`, augmente `--grad_accum` si besoin ; `--fp16` sur GPU récent, sinon
`--bf16` sur Ampere+).

## 3. Évaluer

```bash
python evaluate_qg.py --model_dir models/qg-barthez-fr --data_dir data_qg
# + answerability round-trip (métrique aval, la plus parlante) :
python evaluate_qg.py --model_dir models/qg-barthez-fr --data_dir data_qg \
  --answerability --qa_model etalab-ia/camembert-base-squadFR-fquad-piaf
```

Reporte dans ton mémoire : BLEU-4, ROUGE-L, et surtout le **taux
d'answerability** (un modèle QA retrouve la réponse à partir de la question
générée) — c'est la preuve que les questions sont ancrées dans le cours.

## 4. Inférence (démo)

```bash
python qg_infer.py --model_dir models/qg-barthez-fr \
  --context "Docker propose deux éditions : la Community Edition pour les particuliers et l'Enterprise Edition pour les grandes organisations." \
  --answer "Community Edition"
```

## 5. Brancher dans le service quiz (voie B → app)

Dans `ocr-ai-service`, la génération v2 utilisera `QGModel` ainsi :

```python
from ml.quiz_qg.qg_infer import QGModel, select_answers

qg = QGModel(settings.qg_model_dir)     # chargé une fois
for passage in passages_du_chapitre:    # cf. RAG (phase 1 du plan)
    for answer in select_answers(passage, top_k=2):   # ou mots-clés du pipeline
        question = qg.generate_question(passage, answer)
        # -> puis distracteurs (embeddings) + validation (QA round-trip, NLI)
        #    cf. QUIZ_ML_ROADMAP.md, étages [4] et [5]
```

Ce module ne couvre que **la génération** (voie B). Les distracteurs plausibles
et la couche de validation (answerability, NLI, dédup, difficulté) sont les
étages [4] et [5] du plan — à ajouter ensuite pour le QCM complet.

## Fichiers

- `prepare_data.py` — SQuAD-FR → exemples answer-aware QG.
- `train_qg.py` — fine-tuning seq2seq (mT5 / Barthez).
- `qg_infer.py` — `QGModel` (génération) + `select_answers` (réponses candidates).
- `evaluate_qg.py` — BLEU / ROUGE + answerability round-trip.
- `requirements.txt` — dépendances (hors PyTorch, à installer selon ta CUDA).

## Notes / limites

- Les identifiants de datasets du Hub (`piaf`, `squad_fr`) peuvent varier ; PIAF
  est le plus simple. FQuAD passe par `--local_squad_json`.
- La sélection de réponses à l'inférence (`select_answers`) est un point de
  départ ; à remplacer par l'extraction de mots-clés du pipeline pour la prod.
- Reproductibilité (attendu PFE) : seeds fixés (`--seed`), versionne le modèle
  produit et les jeux de données.
