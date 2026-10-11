# Optimisation du RAG LlamaIndex du chatbot

14 cours. Questions dans le cours : auto 279, manuel 61, paraphrase 15, paraphrase_test 15 ; hors cours : 192. Mesure principale : MRR (1 = bonne page toujours en premier). Score de sélection = moyenne des MRR des jeux auto, manuel et paraphrase ; `paraphrase_test` (une paraphrase sur deux) n'est jamais utilisé pour choisir : c'est la mesure honnête sur des formulations nouvelles.

## A. Modèle d'embeddings (découpage « section »)

| Modèle | Taille | Langues | Texte max | Index (chunks / temps / disque) | Dense : score | Hybride RRF : score | paraphrase_test MRR (dense / hybride) |
|---|---|---|---|---|---|---|---|
| all-minilm | ≈ 45 Mo | anglais | 256 tokens | 489 / 1.2 s / 3.1 Mo | 0.688 | 0.811 | 0.743 / 0.697 |
| nomic-embed-text | ≈ 270 Mo | surtout anglais | 2 048 tokens | 489 / 1.9 s / 5.7 Mo | 0.746 | 0.818 | 0.806 / 0.637 |
| paraphrase-multilingual | ≈ 560 Mo | 50+ dont fr/en | 128 tokens (texte plus long tronqué) | 489 / 1.9 s / 5.7 Mo | 0.753 | 0.828 | 0.774 / 0.662 |

Lexicale seule (référence) : score 0.870. **Modèle retenu : `paraphrase-multilingual`** (meilleur score hybride ; à moins de 0,01, le plus léger).

## B. Découpage (chunks) × méthode de recherche — modèle `paraphrase-multilingual`

| Découpage | Chunks | Méthode | Score | auto MRR | manuel MRR | paraphrase MRR | paraphrase_test MRR | hit@1 (moy.) |
|---|---|---|---|---|---|---|---|---|
| section | 489 | dense | 0.753 | 0.594 | 0.831 | 0.833 | 0.774 | 64% |
| section | 489 | hybride_rrf | 0.828 | 0.772 | 0.867 | 0.844 | 0.662 | 72% |
| section | 489 | hybride_score α=0.3 | 0.883 | 0.943 | 0.867 | 0.839 | 0.587 | 81% |
| section | 489 | hybride_score α=0.5 | 0.902 | 0.915 | 0.869 | 0.922 | 0.720 | 83% |
| section | 489 | hybride_score α=0.7 | 0.847 | 0.795 | 0.863 | 0.883 | 0.778 | 76% |
| section | 489 | hybride_adaptatif α=0.3 | 0.918 | 0.938 | 0.867 | 0.950 | 0.830 | 87% |
| section | 489 | hybride_adaptatif α=0.5 | 0.916 | 0.912 | 0.869 | 0.967 | 0.863 | 86% |
| section | 489 | hybride_adaptatif α=0.7 | 0.858 | 0.793 | 0.863 | 0.917 | 0.819 | 78% |
| mots_40 | 769 | dense | 0.749 | 0.647 | 0.821 | 0.778 | 0.754 | 63% |
| mots_40 | 769 | hybride_rrf | 0.835 | 0.813 | 0.858 | 0.836 | 0.656 | 73% |
| mots_40 | 769 | hybride_score α=0.3 | 0.899 | 0.948 | 0.861 | 0.889 | 0.586 | 82% |
| mots_40 | 769 | hybride_score α=0.5 | 0.887 | 0.921 | 0.868 | 0.872 | 0.681 | 82% |
| mots_40 | 769 | hybride_score α=0.7 | 0.868 | 0.827 | 0.866 | 0.911 | 0.765 | 79% |
| mots_40 | 769 | hybride_adaptatif α=0.3 | 0.913 | 0.945 | 0.861 | 0.933 | 0.798 | 85% |
| mots_40 | 769 | hybride_adaptatif α=0.5 | 0.890 | 0.919 | 0.868 | 0.883 | 0.798 | 82% |
| mots_40 | 769 | hybride_adaptatif α=0.7 | 0.857 | 0.827 | 0.866 | 0.878 | 0.787 | 77% |
| mots_80 | 528 | dense | 0.760 | 0.614 | 0.834 | 0.833 | 0.774 | 65% |
| mots_80 | 528 | hybride_rrf | 0.832 | 0.784 | 0.867 | 0.844 | 0.654 | 72% |
| mots_80 | 528 | hybride_score α=0.3 | 0.884 | 0.947 | 0.867 | 0.839 | 0.587 | 81% |
| mots_80 | 528 | hybride_score α=0.5 | 0.891 | 0.914 | 0.869 | 0.889 | 0.708 | 81% |
| mots_80 | 528 | hybride_score α=0.7 | 0.846 | 0.791 | 0.863 | 0.883 | 0.778 | 76% |
| mots_80 | 528 | hybride_adaptatif α=0.3 | 0.920 | 0.942 | 0.867 | 0.950 | 0.830 | 87% |
| mots_80 | 528 | hybride_adaptatif α=0.5 | 0.905 | 0.911 | 0.869 | 0.933 | 0.863 | 83% |
| mots_80 | 528 | hybride_adaptatif α=0.7 | 0.856 | 0.788 | 0.863 | 0.917 | 0.819 | 78% |
| phrase_fenetre | 1720 | dense | 0.755 | 0.671 | 0.823 | 0.772 | 0.778 | 62% |
| phrase_fenetre | 1720 | hybride_rrf | 0.829 | 0.831 | 0.854 | 0.800 | 0.652 | 72% |
| phrase_fenetre | 1720 | hybride_score α=0.3 | 0.874 | 0.950 | 0.867 | 0.806 | 0.581 | 79% |
| phrase_fenetre | 1720 | hybride_score α=0.5 | 0.879 | 0.925 | 0.873 | 0.839 | 0.673 | 80% |
| phrase_fenetre | 1720 | hybride_score α=0.7 | 0.826 | 0.827 | 0.861 | 0.789 | 0.722 | 70% |
| phrase_fenetre | 1720 | hybride_adaptatif α=0.3 | 0.897 | 0.947 | 0.867 | 0.878 | 0.789 | 83% |
| phrase_fenetre | 1720 | hybride_adaptatif α=0.5 | 0.880 | 0.922 | 0.873 | 0.844 | 0.789 | 80% |
| phrase_fenetre | 1720 | hybride_adaptatif α=0.7 | 0.825 | 0.826 | 0.861 | 0.789 | 0.778 | 70% |
| page | 454 | dense | 0.759 | 0.579 | 0.830 | 0.867 | 0.774 | 66% |
| page | 454 | hybride_rrf | 0.826 | 0.767 | 0.866 | 0.844 | 0.651 | 72% |
| page | 454 | hybride_score α=0.3 | 0.883 | 0.945 | 0.867 | 0.839 | 0.587 | 81% |
| page | 454 | hybride_score α=0.5 | 0.902 | 0.915 | 0.869 | 0.922 | 0.720 | 84% |
| page | 454 | hybride_score α=0.7 | 0.843 | 0.782 | 0.865 | 0.883 | 0.769 | 75% |
| page | 454 | hybride_adaptatif α=0.3 | 0.919 | 0.939 | 0.867 | 0.950 | 0.830 | 87% |
| page | 454 | hybride_adaptatif α=0.5 | 0.916 | 0.912 | 0.869 | 0.967 | 0.863 | 86% |
| page | 454 | hybride_adaptatif α=0.7 | 0.854 | 0.780 | 0.865 | 0.917 | 0.808 | 78% |
| — | — | lexicale (référence) | 0.870 | 0.957 | 0.836 | 0.817 | 0.548 | |

