# -*- coding: utf-8 -*-
"""Engagement des apprenants : data science sur les traces de navigation.

Chaîne complète (voir engagement-data-science.html) :

    événements (table learning_events, ou simulation)
      -> sessions.py   : visites de diapositives (durée, hors page, inactivité, retour)
      -> features.py   : variables par diapositive et par séance
      -> profiles.py   : profils d'apprenants (K-means)            [non supervisé]
      -> attention.py  : attentif / distrait diapositive par diapositive (HMM, hmm.py)
      -> train_engagement.py : entraîne tout, écrit le rapport et les résultats lus par l'API

    python -m app.engagement.train_engagement --source simulation
    python -m app.engagement.train_engagement --source mysql
"""
