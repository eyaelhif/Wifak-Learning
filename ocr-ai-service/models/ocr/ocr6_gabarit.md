# OCR 6 : gabarit répété, puces et logos sur les pages scannées — avant / après

*2 novembre 2026 · réglage `ocr_template_mask` (True par défaut ; False = comportement précédent) · code : `app/services/ocr/template_mask.py`*

## Problème observé

« Design sans titre.pdf » : diaporama exporté en images (4 pages, aucune couche texte), lu par Tesseract 5.3.4.

- le logo « esprit » et la puce rouge devant le titre sont lus comme des lettres collées au titre : « eSDr 7 D Plan du chapitre », « D> Spring Boot — Avantages… » ;
- les puces « • » sont lues « * », « + », « _ » ou « e », ou bien ignorées. La liste n'est plus reconnue et deux puces sont fusionnées ;
- en conséquence, la ligne fusionnée « Spring Boot - Définition et Avantages. + Maven - Definition et Cycle de Build. » contient le mot « Definition » et devient un encadré « Définition » ;
- la rangée de logos en bas de la couverture produit du texte parasite : « Avy » », « mye . 2 Délivrée par la », « EUR-ACE* », « css gene ; Cdio ».

## Ce qui a changé (pages scannées uniquement : les PDF numériques ne passent pas par ce code)

1. **Gabarit effacé avant l'OCR.**
   - **Ce qui est effacé :** un élément dessiné qui revient presque identique (corrélation ≥ 0,85, décalage toléré de 3 %) sur au moins la moitié des pages scannées, et au moins 3 pages. Il doit en plus être, soit entièrement dans un coin du haut ou du bas, soit petit et collé au bord.
   - **Ce qui n'est jamais effacé :**
     - un élément qui a, sur la même ligne, un voisin de même hauteur (mot d'un titre) ;
     - le centre de la page.
   - **Exception :** un tracé coloré unique devant le titre (triangle) est traité comme un décor.
2. **Puces vues dans l'image.**
   - **Puce à gauche de la ligne :** un seul petit point plein et rond, juste à gauche du début d'une ligne, donne « • ».
   - **Puce lue comme une lettre :** une ligne qui commence par « e », « o » ou « ° » devant une majuscule est corrigée si l'image montre un point rond à cet endroit.
   - **« * », « + » ou « _ » :** ces caractères suivis d'une majuscule sont rétablis en « • ».
3. **Rangée de logos en bas de page écartée.** Elle est écartée si la bande du bas (15 %) contient au moins 3 blocs séparés et si la confiance moyenne y est inférieure à 85. Une ligne seule en bas de page reste.

## Résultats (mêmes fichiers, même Tesseract, avant / après)

| Document | Avant | Après |
|---|---|---|
| Design sans titre.pdf, titre p. 2 | « eSDr 7 D Plan du chapitre » | « Plan du chapitre » |
| Design sans titre.pdf, titre p. 4 | « D> Spring Boot — Avantages… » (+ ligne « > », « Se former autrement ») | « Spring Boot — Avantages (Gestion des configurations) » |
| Design sans titre.pdf, plan p. 2 | 1 puce reconnue sur 8, 1 faux encadré « Définition » | 8 puces sur 8, aucun faux encadré |
| Design sans titre.pdf, p. 3 | 3 puces sur 3 | 3 puces sur 3 (inchangé) |
| Design sans titre.pdf, couverture | 4 lignes parasites (logos partenaires) | 0 |
| Scan synthétique sans gabarit (5 pages, titres « Chapitre N : … » répétés) | puces lues « e », listes fusionnées | **titres et texte identiques à l'avant** ; puces reconnues |
| Diaporama synthétique « ACME » (logo-sigle collé au titre, 6 pages) | logo collé au titre | **inchangé** : le logo reste (indiscernable d'un mot du titre, la règle s'abstient), aucun titre perdu ; puces reconnues |

Réglage désactivé (`OCR_TEMPLATE_MASK=false`) : sortie **identique** à l'ancienne version sur Design sans titre.pdf.

## Tests

`tests/test_ocr_template.py` contient 9 tests :
- pas d'effet sous 3 pages ;
- logo de coin trouvé sans toucher au titre ni au contenu ;
- mots de titre répétés jamais effacés ;
- réglage désactivé ;
- puce ronde ;
- absence de puce ;
- puce lue « e » ;
- rangée de logos ;
- ligne seule en bas de page.

Avec les 37 tests OCR existants, 46 tests passent.

## Limites (à dire honnêtement)

- La mesure porte sur **1 vrai document** et 2 documents synthétiques. Il faut relancer `run_ocr_eval.bat` et la comparaison des 92 pages scannées (`/dev/ocr_compare`) sur le PC avant de conclure à un gain général.
- Un logo-sigle de même hauteur que le titre et collé à lui n'est pas retiré (choix volontaire : ne jamais risquer d'effacer un titre).
- Le pied de page répété reste traité par le retrait des en-têtes / pieds de page existant.
- Les cours déjà importés ne changent pas tant qu'ils ne sont pas ré-analysés.
- Le type « definition » produit par `structure_analyzer.py` est inchangé : c'est une variable du modèle d'importance du quiz. Seul l'affichage du front-office ne transforme plus ces lignes en encadré rouge.
