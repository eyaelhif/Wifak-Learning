# Optimisation du RAG LlamaIndex du chatbot

14 cours. Questions dans le cours : auto 279, manuel 61, paraphrase 15, paraphrase_test 15 ; hors cours : 192. Mesure principale : MRR (1 = bonne page toujours en premier). Score de sélection = moyenne des MRR des jeux auto, manuel et paraphrase ; `paraphrase_test` (une paraphrase sur deux) n'est jamais utilisé pour choisir : c'est la mesure honnête sur des formulations nouvelles.

## A. Modèle d'embeddings (découpage « section »)

| Modèle | Taille | Langues | Texte max | Index (chunks / temps / disque) | Dense : score | Hybride RRF : score | paraphrase_test MRR (dense / hybride) |
|---|---|---|---|---|---|---|---|
| all-minilm | ≈ 45 Mo | anglais | 256 tokens | 489 / 52.4 s / 3.1 Mo | 0.689 | 0.810 | 0.692 / 0.689 |
| nomic-embed-text | ≈ 270 Mo | surtout anglais | 2 048 tokens | 489 / 55.4 s / 5.7 Mo | 0.747 | 0.812 | 0.761 / 0.636 |
| paraphrase-multilingual | ≈ 560 Mo | 50+ dont fr/en | 128 tokens (texte plus long tronqué) | 489 / 60.8 s / 5.7 Mo | 0.739 | 0.824 | 0.738 / 0.658 |

Lexicale seule (référence) : score 0.864. **Modèle retenu : `paraphrase-multilingual`** (meilleur score hybride ; à moins de 0,01, le plus léger).

## B. Découpage (chunks) × méthode de recherche — modèle `paraphrase-multilingual`

| Découpage | Chunks | Méthode | Score | auto MRR | manuel MRR | paraphrase MRR | paraphrase_test MRR | hit@1 (moy.) |
|---|---|---|---|---|---|---|---|---|
| section | 489 | dense | 0.739 | 0.590 | 0.828 | 0.800 | 0.738 | 62% |
| section | 489 | hybride_rrf | 0.824 | 0.781 | 0.856 | 0.833 | 0.658 | 72% |
| section | 489 | hybride_score α=0.3 | 0.878 | 0.944 | 0.857 | 0.833 | 0.573 | 80% |
| section | 489 | hybride_score α=0.5 | 0.898 | 0.918 | 0.859 | 0.917 | 0.699 | 83% |
| section | 489 | hybride_score α=0.7 | 0.841 | 0.796 | 0.853 | 0.872 | 0.766 | 75% |
| mots_40 | 769 | dense | 0.747 | 0.654 | 0.810 | 0.778 | 0.743 | 63% |
| mots_40 | 769 | hybride_rrf | 0.839 | 0.831 | 0.855 | 0.830 | 0.653 | 74% |
| mots_40 | 769 | hybride_score α=0.3 | 0.894 | 0.948 | 0.850 | 0.883 | 0.567 | 82% |
| mots_40 | 769 | hybride_score α=0.5 | 0.883 | 0.926 | 0.857 | 0.867 | 0.657 | 81% |
| mots_40 | 769 | hybride_score α=0.7 | 0.859 | 0.844 | 0.855 | 0.878 | 0.758 | 77% |
| mots_80 | 528 | dense | 0.760 | 0.618 | 0.829 | 0.833 | 0.738 | 65% |
| mots_80 | 528 | hybride_rrf | 0.831 | 0.803 | 0.856 | 0.833 | 0.649 | 73% |
| mots_80 | 528 | hybride_score α=0.3 | 0.879 | 0.947 | 0.857 | 0.833 | 0.573 | 80% |
| mots_80 | 528 | hybride_score α=0.5 | 0.889 | 0.923 | 0.859 | 0.883 | 0.688 | 81% |
| mots_80 | 528 | hybride_score α=0.7 | 0.844 | 0.805 | 0.853 | 0.872 | 0.766 | 75% |
| phrase_fenetre | 1720 | dense | 0.734 | 0.653 | 0.788 | 0.761 | 0.772 | 60% |
| phrase_fenetre | 1720 | hybride_rrf | 0.815 | 0.816 | 0.833 | 0.797 | 0.651 | 70% |
| phrase_fenetre | 1720 | hybride_score α=0.3 | 0.869 | 0.947 | 0.858 | 0.802 | 0.566 | 78% |
| phrase_fenetre | 1720 | hybride_score α=0.5 | 0.869 | 0.916 | 0.856 | 0.836 | 0.653 | 78% |
| phrase_fenetre | 1720 | hybride_score α=0.7 | 0.815 | 0.817 | 0.844 | 0.783 | 0.686 | 69% |
| page | 454 | dense | 0.745 | 0.574 | 0.828 | 0.833 | 0.738 | 64% |
| page | 454 | hybride_rrf | 0.820 | 0.771 | 0.855 | 0.833 | 0.647 | 72% |
| page | 454 | hybride_score α=0.3 | 0.878 | 0.945 | 0.857 | 0.833 | 0.573 | 80% |
| page | 454 | hybride_score α=0.5 | 0.897 | 0.914 | 0.859 | 0.917 | 0.699 | 83% |
| page | 454 | hybride_score α=0.7 | 0.837 | 0.785 | 0.855 | 0.872 | 0.756 | 75% |
| — | — | lexicale (référence) | 0.864 | 0.954 | 0.825 | 0.812 | 0.548 | |