**Retenu : section · hybride_adaptatif α=0.3** (score 0.918 contre 0.870 pour la recherche lexicale seule ; à moins de 0,01 du meilleur, le découpage puis la méthode les plus simples).

## C. Nombre de passages donnés au modèle de langage (top_k)

| k | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| rappel@k (moy. des jeux) | 87% | 93% | 96% | 98% | 98% | 100% | 100% | 100% |

**top_k = 3** : le plus petit k (entre 2 et 6) qui retrouve au moins 95 % de ce que retrouvent 8 passages (96% contre 100%).

## D. Garde hors cours

| Règle | Répond (dans le cours, moy. des jeux) | Refuse (hors cours) | Exactitude équilibrée |
|---|---|---|---|
| lexicale seule | 74% | 98% | 0.860 |
| lexicale OU cosinus ≥ 0.4 | 100% | 72% | 0.861 |
| lexicale OU cosinus ≥ 0.45 | 100% | 85% | 0.924 |
| lexicale OU cosinus ≥ 0.5 | 100% | 91% | 0.954 |
| lexicale OU cosinus ≥ 0.55 | 95% | 95% | 0.950 |
| lexicale OU cosinus ≥ 0.6 | 95% | 97% | 0.958 |
| lexicale OU cosinus ≥ 0.65 | 88% | 97% | 0.924 |
| lexicale OU cosinus ≥ 0.7 | 77% | 97% | 0.869 |
| lexicale OU cosinus ≥ 0.75 | 75% | 98% | 0.863 |
| lexicale OU cosinus ≥ 0.8 | 75% | 98% | 0.863 |
| lexicale OU cosinus ≥ 0.85 | 74% | 98% | 0.860 |
| lexicale OU cosinus ≥ 0.9 | 74% | 98% | 0.860 |
| lexicale OU cosinus ≥ 0.95 | 74% | 98% | 0.860 |

**Retenu : lexicale OU cosinus ≥ 0.6** (à moins de 0,01 de la meilleure, la règle la plus prudente). Sur `paraphrase_test` (jamais utilisé pour choisir), le chatbot répond à 67% des questions (garde lexicale seule : 27%).

## Réglage enregistré (`models/rag/rag_config.json`)

```json
{
 "embed_model": "paraphrase-multilingual",
 "chunking": "section",
 "method": "hybride_adaptatif",
 "alpha": 0.3,
 "top_k": 3,
 "dense_gate": 0.6,
 "source": "optimize_rag 2026-10-03 00:46",
 "scores": {
  "retenu": 0.9182,
  "lexical": 0.8697
 }
}
```

![optimisation](rag_optimisation.png)
