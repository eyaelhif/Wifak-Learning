# Optimisation du RAG LlamaIndex du chatbot

14 cours. Questions dans le cours : auto 279, manuel 61, paraphrase 15, paraphrase_test 15 ; hors cours : 192. Mesure principale : MRR (1 = bonne page toujours en premier). Score de sélection = moyenne des MRR des jeux auto, manuel et paraphrase ; `paraphrase_test` (une paraphrase sur deux) n'est jamais utilisé pour choisir : c'est la mesure honnête sur des formulations nouvelles.

## A. Modèle d'embeddings (découpage « section »)

| Modèle | Taille | Langues | Texte max | Index (chunks / temps / disque) | Dense : score | Hybride RRF : score | paraphrase_test MRR (dense / hybride) |
|---|---|---|---|---|---|---|---|
| all-minilm | ≈ 45 Mo | anglais | 256 tokens | 489 / 1.1 s / 3.1 Mo | 0.662 | 0.779 | 0.743 / 0.697 |
| nomic-embed-text | ≈ 270 Mo | surtout anglais | 2 048 tokens | 489 / 2.3 s / 5.7 Mo | 0.714 | 0.777 | 0.806 / 0.637 |
| paraphrase-multilingual | ≈ 560 Mo | 50+ dont fr/en | 128 tokens (texte plus long tronqué) | 489 / 2.3 s / 5.7 Mo | 0.723 | 0.799 | 0.777 / 0.662 |

Lexicale seule (référence) : score 0.832. **Modèle retenu : `paraphrase-multilingual`** (meilleur score hybride ; à moins de 0,01, le plus léger).

## B. Découpage (chunks) × méthode de recherche — modèle `paraphrase-multilingual`