**Retenu : section · hybride_score α=0.5** (score 0.898 contre 0.864 pour la recherche lexicale seule ; à moins de 0,01 du meilleur, le découpage puis la méthode les plus simples).

## C. Nombre de passages donnés au modèle de langage (top_k)

| k | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| rappel@k (moy. des jeux) | 83% | 94% | 95% | 98% | 99% | 100% | 100% | 100% |

**top_k = 4** : le plus petit k (entre 2 et 6) qui retrouve au moins 95 % de ce que retrouvent 8 passages (98% contre 100%).

## D. Garde hors cours

| Règle | Répond (dans le cours, moy. des jeux) | Refuse (hors cours) | Exactitude équilibrée |
|---|---|---|---|
| lexicale seule | 74% | 96% | 0.852 |
| lexicale OU cosinus ≥ 0.4 | 100% | 74% | 0.872 |
| lexicale OU cosinus ≥ 0.45 | 100% | 86% | 0.929 |
| lexicale OU cosinus ≥ 0.5 | 100% | 91% | 0.955 |
| lexicale OU cosinus ≥ 0.55 | 95% | 94% | 0.943 |
| lexicale OU cosinus ≥ 0.6 | 95% | 95% | 0.948 |
| lexicale OU cosinus ≥ 0.65 | 88% | 96% | 0.920 |
| lexicale OU cosinus ≥ 0.7 | 77% | 96% | 0.864 |
| lexicale OU cosinus ≥ 0.75 | 75% | 96% | 0.855 |
| lexicale OU cosinus ≥ 0.8 | 75% | 96% | 0.855 |
| lexicale OU cosinus ≥ 0.85 | 74% | 96% | 0.852 |
| lexicale OU cosinus ≥ 0.9 | 74% | 96% | 0.852 |
| lexicale OU cosinus ≥ 0.95 | 74% | 96% | 0.852 |

**Retenu : lexicale OU cosinus ≥ 0.6** (à moins de 0,01 de la meilleure, la règle la plus prudente). Sur `paraphrase_test` (jamais utilisé pour choisir), le chatbot répond à 67% des questions (garde lexicale seule : 27%).

## Réglage enregistré (`models/rag/rag_config.json`)

```json
{
 "embed_model": "paraphrase-multilingual",
 "chunking": "section",
 "method": "hybride_score",
 "alpha": 0.5,
 "top_k": 4,
 "dense_gate": 0.6,
 "source": "optimize_rag 2026-10-02 20:33",
 "scores": {
  "retenu": 0.8981,
  "lexical": 0.8635
 }
}
```

![optimisation](rag_optimisation.png)