| Découpage | Chunks | Méthode | Score | auto MRR | manuel MRR | paraphrase MRR | paraphrase_test MRR | hit@1 (moy.) |
|---|---|---|---|---|---|---|---|---|
| section | 489 | dense | 0.723 | 0.570 | 0.831 | 0.767 | 0.777 | 61% |
| section | 489 | hybride_rrf | 0.799 | 0.751 | 0.867 | 0.778 | 0.662 | 69% |
| section | 489 | hybride_score α=0.3 | 0.847 | 0.903 | 0.867 | 0.772 | 0.587 | 77% |
| section | 489 | hybride_score α=0.5 | 0.868 | 0.881 | 0.869 | 0.856 | 0.720 | 80% |
| section | 489 | hybride_score α=0.7 | 0.814 | 0.763 | 0.863 | 0.817 | 0.778 | 72% |
| section | 489 | hybride_adaptatif α=0.3 | 0.884 | 0.901 | 0.867 | 0.883 | 0.830 | 84% |
| section | 489 | hybride_adaptatif α=0.5 | 0.882 | 0.878 | 0.869 | 0.900 | 0.863 | 82% |
| section | 489 | hybride_adaptatif α=0.7 | 0.825 | 0.761 | 0.863 | 0.850 | 0.819 | 74% |
| mots_40 | 769 | dense | 0.721 | 0.631 | 0.821 | 0.711 | 0.754 | 60% |
| mots_40 | 769 | hybride_rrf | 0.808 | 0.799 | 0.858 | 0.769 | 0.656 | 71% |
| mots_40 | 769 | hybride_score α=0.3 | 0.863 | 0.905 | 0.861 | 0.822 | 0.586 | 79% |
| mots_40 | 769 | hybride_score α=0.5 | 0.853 | 0.887 | 0.868 | 0.806 | 0.681 | 78% |
| mots_40 | 769 | hybride_score α=0.7 | 0.842 | 0.815 | 0.866 | 0.844 | 0.765 | 77% |
| mots_40 | 769 | hybride_adaptatif α=0.3 | 0.877 | 0.903 | 0.861 | 0.867 | 0.798 | 81% |
| mots_40 | 769 | hybride_adaptatif α=0.5 | 0.856 | 0.885 | 0.868 | 0.817 | 0.798 | 78% |
| mots_40 | 769 | hybride_adaptatif α=0.7 | 0.830 | 0.813 | 0.866 | 0.811 | 0.787 | 75% |
| mots_80 | 528 | dense | 0.733 | 0.598 | 0.834 | 0.767 | 0.777 | 62% |
| mots_80 | 528 | hybride_rrf | 0.805 | 0.771 | 0.867 | 0.778 | 0.654 | 70% |
| mots_80 | 528 | hybride_score α=0.3 | 0.848 | 0.906 | 0.867 | 0.772 | 0.587 | 77% |
| mots_80 | 528 | hybride_score α=0.5 | 0.859 | 0.885 | 0.869 | 0.822 | 0.708 | 78% |
| mots_80 | 528 | hybride_score α=0.7 | 0.818 | 0.774 | 0.863 | 0.817 | 0.778 | 73% |
| mots_80 | 528 | hybride_adaptatif α=0.3 | 0.885 | 0.904 | 0.867 | 0.883 | 0.830 | 84% |
| mots_80 | 528 | hybride_adaptatif α=0.5 | 0.873 | 0.883 | 0.869 | 0.867 | 0.863 | 80% |
| mots_80 | 528 | hybride_adaptatif α=0.7 | 0.828 | 0.772 | 0.863 | 0.850 | 0.819 | 75% |
| phrase_fenetre | 1720 | dense | 0.723 | 0.632 | 0.831 | 0.706 | 0.778 | 59% |
| phrase_fenetre | 1720 | hybride_rrf | 0.795 | 0.788 | 0.863 | 0.733 | 0.652 | 69% |
| phrase_fenetre | 1720 | hybride_score α=0.3 | 0.837 | 0.906 | 0.867 | 0.739 | 0.581 | 75% |
| phrase_fenetre | 1720 | hybride_score α=0.5 | 0.843 | 0.883 | 0.873 | 0.772 | 0.673 | 76% |
| phrase_fenetre | 1720 | hybride_score α=0.7 | 0.793 | 0.796 | 0.861 | 0.722 | 0.722 | 67% |
| phrase_fenetre | 1720 | hybride_adaptatif α=0.3 | 0.860 | 0.903 | 0.867 | 0.811 | 0.789 | 79% |
| phrase_fenetre | 1720 | hybride_adaptatif α=0.5 | 0.843 | 0.879 | 0.873 | 0.778 | 0.789 | 76% |
| phrase_fenetre | 1720 | hybride_adaptatif α=0.7 | 0.792 | 0.792 | 0.861 | 0.722 | 0.778 | 67% |
| page | 454 | dense | 0.727 | 0.552 | 0.830 | 0.800 | 0.777 | 63% |
| page | 454 | hybride_rrf | 0.794 | 0.740 | 0.866 | 0.778 | 0.651 | 69% |
| page | 454 | hybride_score α=0.3 | 0.848 | 0.904 | 0.867 | 0.772 | 0.587 | 77% |
| page | 454 | hybride_score α=0.5 | 0.867 | 0.877 | 0.869 | 0.856 | 0.720 | 80% |
| page | 454 | hybride_score α=0.7 | 0.811 | 0.752 | 0.865 | 0.817 | 0.771 | 72% |
| page | 454 | hybride_adaptatif α=0.3 | 0.884 | 0.902 | 0.867 | 0.883 | 0.830 | 84% |
| page | 454 | hybride_adaptatif α=0.5 | 0.881 | 0.874 | 0.869 | 0.900 | 0.863 | 82% |
| page | 454 | hybride_adaptatif α=0.7 | 0.822 | 0.751 | 0.865 | 0.850 | 0.810 | 74% |
| — | — | lexicale (référence) | 0.832 | 0.911 | 0.836 | 0.750 | 0.548 | |

**Retenu : section · hybride_adaptatif α=0.3** (score 0.884 contre 0.832 pour la recherche lexicale seule ; à moins de 0,01 du meilleur, le découpage puis la méthode les plus simples).

## C. Nombre de passages donnés au modèle de langage (top_k)

| k | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| rappel@k (moy. des jeux) | 84% | 90% | 92% | 94% | 94% | 96% | 96% | 96% |

**top_k = 3** : le plus petit k (entre 2 et 6) qui retrouve au moins 95 % de ce que retrouvent 8 passages (92% contre 96%).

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
 "method": "hybride_adaptatif",
 "alpha": 0.3,
 "top_k": 3,
 "dense_gate": 0.6,
 "source": "optimize_rag 2026-10-02 22:47",
 "scores": {
  "retenu": 0.8836,
  "lexical": 0.8323
 }
}
```

![optimisation](rag_optimisation.png)
