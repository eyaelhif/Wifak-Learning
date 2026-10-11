# Améliorations du pipeline OCR + IA

Ce document récapitule les problèmes identifiés dans le pipeline existant, leurs
causes racines et les modifications apportées. Aucun fichier n'a été recréé : le
code existant a été corrigé en place.

## Cause racine transversale (la plus importante)

Tous les appels à Ollama (`/api/generate`) n'imposaient **ni `num_ctx` ni
`num_predict`**. Or les valeurs par défaut d'Ollama sont :

- `num_ctx = 2048` → le texte envoyé est **tronqué silencieusement en entrée**.
  Le modèle ne « voyait » que le début du cours → paragraphes et points perdus.
- `num_predict = 128` (~90 mots) → la **sortie est coupée**. C'est la cause
  directe des résumés réduits à 8-10 points et du **JSON de structure tronqué**
  (donc invalide → la page entière retombait en un seul paragraphe → structure
  perdue).

Correction : ajout de `ollama_num_ctx = 8192` et `ollama_num_predict = 4096`
(configurables) et application à **tous** les appels (structure, résumés, quiz,
amélioration OCR).

## Détail par problème

### 1. Précision de l'OCR / erreurs de reconnaissance
- Les PDF de cours sont des diapositives **numériques** : ils contiennent une
  couche texte exacte. Le code rasterisait systématiquement la page puis faisait
  l'OCR, introduisant des erreurs inutiles.
  → Ajout de la **lecture directe de la couche texte native** (PyMuPDF
  `page.get_text`). L'OCR n'est plus qu'un **fallback** pour les pages réellement
  scannées (`prefer_pdf_text_layer`, `min_chars_for_text_layer`).
- Le prétraitement était trop agressif (`fastNlMeansDenoising h=30` +
  `equalizeHist` + seuillage adaptatif) et détruisait le texte fin.
  → Prétraitement **léger** : agrandissement + filtre bilatéral + binarisation
  d'Otsu.
- `--psm 6` (bloc unique) inadapté aux diapositives multi-colonnes.
  → `--psm 3` (segmentation automatique), configurable (`tesseract_psm`).

### 2. Répétitions de phrases
- Les en-têtes / pieds de page (logo texte, copyright, module, n° de page)
  répétés à chaque page se retrouvaient dupliqués dans le texte.
  → `_strip_repeated_headers_footers` : détecte les lignes présentes sur ≥ 40 %
  des pages (bords de page uniquement) et les retire.
- L'amélioration OCR pouvait répéter le contexte du chunk précédent.
  → Déduplication des paragraphes en fin d'assemblage (`_dedupe_paragraphs`).

### 3. Sur-synthèse (30 points restitués en 8-10)
- Voir la cause racine `num_predict`/`num_ctx` ci-dessus.
- Le résumé détaillé faisait **une seule passe** sur un texte tronqué.
  → **Map-reduce** : le cours est découpé en sections, chaque section est résumée
  exhaustivement (aucun point sacrifié), puis les résumés partiels sont fusionnés
  sans suppression de points.

### 4. Structure du document non respectée
- JSON de structure tronqué (num_predict) → parsing en échec → perte des titres,
  listes et tableaux. Corrigé par `num_predict`/`num_ctx`.
- Parsing JSON fragile.
  → `_parse_blocks_json` robuste (tableau pur, objet enveloppant, bruit autour).
- Les points courts (puces < 80 caractères) étaient filtrés et perdus.
  → Conservation des listes/tableaux/définitions et des contenus > 40 caractères.

### 5. Images / schémas / graphiques
- **Cause confirmée des « images sans rapport »** : le logo ESPRIT (image
  208×88 embarquée sur les 31 pages via le même objet PDF) était ré-extrait à
  chaque page. Diagnostic vérifié sur un vrai cours (`pdfimages`).
  → `_compute_template_xrefs` : les images dont le même objet PDF (xref) apparaît
  sur ≥ 40 % des pages (logos, décor, bandeaux de gabarit) sont **ignorées**.
  → Filtres de taille : images sources < 80 px ou au ratio > 6 (filets, puces,
  bandeaux) exclues. Résultat vérifié : seul le vrai contenu est conservé
  (photos, schémas des pages 1, 3, 7, 10, 12, 16…).
- Le recadrage des schémas **vectoriels** est désormais **désactivé par défaut**
  (`extract_vector_diagrams=False`) : sur des diapositives, il capturait surtout
  des décors. Les vrais schémas sont des images raster déjà extraites.
- Association correcte : chaque bloc et chaque chapitre porte désormais les
  images de **sa** page (auparavant, en mode regex, toutes les sections
  recevaient à tort les images de la page 1).
- Ajout de `PyMuPDF` dans `requirements.txt` (utilisé mais non déclaré).

### 6. Titres et sous-titres mal restitués
- Les diapositives n'ont aucune balise de structure : impossible de distinguer
  titre / sous-titre / corps à partir du texte brut.
  → `_page_text_with_headings` déduit les niveaux à partir de la **taille de
  police** (`get_text("dict")`) : une ligne nettement plus grosse que le corps
  devient `# ` (titre), une ligne intermédiaire `## ` (sous-titre). Cela fiabilise
  la détection des sous-titres, aussi bien pour l'IA que pour le fallback regex.

## Reconstruction déterministe du cours (chemin par défaut)

Objectif : pour **tout** PDF, restituer fidèlement titres → sous-titres →
contenu, slide par slide, avec l'image de chaque slide rattachée à sa section,
sans résumé réducteur.

Auparavant, la structure était déduite par le LLM (llama3.2 3B) page par page :
lent, et surtout sujet à la sur-synthèse et à l'hallucination.

Nouveau chemin par défaut (`_build_structure_from_pages`, `use_llm_structure=False`) :
- parcourt les slides dans l'ordre ;
- détecte titres (`# `) et sous-titres (`## `) via la taille de police (ou les
  motifs « Chapitre X », « 1.2 … » pour le texte OCR) ;
- regroupe le contenu sous le bon titre / sous-titre, **sans rien tronquer** ;
- fusionne les slides consécutifs de même titre (« … (suite) ») ;
- rattache les images de chaque slide à la section correspondante ;
- conserve l'ordre exact dans `structured_content` (titre → contenu → image).

Le LLM n'est plus utilisé que pour le **résumé** (en map-reduce, donc complet),
pas pour découper la structure. Résultat : contenu complet et fidèle, images au
bon endroit. L'ancien mode LLM reste activable via `USE_LLM_STRUCTURE=true`.

## Sous-titres incohérents & écriture mathématique

### Sous-titres détectés de façon cohérente
- La taille du corps de texte est désormais calculée sur **tout le document**
  (`_global_body_size`) et non page par page : un même niveau de titre est donc
  reconnu de la même manière sur toutes les slides (avant, un slide avec peu de
  lignes faussait le calcul local).
- Ajout d'un signal de **graisse** : une ligne courte en gras, même de taille
  normale, est traitée comme sous-titre (`## `).

### Formules mathématiques extraites en image
La couche texte et l'OCR restituent très mal les formules. Nouveau traitement :
- `_detect_math_regions` repère les zones mathématiques via les **polices math**
  (Cambria Math, CMMI, Symbol…) et via les **symboles/équations** (∑, ∫, √, ≤,
  exposants, `E = mc²`, etc.), avec des garde-fous pour ne pas confondre de la
  prose contenant une lettre grecque.
- Ces zones sont **recadrées en image** (`_crop_regions`) et rattachées à la
  section du slide, comme les autres images.
- Dans le texte, la formule est remplacée par un repère `[Formule]` (bloc de type
  `formula`) pour marquer sa position sans polluer le contenu avec du charabia.
- Réglable via `EXTRACT_MATH_AS_IMAGE` (activé par défaut).

## Images placées au bon endroit + `=>` + matrices

### Images inline (comme dans le cours)
Chaque page produit désormais un flux d'éléments ordonnés par **position
verticale réelle** (`OcrPage.elements`, `_assemble_elements`) : titres, textes,
images et formules sont triés de haut en bas. La reconstruction place donc
chaque image/formule **exactement là où elle apparaît dans le slide** (blocs
`type="image"` / `type="formula"` insérés au bon rang dans `structured_content`),
et non plus en vrac en fin de section.

### `=>` n'est plus pris pour une équation
La détection du signe `=` exclut maintenant les flèches et opérateurs de code :
`=>`, `->`, `==`, `<=`, `>=`, `!=`, `:=`. Une simple affectation (`config = value`)
ou une flèche de pipeline (`stage => build`) n'est plus recadrée en formule.

### Matrices détectées comme mathématiques
Ajout d'une détection de **matrices** : au moins deux lignes consécutives formées
de nombres/variables alignés sont regroupées en **une seule image** (au lieu
d'être découpées ligne par ligne dans le texte).

## Affichage frontend : images sous la bonne phrase (pas à droite)

Cause de « rien n'a changé / images regroupées à droite » : le composant Angular
`ai-analysis` ignorait `structured_content` et affichait `chapter.images` dans une
**colonne de galerie à droite**. La mise en page ne pouvait donc pas suivre l'ordre
du cours, quels que soient les changements backend.

Modifications (dans `wifak-frontoffice`) :
- `ai-analysis.component.ts` : nouvelle construction des slides à partir de
  `structured_content` (`buildSlidesFromStructuredContent`) → chaque slide est un
  flux ordonné de blocs (texte, liste, définition, image, formule). Repli sur les
  chapitres pour les anciennes analyses.
- `ai-analysis.component.html` : rendu du flux `slide.blocks` dans l'ordre ; chaque
  image/formule est affichée **sous la phrase correspondante** (plus de galerie à
  droite). L'ancienne grille reste en repli.
- `ai-analysis.component.scss` : styles `.slide-flow` / `.flow-figure` (images
  centrées sous le texte, formules en encart).
- Garde-fou backend supplémentaire : une longue phrase de prose (> 8 mots) sans
  symbole mathématique fort n'est plus recadrée en image (corrige « des phrases
  transformées en images »).

## Correctifs : lignes de texte prises pour des images + taille des images

Sur des slides LaTeX/Beamer, une ligne de texte comme « …counts → predict » ou
« …the first k singular values » était recadrée en image, car :
- la flèche `→` était classée comme symbole mathématique ;
- une lettre en italique (`k`) est rendue en police mathématique par LaTeX.

Correctifs (backend) :
- **Garde-fou prioritaire** : une ligne contenant ≥ 4 vrais mots est de la PROSE
  et n'est jamais recadrée en image, même avec une flèche, un « = » ou une police
  math.
- Les **flèches** (`→ ← ↔ ⇒ ⇔`) ne déclenchent plus, à elles seules, une détection
  de formule (usage fréquent en prose : « mène à »).

Taille des images (frontend, `.flow-figure`) :
- Toutes les images (schémas) s'affichent à une **largeur de référence commune**
  (≈ 520 px), hauteur max 400 px → fini les images tantôt géantes, tantôt
  minuscules.
- Les formules (bandeaux larges et courts) sont limitées en hauteur (≈ 84 px)
  sans étirement.

## Images en double + figures contenant du texte

### Plus de doublons
Certaines images (même objet PDF réutilisé sur quelques slides) étaient extraites
et affichées plusieurs fois. Corrigé par une **déduplication** :
- par empreinte de contenu (MD5) sur **tout le document** : une image identique
  n'est enregistrée et affichée **qu'une seule fois** ;
- par `xref` au sein d'une même page ;
- garde-fou côté reconstruction : une image déjà présente dans une section n'y
  est pas replacée.
Ceci s'applique aussi aux recadrages de formules (dédup par pixels).

### Figures/captures contenant du texte
Le filtre de forme a été **assoupli** (ratio 6 → 10) pour ne plus écarter des
captures d'écran / figures larges qui contiennent du texte : elles sont
conservées **telles quelles** (image d'origine, texte inclus dans l'image).

Remarque : si certaines figures de vos slides sont **dessinées en vectoriel**
(formes + libellés, non une image intégrée), activez `EXTRACT_VECTOR_DIAGRAMS=true`
dans `.env` pour les recadrer aussi en image.

## Encadrés colorés (callouts) extraits en entier

Problème : une boîte colorée (ex. l'encadré rouge « CBOW Model … ») contenant un
titre, des puces et une formule était coupée en deux : la formule partait en image
et le reste en texte, ce qui n'a pas de sens.

Correctif : détection des **encadrés colorés** via `get_drawings` (remplissage ou
bordure de couleur franche), fusion en-tête + corps, puis recadrage de **toute la
boîte** en une seule image. Le texte situé à l'intérieur est retiré du flux (il est
déjà dans l'image) et les formules internes ne sont pas recadrées en double.
Résultat : la boîte est affichée **telle quelle, en entier**. Réglable via
`EXTRACT_BOXED_FIGURES` (activé par défaut). La largeur d'affichage a été augmentée
(≈ 680 px) pour garder le texte de ces encadrés lisible.

## Blocs « figure » (exemples avec accolades/math) extraits en entier

Problème : un bloc comme l'exemple « Distributional semantics » (accolades
`context`, texte en gras/italique, `⇒ vect ~ vect`) était détecté comme plusieurs
petites zones math et recadré en fragments coupés, une partie restant en texte.

Correctif : `_detect_figure_regions` segmente la page en **blocs verticalement
contigus** (lignes de texte, accolades, flèches qui se suivent). Un bloc contenant
des accolades/tracés + du math (ou dense en math) est reconnu comme **figure** et
recadré **en entier** en une seule image ; son texte interne est retiré du flux.
Une formule vraiment isolée (une seule ligne) reste gérée comme avant. Résultat :
plus de blocs coupés en moitié image / moitié texte.

## Libellé collé au vecteur + figure qui engloutissait toute la slide suivante

Deux bugs précis remontés sur le slide « Underlying principles » / « Distributional
semantics » :

### 1. « linguistics = » séparé de son vecteur
Le vecteur de l'exemple est une COLONNE de nombres (un seul chiffre par ligne :
15 / 0.286 / 0.792 / -0.177 …), que ma détection de « ligne de matrice » ne
reconnaissait pas (elle exigeait au moins 2 nombres par ligne). Résultat : seul un
fragment (le crochet) était capturé, et le libellé partait en texte à part, mal
placé.
Correctif :
- Nouvelle détection de **vecteur colonne** (une valeur par ligne), avec un seuil
  de 4 lignes consécutives minimum pour éviter les faux positifs.
- **Rattachement automatique du libellé** : une courte étiquette du type
  `mot =` située juste à gauche du vecteur/matrice (même hauteur, écart < 90pt)
  est désormais incluse dans la MÊME image, au lieu d'être laissée seule en texte.

### 2. Toute la slide suivante engloutie dans une seule image
La détection de blocs « figure » segmentait la page par simple proximité
verticale : dès qu'un signal mathématique apparaissait, elle pouvait absorber
tout ce qui suit SANS s'arrêter au titre de la slide suivante — d'où la slide
« Distributional semantics » entière capturée comme une seule image et recollée
à la fin de « Underlying principles ».
Correctif : la détection de figures est désormais **ancrée** :
1. Elle repère d'abord des « graines » (lignes mathématiques, tracés/accolades)
   et les regroupe en 2D (pas seulement verticalement).
2. Elle étend chaque groupe en n'absorbant que le texte **immédiatement voisin**
   (quelques passes, marge serrée), jamais toute la page.
3. Un **titre est TOUJOURS exclu** et sert de coupure dure : une figure ne peut
   plus jamais avaler le titre (ni le contenu) de la slide suivante.
4. Garde-fou supplémentaire : une figure ne peut pas dépasser 50 % de la surface
   de la slide (avant : 85 %).

Remarque : n'ayant pas pu exécuter PyMuPDF dans cet environnement pour ce tour de
correctifs, la vérification a été faite par relecture manuelle attentive du code
(logique, cohérence des appels, absence de code mort) plutôt que par compilation
automatisée. Un test réel sur vos cours reste nécessaire pour valider le rendu.

## Matrice de cooccurrence découpée en 3 morceaux

Sur le slide « cooccurrence matrix », la grille (libellés de lignes/colonnes +
nombres, entourée de grands crochets) ressortait coupée en 3 : les libellés de
colonnes dans une image, une colonne de nombres dans une autre, le reste en texte.

Deux causes :
- Ma détection de « ligne de matrice » exigeait que CHAQUE jeton de la ligne soit
  un nombre (ou une variable très courte) : une rangée du type
  `like 2 0 0 1 0 1 0 0` (libellé de ligne + nombres) ne passait pas, ce qui
  cassait la détection dès la première rangée étiquetée par un mot complet.
- La ligne d'en-tête (`counts I like enjoy deep learning NLP flying .`) se
  terminait par un « . » utilisé comme libellé de colonne (jeton de fin de
  phrase), que mon filtre anti-prose interprétait à tort comme une vraie fin de
  phrase, donc il refusait de la rattacher à la grille.

Correctifs :
- **Détection de ligne de matrice assouplie** : accepte désormais un libellé de
  ligne suivi de plusieurs nombres, tant que les nombres restent majoritaires
  (au plus un jeton non numérique toléré).
- **Détection par les CROCHETS dessinés** (nouveau, plus robuste) : repère les
  grands traits verticaux (crochets/parenthèses) qui entourent réellement la
  matrice dans le PDF, et calcule la zone à partir de leur position — bien plus
  fiable qu'une analyse ligne par ligne quand le contenu mélange libellés et
  nombres.
- **Rattachement de l'en-tête corrigé** : un « . » isolé (jeton court) en fin de
  ligne n'est plus confondu avec une vraie fin de phrase ; la ligne de libellés
  de colonnes et le titre `nom =` au-dessus sont maintenant absorbés dans la
  même image (plusieurs passes, pas seulement une).

Résultat attendu : toute la grille (titre, libellés de lignes/colonnes, nombres,
crochets) part en **une seule image**.

### Complément : image correcte mais petite + 2 fragments inutiles en trop
Un premier test a montré que la grille était désormais bien capturée en une
seule image, mais (a) trop petite par rapport au slide et (b) accompagnée de 2
fragments inutiles (liste des libellés + une colonne de chiffres) toujours
extraits à part. Cause : la largeur calculée pour la zone du crochet était
plafonnée trop bas, laissant la colonne de libellés de lignes et une colonne de
chiffres HORS du recadrage (d'où leur ré-apparition comme fragments séparés) ;
et le rattachement de l'en-tête au-dessus (`_extend_up_for_header`) ne remontait
que sur 3 lignes, insuffisant quand les libellés sont empilés un mot par ligne.
Corrigé : la largeur de la zone est maintenant calculée sur tout le contenu réel
de la même bande verticale (plus de plafond arbitraire à 60 %, garde-fou repoussé
à 85 % de la page), et le rattachement vers le haut peut désormais remonter sur
un nombre de lignes beaucoup plus généreux (il s'arrête de lui-même dès qu'une
vraie phrase de prose est rencontrée). Les anciens fragments doivent maintenant
fusionner dans la même image que la grille.

### Vraie cause de la « petite image » + fragments qui restaient malgré tout
En creusant plus loin : la matrice était correctement recadrée en entier, mais
elle héritait du style d'affichage réservé aux **petites formules isolées**
(encart compact, hauteur plafonnée à ~84px côté frontend) — d'où l'impression
d'image « minuscule par rapport au slide », alors que le recadrage lui-même
était bon. Par ailleurs, les zones détectées par les DIFFÉRENTS mécanismes
(encadré coloré, bloc figure, matrice/vecteur) n'étaient jusqu'ici jamais
comparées ENTRE ELLES : si l'un détectait la grille en entier et un autre
détectait séparément un sous-fragment (ex. juste la colonne de libellés), les
deux pouvaient survivre côte à côte sans jamais fusionner.

Correctifs :
- **Fusion croisée de TOUTES les zones** (encadré + figure + matrice/vecteur)
  en une seule passe (`_cluster_rects` sur l'ensemble), puis suppression des
  zones encore largement contenues dans une autre (`_drop_contained_regions`,
  filet de sécurité si la fusion normale n'a pas suffi) : garantit qu'un même
  contenu ne produit plus jamais deux images.
- **Reclassement automatique** : une zone qui provient d'un encadré/figure, OU
  qui est assez grande pour être un tableau/vecteur à plusieurs rangées, est
  désormais affichée en **pleine taille** (« figure »), et non plus avec le
  style compact réservé aux formules courtes d'une seule ligne (« math »).
  Un tableau entier n'est donc plus jamais rétréci à 84px.

### Dernier fragment fantôme (même contenu, image sans rapport)
Après ces correctifs, la grille sort correcte et en pleine taille — mais un
second petit encart, reprenant une seule colonne déjà visible dans le tableau
(ex : la colonne « . » avec ses 0/1), continuait à apparaître séparément. Ce
fragment ne chevauche pas géométriquement la grille principale (d'où l'échec
des dédoublonnages par position), mais son CONTENU (les mêmes valeurs) est déjà
entièrement visible dans la grande image.
Correctif : un dédoublonnage par **contenu textuel** (`_drop_content_duplicate_regions`)
compare, pour chaque région candidate, les lignes de texte qu'elle contient à
celles des régions plus grandes déjà retenues ; si ≥ 80 % du contenu d'une
région est déjà couvert par une région plus grande, elle est supprimée — même
sans chevauchement géométrique. Un contenu réellement différent n'est jamais
supprimé.

Note : le clustering final regroupe automatiquement toute région qui chevauche
une autre, donc même si plusieurs détections (rangées + crochets) repèrent des
parties qui se recoupent, elles fusionnent en une seule image finale (pas de
doublon).

## Recommandation (hors code)

Le modèle configuré est `llama3.2:latest` (3B), assez faible pour un
structuring/résumé fidèle. Pour de meilleurs résultats, essayez dans `.env` :

```
OLLAMA_MODEL=llama3.1:8b      # ou qwen2.5:7b
```

## Refonte de robustesse générale (généralisation à tout type de cours)

Contexte : un test sur un **autre cours** (différent de la diapo Jenkins/DevOps
testée jusqu'ici) a donné un résultat très dégradé. Analyse du pipeline existant
pour identifier les hypothèses implicites qui ne tenaient que pour un seul type
de document, puis correctifs généralisables (aucun fichier recréé, tout modifié
en place).

### 1. Ordre de lecture non respecté sur les mises en page à colonnes
**Cause** : PyMuPDF renvoie le texte dans l'ordre du flux du PDF, pas
nécessairement dans l'ordre de lecture visuel. Pour une page à 2 colonnes, cet
ordre entrelace les deux colonnes ligne par ligne au lieu de lire la colonne de
gauche en entier puis celle de droite. Aucun tri n'était appliqué auparavant :
les lignes étaient utilisées dans leur ordre brut.
**Correctif** : `_detect_columns` (nouveau) détecte, pour chaque page, une
éventuelle **gouttière verticale** (bande jamais occupée par du texte, située
entre 25 % et 75 % de la largeur) avec un garde-fou de volume de texte de
chaque côté (évite de confondre une simple image isolée avec une vraie mise en
page à colonnes). Si une gouttière est trouvée, `_parse_lines` et
`_assemble_elements` trient alors le contenu (texte **et** images/formules/
tableaux/encadrés) par **colonne puis position verticale**, au lieu d'un tri
global par position verticale seule. Sans colonnes détectées, tri classique
haut → bas conservé (et désormais appliqué aussi en single-colonne, comme filet
de sécurité contre un ordre de bloc PyMuPDF localement désordonné).

### 2. Aucune détection réelle des tableaux
**Cause** : `structure_analyzer.TABLE_PATTERN` ne détectait que le caractère
`|` ou les mots « tableau »/« table » dans le texte — aucun vrai tableau PDF
(grille de filets dessinés) n'était donc jamais reconnu comme tel ; son contenu
se retrouvait mélangé au reste du texte de la page, cellules et alignements
perdus.
**Correctif** : `_detect_table_regions` (nouveau, `ocr_service.py`) détecte les
vraies grilles via `page.get_drawings()` : au moins 2 traits horizontaux **et**
2 traits verticaux qui se recoupent. Le tableau entier est recadré en **une
seule image** (jamais de reconstruction texte approximative, qui risquerait
d'inverser ou perdre des cellules) et placé à sa position réelle dans le flux.
Nouveau type de bloc `TextBlock(type="table")` avec l'image associée ;
`structure_analyzer` et le frontend (`ai-analysis.component.ts/html/scss`)
savent désormais afficher un tableau-image en pleine taille (`.flow-table`),
distinct du gabarit compact des formules. Réglable via `EXTRACT_GRID_TABLES`
(activé par défaut).

### 3. Encadrés à bordure seule jamais détectés
**Cause** : `_detect_box_regions` n'acceptait que les encadrés à **fond
coloré** (`_is_colored` rejette explicitement le noir/gris) ; un simple cadre
noir contenant une remarque/définition — très courant dans les cours texte,
pas seulement les diapositives — n'était jamais reconnu comme un encadré.
**Correctif** : `_detect_bordered_box_regions` (nouveau) détecte tout
rectangle avec un **trait de contour** (peu importe la couleur) qui referme au
moins 2 lignes de texte (filtre anti faux-positif sur un simple filet
décoratif). Ces encadrés sont fusionnés avec les encadrés colorés dans le même
traitement « figure pleine taille ».

### 4. Rôle sémantique des encadrés perdu à l'extraction
**Cause** : un encadré recadré en image perdait son rôle (définition, exemple,
remarque, attention) — il devenait une image générique indifférenciée.
**Correctif** : `_infer_box_role` (nouveau) analyse le texte qui se trouvait
dans l'encadré **avant** recadrage et lui assigne un rôle par mots-clés
(définition/désigne/signifie ; exemple/par exemple ; remarque/N.B. ;
attention/important). Le rôle est conservé dans `TextBlock.type`/`title`
(`definition`, `example`, ou `box`/« Encadré », « Remarque », « Attention »)
tout en gardant l'image telle quelle — le contenu ne perd jamais sa
présentation d'origine, mais son rôle reste exploitable (recherche, révision).

### 5. Détection de titres non adaptative entre gabarits différents
**Cause** : `_global_body_size` calculait une seule taille de police de
référence pour **tout le document**. Un cours composé de plusieurs sections à
gabarits différents (polices distinctes) verrait ses titres mal détectés dans
les sections qui s'écartent de la moyenne globale.
**Correctif** : `_page_body_size` (nouveau) calcule la taille de corps propre à
**chaque page** ; si elle diffère de plus de 40 % de la référence globale, la
page utilise sa **propre** référence pour classer titres/sous-titres/corps
(`effective_body`). Un document homogène n'est pas affecté (comportement
identique à avant) ; un document hétérogène gagne une détection cohérente
section par section.

### 6. Aucun contrôle qualité automatique avant de renvoyer le résultat
**Cause** : rien ne vérifiait, après extraction, que le résultat était
plausible (page vide, taux de repli OCR anormalement élevé) ni qu'aucun
paragraphe dupliqué n'avait échappé au retrait des en-têtes/pieds de page.
**Correctif** :
- `OCRService._audit_pages` (nouveau) : journalise un avertissement pour toute
  page vide, toute page anormalement courte par rapport à la médiane du
  document, et si plus de 30 % des pages sont retombées en OCR de secours
  (signe possible d'un problème de rendu/police). N'altère jamais le contenu.
- `CourseStructureAnalyzer._dedupe_structured_content` (nouveau) : filet de
  sécurité global qui supprime les blocs de texte strictement dupliqués (même
  contenu normalisé, > 15 caractères) dans tout le document, sans jamais
  toucher aux images/formules/tableaux/encadrés/titres (qui peuvent
  légitimement se répéter).

### Portrait / paysage / gabarits variés (règle transversale)
Aucun traitement du pipeline ne suppose une orientation ou une mise en page
fixe : `page.rect`/`page_pil` reflètent toujours les dimensions réelles de
CHAQUE page (PyMuPDF applique la rotation native), toutes les détections
(colonnes, tableaux, encadrés, figures, formules) recalculent leurs seuils en
**proportion de la page courante** (`pw`/`ph`), et la taille de corps peut
s'adapter page par page (point 5). Un mélange portrait/paysage ou plusieurs
gabarits dans un même document est donc géré sans configuration particulière.

### Nuance sur les formules (règle 6 du cahier des charges)
Toutes les formules détectées restent extraites en image plutôt que
converties en texte/LaTeX. Choix assumé : aucune bibliothèque de reconnaissance
formule → LaTeX n'est disponible dans ce projet, et une conversion approximative
risquerait d'« inventer » une formule incorrecte — ce que la règle interdit
explicitement. L'extraction en image garantit une fidélité à 100 % au document
d'origine, conformément à la clause de repli de la règle 6.

### 7. Cours LaTeX/académiques : tout le texte pris pour des sous-titres
Testé concrètement sur un cours NLP (`BackToDeepLearning`, PDF LaTeX/Beamer) :
chaque puce d'une slide (ex. « Train multilayer neural network (NN)
architectures in an end-to-end fashion ») partait dans **sa propre slide**,
étiquetée SUBCHAPTER, avec un contenu vide — la slide d'origine (chapitre)
restait sans aucune puce.
**Cause** : les polices LaTeX/Computer Modern embarquées déclarent souvent un
indicateur **"ForceBold"** dans leur descripteur (pour améliorer le rendu à
petite taille), ce qui fait que PyMuPDF signale **tout** le texte comme gras,
même visuellement fin. Notre règle « ligne courte + grasse -> sous-titre »
(ajoutée plus tôt pour capter de vrais sous-titres en gras sur les diapos
DevOps) se déclenchait alors sur quasiment chaque puce de la page.
**Correctif** : `_page_bold_ratio` (nouveau) mesure la proportion de lignes
grasses sur la page. Si elle dépasse 40 %, c'est le signe d'un artefact de
police plutôt que d'une vraie mise en forme : le critère "gras" est alors
désactivé pour cette page (`bold_reliable=False`), à la fois dans `_parse_lines`
(niveaux de titre) et `_detect_figure_regions` (exclusion des titres). Un
document avec un vrai sous-titre en gras ponctuel (taux de gras faible) n'est
pas affecté ; un document où la quasi-totalité du texte est "gras" par
artefact de police retombe correctement sur la seule taille de police comme
signal de titre.

### 8. Vraie cause (confirmée) : la puce décorative gonflait la taille de la ligne
Après le correctif n°7 (ForceBold), le même cours donnait toujours un résultat
très dégradé, avec un indice direct dans la capture d'écran : le "sous-titre"
affiché était littéralement `❖Train multilayer neural network (NN)
architectures in` — le symbole de puce Beamer (❖) apparaissait collé au texte
DANS le titre. Preuve que le symbole de puce faisait bien partie du texte de
la ligne, et que la ligne entière avait été classée comme sous-titre.
**Cause réelle** : `_parse_lines` calculait la taille de police d'une ligne
avec `max(size pour tous les spans)`. Or la puce décorative (❖, souvent dans
une police/taille différente, dessinée plus grande pour l'effet visuel) est
quasi toujours un span séparé d'UN SEUL caractère. Un simple `max()` fait donc
classer TOUTE la ligne (un point de liste de contenu normal) comme titre/
sous-titre à cause de la taille du symbole, pas du texte réel — d'où chaque
puce de la slide qui devenait sa propre "slide" vide, et la slide d'origine
qui restait sans aucun contenu.
**Correctif** :
- `_dominant_span_size` (nouveau) : calcule la taille de police en se basant
  sur le span contenant le PLUS de caractères de la ligne, pas le maximum brut
  — un symbole isolé d'un caractère ne peut plus fausser la taille de toute la
  ligne. Appliqué dans `_parse_lines` (niveaux de titre) et
  `_detect_figure_regions` (exclusion des titres).
- Normalisation des puces décoratives (`❖ ◦ ▪ ♦ ● ➤ ➢ ➔ ❯ · ∙ ◆ ■ □ ❑`, très
  courantes dans les modèles Beamer) en un tiret standard (`BULLET_CHARS`,
  `- `) en début de ligne : le symbole n'est plus affiché brut collé au texte,
  et la ligne est reconnue comme un élément de LISTE par la classification en
  aval, au lieu d'un titre.

### 9. Le gras retiré comme critère de sous-titre (trop fragile) + garde-fou anti-explosion
Après les correctifs 7 et 8, le même bug persistait EXACTEMENT à l'identique
sur le même cours (captures d'écran à l'appui) : les puces normales de
contenu ("- Train multilayer neural network (NN) architectures in", "an
end-to-end fashion") continuaient à partir en SUBCHAPTER séparés et vides.
**Cause** : le critère de secours « ligne courte + grasse → sous-titre »
restait actif tant que le taux de gras de la page ne dépassait pas 40 %. Or
sur ce document, certaines lignes sont marquées grasses par PyMuPDF à cause
d'un artefact de sous-police (variante embarquée d'une même police PDF) qui
n'affecte qu'une PARTIE des lignes de la page — un taux repassant sous 40 %
tout en continuant à corrompre plusieurs puces précises.
**Correctif définitif** :
- Le critère "gras" est **retiré** de la détection de sous-titre dans
  `_parse_lines` : seule la taille de police (signal objectif, lu directement
  dans le flux du PDF, jamais deviné) détermine désormais un titre/sous-titre.
- **Filet de sécurité anti-explosion** (nouveau) : une vraie slide ne contient
  quasiment jamais plus de 2-3 titres/sous-titres. Si, malgré tout, plus de
  30 % des lignes d'une page (et plus de 2) sont promues titre/sous-titre —
  signe d'une taille de "corps" mal calibrée pour cette page précise — on ne
  conserve QUE la ligne à la plus grande taille de police comme titre, et tout
  le reste redescend en corps de texte normal. Ce garde-fou ne peut jamais
  supprimer un titre légitime (il garde toujours le plus probable) et ne se
  déclenche que dans un scénario déjà anormal.

### 10. Titre pleine largeur au-dessus d'un contenu à 2 colonnes : gouttière jamais détectée
Cas observé : une slide "Fine-tune vectors for your task -- transfer learning"
avec un titre pleine largeur, puis un contenu à 2 colonnes en dessous (texte +
graphique de chaque côté). Le rendu mélangeait complètement les deux colonnes
(texte de droite affiché avant celui de gauche, légendes détachées de leur
graphique).
**Cause** : `_detect_columns` calcule la "gouttière" (bande verticale jamais
occupée par du texte) à partir de TOUTES les lignes de la page, y compris le
titre. Or un titre pleine largeur COUVRE justement toute la zone centrale où
se trouverait la gouttière entre les deux colonnes du contenu en dessous —
il masquait donc systématiquement la gouttière, et la page retombait toujours
en "colonne unique", d'où le tri global par position verticale qui entrelaçait
les deux colonnes.
**Correctif** : les lignes trop larges pour appartenir à une seule colonne
(> 55 % de la largeur de la page — un titre en fait très largement partie)
sont désormais EXCLUES du calcul de la gouttière. La détection de colonnes ne
se base plus que sur les lignes de contenu qui pourraient réellement
appartenir à une colonne, ce qui permet de détecter correctement la mise en
page à 2 colonnes même sous un titre pleine largeur.

### 11. Colonnes globalement correctes mais légendes courtes centrées mal classées
Après le correctif n°10, les deux colonnes étaient globalement bien
regroupées, mais une légende courte et CENTRÉE au-dessus d'un graphique (ex.
"words in the test set") ressortait quand même du mauvais côté, coupant sa
propre légende en deux et se retrouvant mélangée à l'intro de l'autre colonne.
**Cause** : l'assignation d'une ligne/image à une colonne se basait sur son
BORD GAUCHE (`bbox[0]`). Or une légende centrée sous un graphique ne démarre
pas au même bord gauche que les paragraphes justifiés de sa colonne (elle est
plus étroite et décalée vers le centre) — son bord gauche pouvait donc
déborder du côté de la colonne voisine, même si elle appartient clairement à
sa colonne visuellement.
**Correctif** : l'assignation de colonne (texte ET images/tableaux/encadrés/
formules) se base désormais sur le CENTRE horizontal de chaque élément, pas
son bord gauche — cohérent quelle que soit sa largeur ou son alignement
(justifié à gauche ou centré).

### 12. Titre trié DANS une colonne : contenu de la page suivante collé à la page précédente
Cas observé : la slide "Fine-tune vectors for your task -- transfer learning"
(2 colonnes) avait une partie de son contenu (colonne de gauche : intro,
graphique, légende) rattachée à tort à la fin de la slide PRÉCÉDENTE
("Example for sentiment analysis"), tandis que la colonne de droite
seulement formait la nouvelle slide "Fine-tune vectors…".
**Cause** : le tri "colonne d'abord, puis position verticale" (ajouté au
correctif n°1) s'appliquait aussi au TITRE lui-même. Un titre pleine largeur
a un centre proche du milieu de la page ; selon qu'il tombait pile côté
gauche ou droit de la gouttière calculée, il pouvait être trié APRÈS tout le
contenu de la colonne opposée. Or `_build_structure_from_pages` ouvre un
nouveau chapitre au moment où il RENCONTRE le titre dans le flux : si le
titre arrive tard (après une colonne entière), tout ce qui le précède dans le
flux (la colonne passée avant lui) reste attaché au chapitre de la page
PRÉCÉDENTE.
**Correctif** : un titre/sous-titre n'est plus jamais rangé "dans" une
colonne — il est toujours placé en tête, à sa position verticale réelle,
avant le contenu des deux colonnes qu'il surplombe (`_parse_lines` ET
`_assemble_elements`). Ceci corrige à la fois l'ordre visuel ET
l'attribution correcte du contenu à son propre chapitre.

### 13. Page de garde : titre du cours coupé en plusieurs slides vides
Signalé comme systématique, sur TOUS les cours testés : la première page
(titre du cours, souvent long et retournant à la ligne) se retrouvait
découpée en plusieurs slides consécutives, chacune avec un FRAGMENT du titre
et un contenu vide.
**Cause** : PyMuPDF renvoie chaque ligne d'un titre qui wrap comme une ligne
séparée ; chacune est individuellement assez grande pour être détectée comme
titre. Sans fusion, `_build_structure_from_pages` ouvrait un NOUVEAU chapitre
à chaque fragment rencontré.
**Correctif** : dans `_parse_lines`, deux lignes consécutives de taille
comparable (même palier titre/sous-titre) et verticalement proches
(interligne normal, pas un vrai saut de section) sont désormais fusionnées en
un seul titre complet avant toute autre analyse. Un vrai document ne place
quasiment jamais deux titres réellement différents l'un juste au-dessus de
l'autre sans texte de corps entre eux, ce qui rend la fusion sûre.

### 14. Puces multi-niveaux : puces vides et texte orphelin
Signalé avec capture d'écran comparée au PDF d'origine : une liste imbriquée
(puce niveau 1 "For basic sentiment classification", niveau 2 "•
polarity…", niveau 3 "— IMDB : movie reviews"…) ressortait avec des puces
VIDES suivies du texte orphelin sur la ligne suivante, sans aucun marqueur.
**Cause** : certains exports (PowerPoint notamment) placent le glyphe de
puce SEUL sur sa propre ligne, séparé du texte qui suit (l'indentation étant
gérée par un autre mécanisme). Le normalisateur de puces précédent ne gérait
que "puce + texte sur la MÊME ligne".
**Correctif** : une ligne composée uniquement d'un symbole de puce est
désormais mémorisée puis rattachée à la ligne de texte suivante (`- ` en
préfixe), au lieu de produire une ligne vide suivie d'un texte orphelin. Les
tirets cadratin/demi-cadratin (– —), très utilisés pour les puces de
sous-niveau, sont aussi ajoutés à la liste des symboles reconnus.

## Fidélité structurelle avancée : listes imbriquées, gras préservé, tirets Unicode

Demande explicite : conserver au maximum la structure d'origine (titres,
gras, listes à puces avec hiérarchie, numérotation, paragraphes, position),
sans jamais résumer/reformuler. Quatre correctifs complémentaires :

### 15. Tirets Unicode non reconnus (liste blanche trop étroite)
Signalé avec capture comparée au PDF ("—Semeval 2014 Task 4" resté collé,
non normalisé). **Cause** : `BULLET_CHARS` était une liste blanche figée de
caractères ; le tiret utilisé dans ce document ne s'y trouvait pas.
**Correctif** : `_is_bullet_glyph` s'appuie désormais AUSSI sur la catégorie
Unicode "Pd" (Dash Punctuation), qui couvre TOUS les tirets (trait d'union,
demi-cadratin, cadratin, signe moins, tiret horizontal…) sans avoir à les
énumérer un par un — généralise à n'importe quel document plutôt que d'être
ajusté au cas par cas.

### 16. Listes imbriquées aplaties (■ / • / — tous au même niveau)
Signalé avec capture comparée au PDF : une liste à 3 niveaux d'imbrication
(puce principale, sous-puce, sous-sous-puce avec tiret) ressortait
entièrement à plat, avec le même marqueur pour tous les niveaux — la
hiérarchie visuelle du cours était perdue.
**Correctif** : chaque ligne de liste garde désormais son indentation réelle
(bord gauche d'origine, `bbox[0]`). Après le tri final (ordre de lecture
réel), un algorithme de pile d'indentation calcule le niveau d'imbrication de
chaque puce (1, 2, 3…), propagé jusqu'au nouveau champ `TextBlock.indent_level`
puis jusqu'au frontend, qui applique un retrait visuel ET un symbole de puce
différent par niveau (■ / • / –), fidèle à la hiérarchie du document source.

### 17. Gras non préservé (information de mise en évidence perdue)
Le critère "gras -> sous-titre" avait été retiré (trop fragile, cf. plus
haut) mais l'info de gras elle-même n'était plus du tout conservée nulle
part, alors que le gras porte souvent un vrai sens (emphase, mot-clé).
**Correctif** : chaque ligne garde désormais son statut de gras détecté par
span (`TextBlock.is_bold`), propagé jusqu'au frontend qui l'affiche en
caractères gras — SANS l'utiliser pour promouvoir la ligne en titre (leçon
du bug précédent : le gras seul reste un signal trop peu fiable pour la
hiérarchie des titres, mais reste un signal valide pour l'emphase inline).

### 18. Double marqueur de puce à l'affichage ("• - Texte")
Conséquence visible du correctif précédent sur les puces : le contenu
normalisé commençait par "- " ET le frontend ajoutait son propre repère "•"
via CSS, produisant un affichage redondant "• - For ABSA".
**Correctif** : le marqueur de puce SYMBOLIQUE ("- ", "• ") est retiré du
contenu affiché dans `_classify_line` (le frontend fournit déjà son propre
repère visuel, positionné selon `indent_level`). Un marqueur NUMÉROTÉ
("1) ", "2. ") n'est volontairement PAS retiré : la numérotation d'origine
doit rester visible telle quelle (le frontend supprime alors son repère
générique pour ces éléments, afin de ne pas superposer un second marqueur).

## Fidélité totale : marqueurs réels, gras inline, listes qui wrap

Nouvelle demande explicite (avec exemple à 4 niveaux ▪ / • / – / – imbriqués) :
reproduire la mise en forme visuelle du PDF de façon exacte, y compris les
puces telles qu'elles apparaissent réellement à chaque niveau, le gras à
l'intérieur d'une phrase (pas seulement une ligne entière), et ne jamais
fusionner ni séparer à tort des éléments de liste.

### 19. Puces normalisées en tiret générique -> hiérarchie visuelle perdue
Le correctif précédent normalisait TOUTE puce détectée (■ ▪ • – — ●…) en un
simple "- " avant affichage, et laissait le frontend redeviner un symbole par
niveau d'indentation (CSS `[data-indent]::before`). Résultat : le document
affichait ■/•/– à chaque niveau même si le PDF utilisait des glyphes
différents, ou l'inverse — une approximation, pas une reproduction fidèle.
**Correctif** : le GLYPHE RÉEL de chaque puce est désormais capturé au moment
de l'extraction (`_parse_lines`) et conservé dans un champ dédié
(`TextBlock.marker` / `SlideBlock.marker`), au lieu d'être réécrit en tiret
générique. Le frontend affiche ce glyphe tel quel dans un `<span
class="list-marker">`, plutôt que de le déduire du niveau. L'ancien symbole
CSS par niveau reste un REPLI pour les anciennes analyses sans ce champ.

### 20. Gras uniquement au niveau de la ligne entière (pas à l'intérieur d'une phrase)
`is_bold` (round précédent) ne portait qu'un booléen PAR LIGNE : un mot ou une
expression en gras au milieu d'une phrase normale (ex. « Data collected via
**crowdsourcing platforms** ») ne pouvait pas être distingué du reste de la
ligne.
**Correctif** : les spans PyMuPDF de chaque ligne sont désormais parcourus un
par un pour repérer les INTERVALLES en gras (`bold_ranges`, des positions
[début, fin) dans le texte), sans jamais insérer de balisage dans le texte
lui-même — `page.text`, `chapter.content`, les résumés, quiz et flashcards
restent du texte pur, intact, comme avant. Seul l'affichage Slide Studio lit
`bold_ranges` pour découper le contenu en fragments {texte, gras} et rendre un
`<strong>` précis autour du seul mot/de la seule expression concernée.

### 21. Suite d'un point de liste (retour à la ligne PDF) affichée comme paragraphe orphelin
Exemple donné : « – Some workers are asked to start the conversation
following an emotional prompt. » où le PDF revient à la ligne (word-wrap) au
milieu de la phrase du point. PyMuPDF renvoie cette suite comme une ligne
séparée, SANS puce -> elle ressortait comme un paragraphe à part, détachée de
son point d'origine (viole à la fois "ne pas fusionner plusieurs points en un
seul paragraphe" ET "respecter les regroupements de phrases du PDF" : cette
suite appartient au MÊME point, pas à un nouveau).
**Correctif** : une ligne sans puce est désormais rattachée au point de liste
précédent si (a) l'écart vertical correspond à un interligne normal (pas un
saut de paragraphe) ET (b) son indentation n'indique pas un dé-retrait vers un
niveau parent. Heuristique volontairement stricte sur ces deux critères pour
ne JAMAIS fusionner deux puces réellement distinctes entre elles — seul le cas
« ligne de continuation d'un même point » est concerné.

### 22. Détection de liste basée sur le texte affiché -> flag explicite
La classification "élément de liste" (et donc `indent_level`) se basait sur un
test `text.startswith("- ")`, un artefact de l'ancienne normalisation en
tiret. Avec le marqueur désormais conservé séparément (correctif 19), ce test
n'avait plus de sens.
**Correctif** : un flag `is_list` explicite est calculé à l'extraction (glyphe
détecté, glyphe rattaché de la ligne précédente, ou numérotation reconnue) et
propagé jusqu'à `structure_analyzer` : la classification ne dépend plus jamais
d'un motif de texte reconstruit, donc ne peut plus ni fabriquer ni rater un
marqueur de liste.

### 23. Puce à tiret non reconnue -> point de liste entier fusionné dans le précédent
Signalé avec capture d'écran : « Ex: Empathetic Dialogues (Rashkin et al.,
2018) —Some workers are asked to start the conversation following an
emotional prompt. —Others have to reply. » ressortait comme UN SEUL
paragraphe (sans retour à la ligne, sans puce propre), alors que le PDF
affiche « – Some workers… » et « – Others… » chacun sur sa propre ligne, en
sous-points distincts du point « Ex: Empathetic Dialogues ».
**Cause** : le correctif précédent (n° 15) élargissait la détection à la
catégorie Unicode "Pd", mais certains exports substituent le glyphe de tiret
par un caractère d'une police personnalisée (zone d'usage privé Unicode,
fréquent avec PowerPoint/Wingdings/Symbol) qu'aucune catégorie Unicode
standard ne couvre. La ligne du sous-point n'était donc pas reconnue comme un
élément de liste (`is_list=False`) et se faisait alors RATTACHER par erreur
au point précédent par le mécanisme de fusion des lignes de continuation
(correctif n° 21), lui-même conçu pour l'usage inverse (recoller un simple
retour à la ligne dans UNE MÊME phrase).
**Correctif définitif** : `_is_bullet_glyph` est généralisé au maximum au
lieu d'énumérer des catégories Unicode une par une : est désormais considéré
comme puce potentielle TOUT premier caractère de ligne qui n'est ni
alphanumérique, ni un espace, ni une flèche (sens mathématique, cf. règle 6),
ni une ponctuation d'ouverture de phrase usuelle (guillemet, parenthèse…).
Cette règle couvre par construction n'importe quel glyphe de puce, y compris
ceux d'une police substituée, sans avoir besoin de le connaître à l'avance.

### 24. Blocs noirs fantômes intercalés dans le contenu
Signalé avec capture d'écran (slide « WordNet ») : deux rectangles NOIRS
pleins apparaissaient entre la liste et l'encadré « PRACTICE », absents du
PDF source. Signalé comme fréquent, sur plusieurs cours.
**Cause probable** : certains éléments dessinés dans le PDF (espace réservé
vidéo PowerPoint qui s'exporte en PDF comme un simple rectangle noir plein,
bandeau/accent décoratif de gabarit…) sont géométriquement de VRAIES formes
de la page — nos détecteurs d'encadrés/figures/tableaux les repèrent donc
légitimement comme une « zone » à recadrer, mais ces zones ne contiennent
STRICTEMENT AUCUNE information (ni texte, ni tracé) : recadrées telles
quelles, elles ressortent comme une image totalement unie, sans aucun sens
pour l'apprenant.
**Correctif** : filet de sécurité générique appliqué à TOUTE image recadrée,
quel que soit le détecteur d'origine (encadré, tableau, figure, formule,
image raster intégrée, schéma vectoriel) : l'image est réduite puis on compte
ses couleurs distinctes ; si une poignée de couleurs (≤ 4) couvre la quasi-
totalité des pixels, c'est la signature d'un rectangle plein SANS contenu
réel — l'image est alors ignorée plutôt qu'affichée. Un vrai contenu (texte,
tableau, schéma), même sur fond coloré uni (ex. l'encadré « PRACTICE »),
présente toujours une réelle diversité de tons (glyphes, traits) et n'est
jamais filtré à tort.

Contrairement aux passes précédentes, celle-ci a pu être VÉRIFIÉE par
exécution réelle (le bac à sable a été temporairement disponible) : la
logique de détection de puce/gras/continuation et le filtre d'image plate ont
été rejoués isolément sur 20 cas de test (glyphe standard, glyphe de police
substituée, gras inline, puce seule sur sa ligne, numérotation, phrase entre
parenthèses, flèche, rectangle noir uni, rectangle noir avec bordure,
encadré coloré avec texte clairsemé, fusion de continuation vs. deux puces
distinctes…) — tous passent. Le seuil du filtre d'image a d'ailleurs été
AJUSTÉ suite à ce test (compter les couleurs distinctes ne suffisait pas :
la bordure anti-aliasée d'un simple rectangle plein en crée déjà une
vingtaine ; c'est la CONCENTRATION des 4 couleurs les plus fréquentes,
≥ 93 %, qui distingue fiablement un rectangle décoratif d'un encadré avec du
texte, y compris sur fond coloré uni).

### 25. Puce de premier niveau (grande police) promue à tort en sous-titre
Signalé avec capture d'écran : la slide « What are the solutions ? » (titre
réel) contenant « ■ How to make models able to integrate: » (en gras, plus
grand que ses sous-puces) suivi de « • Semantic knowledge… » et
« • Syntactic knowledge… », ressortait avec un chapitre VIDE puis TROIS
sous-chapitres consécutifs, chacun titré par un FRAGMENT tronqué du contenu
(« How to make models able to integrate: Semantic knowledge (distinguishing
polysemous », « words : apple, power, etc.) Syntactic knowledge (negation,
modifier, », « discourse marker, etc.) »).
**Cause** : de nombreux gabarits mettent volontairement le PREMIER niveau
d'une liste dans une police plus grande que ses sous-puces, pour marquer la
hiérarchie VISUELLE — sans que ce soit un vrai titre de section. Notre
détection de titre reposant uniquement sur la taille de police (cf. correctif
n° 9), cette puce dépassait le seuil de sous-titre et était promue à tort.
Le mécanisme de fusion multi-lignes (correctif n° 13) amplifiait ensuite le
dégât : le texte de cette « fausse » puce-titre, qui wrap sur plusieurs
lignes, se retrouvait fusionné avec le DÉBUT du fragment wrap de la sous-puce
suivante (elle aussi assez grande), produisant plusieurs faux titres tronqués
et vides à la place d'UN SEUL point de liste avec ses deux sous-points.
**Correctif** : une ligne précédée d'un VRAI glyphe de puce détecté (■ ▪ • –
— ● …) ne peut désormais JAMAIS être promue en titre/sous-titre, quelle que
soit sa taille de police, ni participer à la fusion multi-lignes — un
document ne titre jamais une section avec un symbole de puce en tête, c'est
par construction toujours un élément de liste. La numérotation ("1.
Introduction") reste éligible au statut de titre : certains documents
l'utilisent réellement ainsi.

### 26. Document bilingue 2 colonnes (table EN/FR) : langues entrelacées ligne par ligne
Signalé avec capture d'écran : une notice de confidentialité Amazon, mise en
page en 2 colonnes strictes (anglais à gauche, français à droite, type
tableau de traduction), ressortait avec les DEUX LANGUES ENTRELACÉES ligne
par ligne (« We know that you care… / Nous savons que vous êtes vigilants… »)
au lieu de lire une colonne entière puis l'autre.
**Cause** : `_detect_columns` cherchait une gouttière STRICTEMENT vide (un
seul caractère isolé débordant très légèrement dans la zone centrale sur une
seule ligne suffisait à la masquer entièrement). Un document en table (largeur
de cellule qui varie très légèrement d'une ligne à l'autre) produit
facilement ce genre de débordement mineur, faisant retomber TOUTE la page en
« colonne unique » alors que la mise en page à 2 colonnes est par ailleurs
très nette.
**Correctif** : la couverture horizontale est désormais PONDÉRÉE par nombre
de caractères (pas un simple booléen occupé/vide) ; une bande ne compte comme
gouttière que si elle reste QUASI VIDE au global (tolérance à quelques
caractères isolés mal alignés), sans qu'un débordement mineur et isolé sur
une seule ligne ne bloque plus toute la détection.

### 27. Paragraphe de corps de texte fragmenté ligne par ligne (au lieu d'un seul bloc fluide)
Sur le même document, chaque ligne visuelle d'UN SEUL paragraphe ressortait
comme son propre bloc séparé (« We know that you care how we use information »
/ « about you, and we appreciate your trust in us to » / « do that carefully
and sensibly. This Notice » / …), et un court intitulé wrappé sur plusieurs
mots ressortait avec CHAQUE MOT sur sa propre ligne (« A / qui / s'applique /
cette / Notice / de / confidentialité ? »).
**Cause** : la fusion des lignes de continuation (correctif n° 21) ne
s'appliquait QU'AUX éléments de liste (retour à la ligne d'un point à puce) —
un paragraphe normal SANS puce n'était jamais recombiné, chaque ligne
PyMuPDF restant un bloc à part, alors qu'un retour à la ligne dû à la
largeur de page n'est pas un nouveau paragraphe.
**Correctif** : la fusion de continuation est généralisée à TOUT texte de
corps (pas seulement les listes), avec un garde-fou supplémentaire pour rester
prudent : une ligne n'est fusionnée à la précédente que si celle-ci NE SE
TERMINE PAS déjà par une ponctuation de fin de phrase (point, point
d'interrogation, deux-points…) — dans le doute (deux courts paragraphes
distincts mais proches), on ne fusionne pas, au pire un paragraphe à
plusieurs phrases ressort en 2 blocs au lieu d'un seul, jamais l'inverse.

Ces deux correctifs ont été VÉRIFIÉS par exécution réelle (sandbox
disponible) : reproduction exacte du paragraphe fragmenté et de l'en-tête
coupé mot par mot signalés en capture d'écran (recombinaison correcte dans
les deux cas), vérification qu'un débordement isolé ne bloque plus la
détection de colonnes, et qu'à l'inverse deux paragraphes réellement distincts
ne fusionnent jamais.

### 28. Articles/PDF à 2 colonnes : sous-titres jamais séparés en diapositives
Signalé : sur les cours en colonnes et les articles, les sous-titres sont
bien identifiables (mise en forme grasse correcte) mais restent TOUS
regroupés sur une seule diapositive au lieu d'ouvrir chacun sa propre
diapositive avec son contenu.
**Cause** : dans un article académique classique, un intitulé de section
("2.1 Related Work") a très souvent la MÊME taille de police que le corps du
texte — seule sa graisse le distingue. Depuis le correctif n° 9 (retrait
total du gras comme critère, nécessaire pour corriger un faux positif massif
sur des diapositives LaTeX/Beamer), la détection reposait UNIQUEMENT sur la
taille : un intitulé à taille normale n'était donc JAMAIS promu en
sous-titre, restait un simple bloc de texte gras, et n'ouvrait jamais de
nouvelle diapositive (`subchapter_title` déclenche la création d'une
diapositive côté frontend — sans cette promotion, tout s'empilait sur la
diapositive du chapitre en cours).
**Correctif** : réintroduction du gras comme signal de repli, mais restreint
et cumulatif avec plusieurs garde-fous précis pour ne PAS reproduire le bug
du correctif n° 9 : (1) la page doit avoir un taux de gras global raisonnable
(`bold_reliable`, écarte l'artefact de police qui grasse tout le texte) ; (2)
la ligne doit être ENTIÈREMENT grasse (tous les spans, pas juste un mot en
emphase inline — sans quoi n'importe quelle phrase contenant un terme en gras,
cf. correctif n° 20, deviendrait un titre) ; (3) le texte doit avoir la forme
d'un intitulé (court, ≤ 14 mots, sans ponctuation de fin de phrase) ; (4)
aucun glyphe de puce détecté (priorité absolue déjà en place, cf. correctif
n° 25). Centralisé dans une nouvelle méthode `_line_tier`, utilisée à la fois
pour la fusion multi-lignes et le calcul du niveau, pour qu'un intitulé de ce
type qui wrap sur 2 lignes fusionne correctement comme les titres classiques.
Vérifié par tests unitaires : un intitulé de section gras à taille normale
devient bien sous-titre, une phrase avec un seul mot en gras reste corps
normal, une page à artefact de police (bold_reliable=False) n'est jamais
affectée (non-régression du correctif n° 9), une puce grasse reste toujours
niveau 0 (non-régression du correctif n° 25).

### 29. Détection de colonnes : passage au bord gauche (x0) plutôt qu'à la couverture pleine largeur
Sur la notice bilingue EN/FR entièrement justifiée (correctif n° 19), la
détection basée sur la couverture pleine largeur — même rendue tolérante au
bruit (correctif n° 26) — échouait encore ENTIÈREMENT à trouver la gouttière :
le bord DROIT d'un texte justifié varie fortement d'une ligne à l'autre
(l'espacement entre mots est étiré pour remplir toute la largeur de colonne),
et peut déborder dans la zone de gouttière sur de NOMBREUSES lignes à la
fois, pas juste un caractère isolé — aucun seuil de tolérance raisonnable
n'absorbe ce volume de bruit.
**Correctif** : la détection se base désormais uniquement sur le BORD GAUCHE
(x0) de chaque ligne, qui reste stable par colonne quel que soit le
remplissage à droite. On repère les deux positions de départ de colonne
(histogramme de x0 sur 60 tranches, un "pic" = un nombre significatif de
lignes qui commencent au même endroit), puis le split retenu est le milieu
de l'écart entre ces deux positions.
Ce split ne correspond pas forcément visuellement à la gouttière réelle (il
peut être décalé vers la gauche si la colonne de gauche est large), mais
c'est sans conséquence pour le classement en aval, qui se fait par le CENTRE
de chaque ligne (pas son bord gauche) : tant qu'une ligne ne déborde pas
jusqu'à chevaucher le début de la colonne voisine, son centre reste
mathématiquement toujours du bon côté de ce split. Une tentative
intermédiaire de recentrer le split sur la gouttière visuelle elle-même (via
une couverture pondérée par caractères) a été essayée puis abandonnée : à
l'échelle d'une ligne entière (seule granularité disponible dans PyMuPDF à ce
niveau), répartir le poids uniformément sur toute la largeur de la ligne
"étale" à tort du poids jusque dans la gouttière dès qu'une seule ligne est
large, provoquant des FAUX NÉGATIFS (colonnes non détectées) sur le cas
justifié — pire que le biais initial, qui lui reste sans impact fonctionnel.
Vérifié par tests unitaires (33 vérifications) : gouttière retrouvée malgré
des bords droits très variables (débordement de justification simulé), et
confirmation explicite que CHAQUE ligne des deux colonnes est classée du bon
côté du split par son centre ; non-régression sur le garde-fou d'équilibre de
caractères (liste imbriquée à un seul niveau d'indentation non prise pour 2
colonnes) et sur la tolérance à un débordement isolé (correctif n° 26).

### 30. Page à 2 colonnes : cascade de diapositives-titre vides (aucun corps de texte)
Signalé après le correctif n° 29 : sur la notice EU bilingue EN/FR, chaque
sous-titre ouvrait bien sa propre diapositive (correctif n° 28 fonctionnait),
mais CHAQUE diapositive ressortait ENTIÈREMENT VIDE — plus aucun paragraphe
de corps de texte n'apparaissait nulle part.
**Cause (double)** : (1) la fusion des titres multi-lignes ET le calcul du
niveau de titre (`_line_tier`) tournaient sur l'ordre BRUT renvoyé par
PyMuPDF, AVANT tout tri par colonne — sur cette page, PyMuPDF entrelace les
deux colonnes ligne par ligne (une ligne anglaise, puis la ligne française à
la même hauteur, etc.). Deux lignes consécutives de l'ordre brut appartenaient
donc souvent à des COLONNES DIFFÉRENTES, cassant l'adjacence nécessaire à la
fusion des lignes d'un même paragraphe : chaque ligne visuelle d'un paragraphe
restait un fragment isolé. Un fragment isolé, court et sans ponctuation de
fin de phrase (n'importe quel milieu de phrase coupé par le retour à la
ligne) a EXACTEMENT la forme d'un intitulé court — combiné à l'artefact de
police qui grasse tout le texte de cette page (repli du correctif n° 28), CHAQUE
fragment de CHAQUE paragraphe était promu à tort en sous-titre, et chaque
sous-titre déclenche une NOUVELLE diapositive (correctif n° 28) — d'où la
cascade de diapositives-titre vides, sans qu'aucun fragment de corps ne
survive. (2) Même en triant par colonne, la fusion des titres multi-lignes
existante ne mettait jamais à jour la bbox de l'entrée fusionnée (elle
gardait la bbox de la toute première ligne) : l'écart vertical calculé pour
une 3ᵉ ligne candidate se basait sur le bas de la 1ʳᵉ ligne, pas sur le bas
réel du bloc déjà fusionné — l'écart calculé grossissait à chaque ligne
supplémentaire jusqu'à dépasser le seuil, coupant la fusion en plein milieu
d'un paragraphe de plus de 2 lignes.
**Correctif** : (1) les lignes brutes sont désormais triées par colonne (bord
gauche + une ligne pleine largeur = probable titre, toujours en tête) AVANT
toute fusion ou décision de niveau — les fusions voient alors des lignes
réellement adjacentes dans leur propre colonne. (2) une NOUVELLE passe de
fusion PUREMENT GÉOMÉTRIQUE (écart vertical normal + indentation non
décroissante + ligne précédente qui ne se termine pas par une ponctuation de
fin de phrase, ou suite d'un point de liste) s'exécute juste après ce tri,
indépendamment de toute décision de taille/gras : chaque paragraphe ou point
de liste redevient une seule entrée AVANT que `_line_tier` n'évalue sa forme
— un vrai paragraphe, une fois complet, dépasse naturellement la longueur/le
nombre de mots d'un intitulé et n'est plus jamais promu à tort. (3) la bbox de
l'entrée fusionnée (fusion de titres multi-lignes existante ET nouvelle fusion
géométrique) est désormais l'UNION des deux bbox, pas seulement celle de la
première ligne, pour que l'écart calculé pour une ligne suivante reste exact
quel que soit le nombre de lignes déjà fusionnées.
Vérifié par tests unitaires : reproduction fidèle du bug (ordre entrelacé sur
2 colonnes + artefact "tout en gras") confirmant la cascade de fausses
promotions SANS le correctif, et sa disparition complète AVEC (2 blocs de
corps de texte reconstitués, 0 promotion erronée) ; non-régression explicite
vérifiée en gardant volontairement le scénario "sans tri colonne" en échec
attendu, pour s'assurer que le test couvre bien le mécanisme réel du bug.

### 31. Gros titre de magazine/couverture jamais fusionné + titre du cours dupliqué en "chapitre"
Signalé sur un article PDF en 2 colonnes (F&D/FMI, gros titre d'affiche sur 3
lignes en haut de la 1ʳᵉ page) : (1) le titre du cours ressortait découpé en
plusieurs diapositives "CHAPTER" successives et VIDES ("LE COMMERCE MONDIAL",
puis "PEUT ENCORE ÊTRE UN", chacune sans aucun contenu), au lieu d'un seul
titre complet ; (2) ce titre (une fois fusionné) réapparaissait EN DOUBLE :
une première fois normalement sur la diapositive d'intro (centrée), une
seconde fois comme titre d'un "chapitre" quasi vide juste après.
**Cause (1)** : mesuré sur le PDF réel (`pdftotext -bbox`) que l'écart
vertical entre les 3 lignes du titre est NÉGATIF de -4,13pt (chevauchement
des bbox) — un gros titre d'affiche (police d'affichage 30-40pt) a très
souvent un interligne serré, voire négatif, entre ses lignes, contrairement
au corps de texte. Le seuil de tolérance au chevauchement, jusqu'ici FIXE à
-2pt (aussi bien dans la fusion des titres multi-lignes que dans la fusion
géométrique du correctif n° 30), rejetait ce chevauchement plus large et
coupait la fusion après chaque ligne — chacune restant assez courte pour
partir comme son propre "chapitre" vide.
**Cause (2)** : le titre du cours (`analysis.title`, envoyé par le backend)
est repris du TOUT PREMIER `chapter_title` détecté (`chapters[0].title`) —
mais ce même premier `chapter_title` est AUSSI poussé tel quel dans
`structured_content`, et le frontend ouvre systématiquement une nouvelle
diapositive "chapitre" pour CHAQUE `chapter_title` rencontré, sans jamais
vérifier qu'il s'agit déjà du titre affiché sur la diapositive d'intro.
**Correctif** : (1) la tolérance au chevauchement devient PROPORTIONNELLE à
la taille de police (`-max(2.0, line_h * 0.3)`) au lieu d'un seuil fixe, dans
la fusion des titres multi-lignes ET dans la fusion géométrique — un gros
titre d'affiche se refusionne désormais correctement en une seule entrée ; un
garde-fou de cohérence de graisse (`p_all_bold == all_bold`) est ajouté à la
fusion géométrique pour empêcher qu'un intitulé de section entièrement gras,
justement libéré par cette tolérance élargie, ne se fasse absorber par le
paragraphe NON gras qui le suit. (2) côté frontend
(`buildSlidesFromStructuredContent`), le TOUT PREMIER `chapter_title` du
document n'ouvre plus de nouvelle diapositive s'il correspond EXACTEMENT au
titre du cours déjà affiché sur l'intro — le contenu qui suit retombe alors
naturellement dans une diapositive "Introduction" par le mécanisme de repli
déjà existant (`ensureSlide`), sans dupliquer le titre. Un vrai "Chapitre 1"
dont le titre diffère du titre du cours continue de s'afficher normalement.
Vérifié par tests unitaires avec les coordonnées RÉELLES extraites du PDF
signalé (`pdftotext -bbox`) : le titre en 3 lignes (chevauchement -4,13pt) se
refusionne bien en un seul bloc au texte complet et dans l'ordre ; un
sous-titre gras réel du même document ("Les conséquences de la
fragmentation", écart -0,38pt avec le paragraphe suivant) n'est PAS absorbé
par ce paragraphe non gras ; deux lignes de corps de texte normales
adjacentes (données réelles) continuent de bien se refusionner
(non-régression).

### 32. Paragraphe sans sous-titre : sous-chapitre "Introduction" automatique
Signalé : quand un paragraphe n'a pas de sous-titre qui lui est propre (ex. le
tout premier paragraphe d'un chapitre/article, avant la première vraie
sous-section), il restait rattaché en vrac au CHAPITRE parent, sans aucun
titre de sous-section — ce qui, combiné au correctif n° 31, faisait qu'un
paragraphe orphelin donnait l'impression d'être "avalé" par le titre du
chapitre (ou par la prochaine vraie sous-section une fois celle-ci ouverte,
selon la mise en page).
**Règle demandée** : si un contenu arrive sans sous-titre alors qu'aucun
sous-titre n'a encore été trouvé dans le chapitre courant, créer un
sous-chapitre "Introduction" explicite (une seule fois par chapitre, pas une
par paragraphe orphelin) ; si un sous-titre a déjà été trouvé, le contenu
continue normalement de compléter CE sous-chapitre.
**Correctif** : nouvelle fonction `ensure_orphan_subchapter()` dans
`_build_structure_from_pages`, appelée par TOUTES les branches de contenu
(texte, image, formule, tableau, encadré) au lieu du simple repli
`current_sub or current_ch` d'avant : si aucun sous-chapitre n'est encore
ouvert dans le chapitre courant, elle en ouvre un titré "Introduction" et
pousse un `subchapter_title` explicite dans `structured_content` (visible et
vérifiable directement via Postman, pas seulement un repli d'affichage côté
frontend) ; sinon elle réutilise le sous-chapitre déjà ouvert. Chaque nouveau
VRAI chapitre (`ensure_chapter`) réinitialise ce mécanisme, donc chaque
chapitre reçoit sa propre "Introduction" si besoin, jamais une seule
partagée entre plusieurs chapitres.
Vérifié par tests unitaires (réimplémentation fidèle de la boucle de
construction) : le 1ᵉʳ paragraphe sans sous-titre du document signalé ouvre
bien "Introduction" ; les paragraphes suivants s'accumulent SOUS cette même
Introduction sans la dupliquer ; un vrai sous-titre ultérieur ("Les
conséquences de la fragmentation") prend normalement le relais ; un chapitre
suivi IMMÉDIATEMENT d'un vrai sous-titre (aucun paragraphe orphelin) ne
fabrique PAS d'Introduction inutile ; un document à 2 chapitres, chacun avec
son propre paragraphe orphelin, obtient bien 2 "Introduction" distinctes.

### 33. Lettrine (drop cap) et pied de page faussement promus en titre — contenu attribué à la mauvaise section
Signalé après le correctif n° 32 (le nouveau sous-chapitre "Introduction" était toujours absent, et le contenu restait attribué au titre de la section SUIVANTE plutôt qu'à sa propre section) : diagnostiqué en reconstruisant la page 1 du PDF signalé avec ses coordonnées RÉELLES (`pdftotext -bbox`), pas seulement par relecture du code.
**Cause n° 1 (lettrine)** : la page ouvre son premier paragraphe par une
LETTRINE — l'initiale du premier mot ("B" de "Bâties…") dessinée dans une
police ÉNORME (~65pt, plus grande même que le vrai titre de l'article à
36pt), une convention très répandue en mise en page magazine/édito. PyMuPDF
la renvoie comme sa PROPRE ligne, avec sa propre taille de police démesurée
→ sans garde-fou, elle était classée titre de chapitre à elle seule (le
signal de taille de `_line_tier` ne fait aucune distinction), réinitialisant
à tort le sous-chapitre en cours EN PLEIN MILIEU du texte introductif.
**Cause n° 2 (aggravante)** : la fusion géométrique du correctif n° 30
pouvait en plus "avaler" la ligne de taille NORMALE juste au-dessus de la
lettrine (ici la signature des auteurs) dès lors que l'écart vertical restait
petit et le gras concordait — la taille démesurée de la lettrine se
propageait alors à l'entrée fusionnée entière, qui devenait un chapitre
fantôme distinct.
**Cause n° 3 (pied de page)** : le pied de page court et en gras ("10
FINANCES & DÉVELOPPEMENT | Juin 2023") était lui aussi promu à tort en
sous-titre par le repli gras du correctif n° 28, interrompant une deuxième
fois le sous-chapitre en cours. Le mécanisme existant de retrait des
en-têtes/pieds de page répétés (`_strip_repeated_headers_footers`) ne
s'applique qu'à partir de 3 pages (une répétition ne peut pas être détectée
sur un échantillon plus petit) — un article de 1 ou 2 pages n'en bénéficiait
donc jamais.
Ces réinitialisations en cascade (chapitre fantôme "signature+lettrine", puis
sous-titre fantôme "pied de page") expliquaient le symptôme rapporté : le
contenu d'une section semblait attribué au titre de la section SUIVANTE,
chaque fausse coupure décalant d'un cran l'association titre/contenu.
**Correctif** : (1) `_line_tier` ignore désormais toute ligne d'UN SEUL
caractère, quelle que soit sa taille — jamais un titre légitime, presque
toujours une lettrine. (2) Garde-fou de COHÉRENCE DE TAILLE (ratio maximum
1,8×) ajouté à la fois à la fusion géométrique et à la fusion des titres
multi-lignes : deux lignes ne fusionnent plus si leurs tailles de police
diffèrent trop, même si l'écart vertical et le gras concordent. (3) Nouvelle
fonction `_is_page_margin_line` : une ligne courte entièrement située dans
les 5 % supérieurs OU inférieurs de la hauteur de page est retirée du flux
AVANT toute analyse de taille/gras — généralise le retrait des en-têtes/
pieds de page à un document de N'IMPORTE QUELLE longueur (une seule
occurrence suffit, la POSITION dans la marge étant le signal, indépendamment
de toute répétition inter-pages), là où le mécanisme existant exigeait 3
pages minimum.
Vérifié par tests unitaires utilisant les coordonnées RÉELLES du PDF
signalé : la lettrine "B" (65pt) n'est jamais promue en titre ; le garde-fou
de ratio de taille empêche bien la signature des auteurs d'être avalée par la
lettrine ; le pied de page réel (95,9 % de la hauteur de page) et le running
header de la page 2 (3,1-5,0 %) sont détectés comme marge, tandis que la
dernière ligne d'un VRAI paragraphe sur la même page (94,3 %, sous le seuil)
n'est jamais retirée à tort.

### 34. Lettrine jamais recollée au mot qu'elle ouvre + chapô italique promu à tort en sous-titre (l'"Introduction" automatique restait absente)
Signalé après le correctif n° 33 : le contenu remonté par Postman montrait deux problèmes encore présents sur le même article. D'abord le paragraphe d'ouverture affichait littéralement `"B\nâties sur les cendres…"` (avec un retour à la ligne) au lieu de `"Bâties sur les cendres…"` — la lettrine ne créait plus de faux chapitre (correctif n° 33), mais restait un fragment à part, jamais recollée au reste du mot qu'elle commence. Ensuite, `subchapters[0].title` n'était toujours PAS "Introduction" comme demandé, mais le texte d'un paragraphe d'accroche italique placé juste sous le titre.
**Cause n° 1 (lettrine jamais recollée)** : le garde-fou de cohérence de taille du correctif n° 33 (ratio maximum 1,8×) bloque à raison la fusion ARRIÈRE lettrine←signature (qui gonflait à tort la taille de l'entrée fusionnée), mais bloque par la même occasion la fusion AVANT lettrine→suite-du-mot, pourtant légitime : "B" (65pt) et "âties…" (10pt) ont un ratio bien supérieur à 1,8×, donc jamais fusionnés, et le mot restait coupé en deux paragraphes distincts.
**Cause n° 2 (chapô italique)** : reconstitution de la géométrie et de la police RÉELLES de la page 1 (`pdftotext -bbox` + `pdftohtml -xml` pour la police exacte) : le chapô ("L'architecture du commerce international doit toutefois s'adapter à un monde en mutation rapide") a une taille intermédiaire (~1,23× le corps, dans la fenêtre 1,15×-1,45× qui déclenche `_line_tier`) et est ENTIÈREMENT en italique, jamais en gras (police HKUBWT+VectoraLTStd en italique). Le vrai sous-titre du même article ("Les conséquences de la fragmentation", plus loin dans le texte) est lui en gras, jamais en italique (police GHKVIV+VectoraLTStd-Black) — `_line_tier` ne faisait jusqu'ici aucune différence entre les deux, seule la taille comptait, donc le chapô était promu sous-titre au même titre qu'une vraie section, devenant le titre de la première sous-section et empêchant la génération de l'"Introduction" automatique du correctif n° 32.
**Correctif** : (1) cas particulier de fusion SANS ESPACE dans `_parse_lines` : une lettrine (lettre seule, taille ≥ 1,45× le corps) suivie d'un texte qui commence par une MINUSCULE est désormais toujours recollée à ce texte (c'est la suite du même mot, jamais un nouveau mot), en conservant la taille/le gras du texte qui suit — jamais ceux, démesurés, de la lettrine — pour que l'entrée reconstituée reste bien traitée comme du corps de texte. Ce cas est vérifié EN PREMIER, avant le garde-fou de ratio de taille (qui continue de bloquer la fusion ARRIÈRE lettrine←signature). (2) `_line_tier` reçoit désormais un signal `all_italic` (bit 2 du flag PyMuPDF, propagé de bout en bout comme `all_bold`) : une ligne de taille intermédiaire (1,15×-1,45×) qui est ENTIÈREMENT en italique et JAMAIS en gras n'est plus jamais promue en sous-titre — un chapô/résumé d'accroche italique, convention magazine très répandue, n'est pas une section.
**Vérifié** par 8 nouveaux tests utilisant les données RÉELLES du PDF signalé (bbox + police extraites du flux) : la lettrine et la suite du mot fusionnent en un seul bloc SANS espace, avec la taille normale conservée ; la chaîne complète signature+lettrine+suite garde la signature séparée mais recolle bien la lettrine ; le chapô italique de taille intermédiaire n'est plus promu sous-titre alors qu'un sous-titre gras (même taille) ou un sous-titre italique-ET-gras le resteraient ; test d'intégration bout en bout confirmant que `subchapters[0].title` redevient bien "Introduction" avec le chapô inclus dans son contenu.

### 35. Tri final par colonne : sous-titre étroit forcé en tête de page, décalant TITRE et CONTENU d'un cran sur tout le document
Signalé via Postman (JSON réel) après le correctif n° 34, avec le texte intégral des paragraphes 1 et 2 fournis par l'utilisateur pour comparaison exacte : `subchapters[1].title` = "Les conséquences de la fragmentation" (le titre du paragraphe 2) mais `.content` = l'intégralité du paragraphe 1, et `subchapters[2].title` = "Les possibilités de coopération" (titre du paragraphe 3) avec `.content` = le paragraphe 2 — chaque sous-chapitre affichait le titre de la section SUIVANTE avec le contenu de la section COURANTE. Le chapô ressortait en plus injecté en plein milieu du paragraphe 1, entre deux phrases sans rapport.
**Diagnostic** : reconstitution de la géométrie RÉELLE des 46 lignes de la page 1 (`pdftotext -bbox`, colonnes séparées par leur position x) et exécution de la VRAIE fonction `_detect_columns` sur ces données : le split obtenu tombe à x = 192, largement à GAUCHE de la gouttière visuelle réelle (~290) — comportement attendu et documenté (correctif n° 29, "mathématiquement sûr pour un classement par CENTRE", pas besoin de coïncider avec la gouttière). Le tri final de `_parse_lines`, lui, classait à tort : (1) TOUT niveau ≥ 1 (donc aussi un sous-titre) en position "avant les deux colonnes" SANS vérifier sa largeur réelle — un sous-titre étroit posé au MILIEU d'une colonne (ex. "Les conséquences de la fragmentation", 222pt de large sur une page de 576pt, positionné à mi-hauteur de la colonne DROITE) se retrouvait donc placé avant même le contenu de la colonne GAUCHE qui le précède géométriquement, capturant tout le contenu de la section EN COURS sous son propre titre, et décalant d'un cran l'association titre/contenu pour tout le reste du document ; (2) TOUT élément de niveau 0 par son seul CENTRE horizontal, y compris quand sa largeur réelle déborde une colonne — le chapô fusionné (correctif n° 34, bloc large de x=45 à x=458, centre à 251,9) tombait alors du mauvais côté du split à 192 (calculé pour du texte confiné à une SEULE colonne, jamais garanti pour un élément qui déborde), et se retrouvait trié APRÈS toute la colonne gauche au lieu d'avant les deux colonnes.
**Correctif** : le tri final ne force plus en tête (position -1, avant les deux colonnes) que les éléments réellement PLEINE LARGEUR (même seuil que le tri précoce `_raw_col_key`, ratio > 0,55 de la largeur de page) — quel que soit leur niveau — ainsi que les titres de CHAPITRE (niveau 1) par sécurité, garantie déjà établie au correctif n° 22. Un sous-titre étroit ou un élément de corps large restent désormais correctement rangés selon leur position géométrique réelle : dans leur colonne, triés par leur position verticale, comme le reste du texte.
**Vérifié** par une simulation complète bout en bout sur les coordonnées RÉELLES de `georgieva.pdf` (page 1 entière, 46 lignes, colonnes détectées par la vraie fonction) : reproduction exacte de l'ancien bug (sous-titre projeté en tête, chapô injecté en milieu de page) avec l'ancien tri, puis confirmation du nouvel ordre correct (chapô juste après le titre, "Premièrement…" de la fin de colonne gauche suivi de "division internationale…" en début de colonne droite, sous-titre replacé exactement entre la fin du paragraphe 1 et le début du paragraphe 2) et de la structure finale qui en résulte (`subchapters[0].title` = "Introduction" contenant bien le chapô et la lettrine, "Les conséquences de la fragmentation" n'apparaissant qu'après la fin réelle du paragraphe 1).

### 36. Signature d'auteurs promue à tort en sous-titre — sous-chapitre vide avant "Introduction"
Confirmé par un JSON Postman réel (`georgieva-4381f825.pdf`, correctifs n° 34 et 35 déjà actifs) fourni par l'utilisateur avec le texte intégral du PDF pour comparaison : `subchapters[0].title` = "Kristalina Georgieva et Ngozi Okonjo-Iweala" avec `.content` = "" (vide), à la place de "Introduction" — la signature des auteurs, placée sous le titre et le chapô, était classée sous-titre à elle seule et aussitôt supplantée par le vrai sous-titre suivant, avant d'avoir reçu le moindre contenu.
**Cause** : la signature ("Kristalina Georgieva et Ngozi Okonjo-Iweala") est courte, entièrement en gras et ne se termine par aucune ponctuation de fin de phrase — exactement la forme attendue par le repli "sous-titre en gras à taille normale" du correctif n° 20 (conçu pour des intitulés académiques du type "2.1 Related Work"), qui ne fait aucune différence entre un véritable intitulé de section et une liste d'auteurs.
**Correctif** : nouvelle méthode `_looks_like_byline` — reconnaît le motif caractéristique d'une signature d'auteurs ("Prénom Nom et Prénom Nom") : une séquence de mots en Casse de Titre (chaque mot commence par une majuscule, ni TOUT EN MAJUSCULES ni casse de phrase normale), reliés par une conjonction ("et"/"and"/"&"). Une ligne sans conjonction ("Related Work") ou dont au moins un mot commence par une minuscule ("Les conséquences de la fragmentation") ne correspond jamais à ce motif. `_line_tier` exclut désormais ces lignes de toute promotion en sous-titre, que ce soit par le repli gras ou par la taille intermédiaire.
**Limite connue, documentée** : ce motif peut en théorie confondre un intitulé anglais à deux mots réellement relié par une conjonction (ex. "Introduction and Overview") avec une signature d'auteurs — cas jugé nettement plus rare qu'une signature d'auteurs sous un titre d'article, et sans impact sur les documents français (majorité des cours traités) où la conjonction "et" entre deux mots en Casse de Titre isolés reste peu courante hors contexte de signature.
**Vérifié** par 8 nouveaux tests : la signature réelle (taille normale ET taille intermédiaire mesurée) n'est plus jamais promue ; un vrai sous-titre gras sans conjonction (`"Les conséquences de la fragmentation"`) et un intitulé académique en Casse de Titre sans conjonction (`"Related Work"`) restent promus normalement ; test d'intégration confirmant que `subchapters[0].title` redevient "Introduction" avec la signature intégrée comme contenu normal, sans sous-chapitre vide.

### 37. `_assemble_elements` : un SECOND tri par colonne, indépendant et resté buggy, annulait silencieusement le correctif n° 35
Signalé via un nouveau JSON Postman réel (`georgieva.pdf`) APRÈS déploiement des correctifs n° 34/35/36 côté utilisateur : le sous-titre étroit toujours projeté en tête de page et le chapô toujours injecté en plein milieu d'un paragraphe — EXACTEMENT le même symptôme que le correctif n° 35, alors même que celui-ci avait été vérifié par simulation complète sur la géométrie réelle.
**Cause** : `_parse_lines` produit bien un ordre CORRECT après le correctif n° 35 (reconfirmé par simulation). Mais son résultat (`lines`) n'est pas directement celui utilisé par la suite du pipeline : sur toute page contenant au moins une image, un tableau, une formule ou un encadré, `_assemble_elements` fusionne ce texte déjà correctement ordonné avec ces éléments visuels, puis effectue son **propre** tri par colonne, avec sa **propre** fonction `col_idx` — une implémentation dupliquée de la même logique, développée indépendamment et jamais mise à jour en même temps que celle de `_parse_lines`. Elle forçait `kind == "heading"` (donc tout niveau ≥ 1, sans aucune vérification de largeur) en tête de page, et un élément de corps large (niveau 0, ex. le chapô déjà fusionné en un seul bloc par le correctif n° 34) restait classé par son seul centre horizontal — reproduisant très exactement, dans une fonction séparée, les deux causes déjà corrigées au correctif n° 35.
**Correctif** : `_assemble_elements` reçoit désormais la largeur réelle de chaque ligne de texte (`width`, déjà calculée dans `_parse_lines`) ainsi que la largeur de la page (nouveau paramètre `page_width`), et sa fonction `col_idx` applique la MÊME règle que celle de `_parse_lines` : passage en tête uniquement pour un élément réellement pleine largeur (ratio > 0,55) ou un titre de chapitre (niveau 1) ; tout sous-titre étroit ou élément de corps large reste rangé dans sa colonne, trié par sa position verticale réelle.
**Leçon retenue** : deux implémentations indépendantes de la même règle de tri, dans deux fonctions différentes du même fichier, peuvent diverger silencieusement — un correctif appliqué à l'une sans vérifier l'autre laisse le bug intact sur tout chemin qui emprunte la seconde. Documenté explicitement en commentaire dans les deux fonctions pour éviter la récidive.
**Vérifié** par une extension de la simulation du correctif n° 35 : reproduction exacte du bug avec l'ancienne fonction `col_idx` de `_assemble_elements` (sous-titre en position 2, chapô à la frontière colonne 0/colonne 1, identique à ce qui a été observé en production), puis confirmation de l'ordre correct avec la nouvelle version (chapô juste après le titre, sous-titre replacé entre la fin réelle du paragraphe 1 et le début du paragraphe 2).

### 38. Images à masque de transparence (SMask) extraites avec un fond NOIR au lieu de blanc/transparent
Signalé via 3 captures d'écran réelles (`DevOps 3 - Livraison continue_Docker.pdf`) : tous les logos (ESPRIT, Conférence des Grandes Écoles, EUR-ACE, bandeau décoratif de triangles, logo Docker) s'affichaient avec un rectangle de fond entièrement NOIR au lieu de leur fond blanc/transparent d'origine, alors que l'extraction elle-même (position, taille) était correcte.
**Cause** : confirmée par extraction réelle des images du PDF (`pdfimages -list` puis inspection pixel par pixel) — la quasi-totalité des logos du document stockent leur transparence via un objet séparé "SMask" (masque de transparence en niveaux de gris) associé à l'image couleur de base. Le plan couleur de base, LUI, contient des pixels NOIRS (confirmé : coin de l'image = RGB(0,0,0)) aux endroits censés être transparents — c'est un usage standard des exporteurs PowerPoint/Illustrator, qui ne stockent aucune information visuelle utile dans le plan couleur là où le masque doit de toute façon le cacher. `doc.extract_image(xref)`, utilisé par `_extract_page_images`, ignore purement et simplement ce SMask et écrit le plan couleur brut tel quel sur disque : sans recomposition, le logo apparaît donc avec un fond noir.
**Correctif** : `_extract_page_images` récupère désormais le xref du SMask associé à chaque image (`img_info[1]`, déjà fourni par `page.get_images(full=True)` mais jusqu'ici ignoré). Quand un SMask existe, l'image de base est convertie en RGB sans alpha puis recomposée avec `fitz.Pixmap(base_pix, mask_pix)` (ajoute le masque comme canal alpha) ; le résultat RGBA est aplati sur un fond BLANC via PIL (`Image.paste` avec le canal alpha comme masque) et sauvegardé en PNG, remplaçant les octets bruts avant les vérifications existantes (taille minimale, détection d'image quasi uniforme). En cas d'échec de la recomposition (dimensions incompatibles, colorspace inattendu), repli silencieux sur les octets bruts plutôt que de faire échouer toute l'extraction de la page.
**Vérifié** sur le vrai logo ESPRIT du PDF fourni : extraction du plan de base (fond noir confirmé, pixels de coin (0,0,0)) et du SMask (masque à 0 au même endroit, 255 sur le logo visible), recomposition manuelle reproduisant exactement la logique du correctif -> logo obtenu avec un fond blanc propre, texte et filet rouge intacts. `py_compile` OK sur les 4 fichiers du service.

### 39. Titre en 2 lignes à interligne très serré jamais fusionné — sous-chapitre fantôme vide ("Chapitre 3 :")
Signalé via capture d'écran réelle du Slide Studio (`DevOps 3 - Livraison continue_Docker.pdf`) : la diapositive "chapitre" affichait bien le titre "La livraison continue – Docker" mais SANS son préfixe "Chapitre 3 :", et un sous-chapitre séparé, totalement vide (aucun contenu, aucune image), intitulé littéralement "Chapitre 3 :" apparaissait isolé plus loin dans le diaporama (slide 4 sur 12).
**Cause** : confirmée par extraction des coordonnées réelles du PDF (`pdftotext -bbox`, page 1) — "Chapitre 3 :" et "La livraison continue - Docker" sont bien deux lignes de MÊME taille de police (42pt, police Cairo-Light identique), donc du même palier de titre, et devraient fusionner en un seul titre par la boucle de fusion multi-lignes. Mais leur chevauchement de bbox réel mesuré est de -18,85pt (interligne du gabarit PowerPoint très serré, en overlap net des ascendantes/descendantes), alors que le seuil de tolérance existant (`-max(2, taille_police × 0,3)` = -12,6pt pour une police à 42pt) le rejette de justesse. Les deux lignes restaient donc deux titres distincts : l'une devenait le titre de chapitre affiché (amputé de son préfixe), l'autre restait un titre de niveau 1 orphelin sans aucun contenu suivant à absorber -> sous-chapitre vide.
**Correctif** : ajout d'un second critère, en complément (OR) du test de chevauchement existant — basé sur le PAS DE LIGNE (distance haut-à-haut entre les deux lignes) plutôt que sur le chevauchement des bbox : `pitch = bbox_haut_courant − bbox_haut_précédent`, accepté si `0 < pitch ≤ 1,6 × taille_police`. Cette mesure est plus stable que le chevauchement de bbox, qui varie fortement d'une police à l'autre selon la générosité de ses ascendantes/descendantes, alors que le pas de ligne reflète directement l'interligne réel du document. Le test de chevauchement existant reste inchangé et continue de s'appliquer en premier (aucune régression possible : le nouveau critère ne fait qu'AJOUTER des cas acceptés, jamais en retirer).
**Vérifié** par 2 nouveaux tests avec les coordonnées RÉELLES du PDF (chevauchement -18,85pt, pas de ligne 33,62pt, taille 42pt) : le titre "Chapitre 3 :" / "La livraison continue - Docker" fusionne désormais bien en un seul bloc "Chapitre 3 : La livraison continue - Docker" ; test de non-régression confirmant que deux titres du même palier mais normalement espacés (pas de ligne très supérieur à 1,6× la taille de police) restent bien deux blocs séparés. Non-régression complète de la suite existante (87 vérifications, y compris le titre magazine 3 lignes du correctif n° 23, qui reste géré par le test de chevauchement d'origine). `py_compile` OK.

### 40. Titre de section entièrement avalé par un encadré/boîte colorée détecté sous lui — sections entières fondues ensemble
Signalé via un JSON Postman réel (`DevOps 3 - Livraison continue_Docker.pdf`, 23 pages) : le sous-chapitre "La livraison continue - Docker" contenait, à lui seul, tout le contenu textuel des pages 1 à 8 (plan du cours, définitions de la virtualisation, avantages/inconvénients des VMs…), sans aucune limite de sous-chapitre entre ces sections pourtant clairement distinctes dans le PDF d'origine.
**Cause** : confirmée par extraction des polices et coordonnées réelles du PDF (`pdftohtml -xml`, pages 5 à 8) — les titres de section "La virtualisation" et "La Virtualisation lourde" (police 72pt, rouge, en gras) sont bel et bien présents dans la couche texte du PDF, mais totalement ABSENTS du contenu extrait, ni comme titre ni fondus dans un paragraphe voisin : ils ont purement et simplement disparu. `_parse_lines` retire du flux toute ligne dont le CENTRE tombe dans une `box_regions` (encadré/boîte colorée déjà recadrée en image ailleurs), sans aucune exception pour les titres. Or `_detect_box_regions` repère toute forme colorée dont la largeur fait 15 à 97 % de la page et la hauteur 2 à 80 % de la page — un bandeau ou rectangle décoratif coloré derrière un gros titre de section correspond exactement à ces critères géométriques. Le titre se faisait donc classer comme faisant partie d'une "boîte" et disparaissait du flux, sans même la garantie d'apparaître dans l'image recadrée correspondante (le recadrage peut lui-même être rejeté comme quasi uniforme par `_is_near_flat_crop`, auquel cas le titre n'existe plus nulle part en sortie, ni en texte ni en image).
**Correctif** : la taille de police dominante de la ligne est désormais calculée AVANT le test d'exclusion (au lieu d'après), et l'exclusion par boîte colorée ne s'applique plus qu'aux lignes de taille NORMALE (< 1,45× le corps, le même seuil que le palier 1 de `_line_tier`). Un titre reste donc toujours visible dans le flux de sortie, qu'il soit ou non superposé à un encadré/bandeau coloré — au pire dupliqué avec l'image du bandeau, jamais perdu. Le contenu normal d'un VRAI encadré-callout (corps de texte à taille normale à l'intérieur d'une boîte, cas d'usage d'origine de ce mécanisme) continue d'être exclu du flux comme avant, puisqu'il reste sous le seuil de taille de titre.
**Limite de vérification** : ce correctif est fondé sur une lecture précise du code (`_bbox_in_regions`, `_detect_box_regions`, `_parse_lines`) et sur la géométrie/police RÉELLES extraites du PDF fourni (titres 72pt confirmés présents dans la couche texte, absents en sortie), mais n'a pas pu être rejoué avec PyMuPDF réel (non disponible hors-ligne dans l'environnement de vérification) — contrairement aux correctifs précédents de cette session. 3 tests logiques ajoutés reproduisent fidèlement la condition d'exclusion corrigée (titre dans une boîte colorée : plus jamais exclu ; corps de texte normal dans le même encadré : toujours exclu ; titre hors de toute boîte : jamais exclu, comme avant). `py_compile` OK.
**MISE À JOUR — diagnostic corrigé au correctif n° 41** : la cause réelle de la disparition de ces titres n'était PAS l'encadré coloré, mais le filtre de marge de page (`_is_page_margin_line`), comme l'établit le correctif n° 41 avec des mesures qui expliquent l'intégralité des cas observés — y compris pourquoi le titre « DevOps » de la page de garde, lui, survivait. Le présent correctif n° 40 reste en place et conserve sa valeur propre : un titre ne doit jamais pouvoir être avalé par un encadré qu'il surplombe. Mais il n'est pas ce qui réparait le symptôme signalé.

### 41. VRAIE cause des grands titres disparus : le filtre de marge de page mangeait les titres de diapositive
Signalé par l'utilisateur (« il ignore certains grands titres et après il place les sous-titres d'une façon incorrecte »), après que le correctif n° 40 eut visé la mauvaise cause.
**Cause** : `_is_page_margin_line` retire du flux toute ligne courte dont la bbox touche les 5 % extrêmes (haut ou bas) de la page — un filtre calibré sur une mise en page MAGAZINE PORTRAIT (georgieva.pdf, 774 pt de haut : 5 % = 38,7 pt, alors que le corps du texte y commence vers 46 pt, donc jamais dans la bande). Sur un cours au format DIAPOSITIVE PAYSAGE (960 × 540 pt), cette même règle ne réserve plus que 27 pt : or le titre d'une diapositive, placé tout en haut du gabarit, commence typiquement vers 16 pt. Mesures réelles sur `DevOps 3 - Livraison continue_Docker.pdf` : « La virtualisation » et « La Virtualisation lourde » (72 pt, rouge) ont y0 = 16 pt → dans la bande → supprimés comme s'il s'agissait d'un numéro de page. Le titre « DevOps » de la page de garde, lui placé au MILIEU de la page (y0 = 236 pt), échappait au filtre : c'est précisément ce qui explique que seuls CERTAINS grands titres disparaissaient. Et comme la limite de section disparaissait avec le titre, tout le contenu suivant restait rattaché au sous-chapitre précédent, d'où des sous-titres apparemment « mal placés ».
**Correctif** : un élément de MOBILIER de page — numéro, nom de module, copyright, running header — n'est jamais composé dans une police plus grande que le corps du texte. C'est ce qui le distingue d'un titre, indépendamment de l'orientation et du gabarit. `_is_page_margin_line` reçoit donc désormais la taille de police dominante de la ligne et celle du corps, et refuse de classer comme marge toute ligne dépassant 1,15× le corps (même seuil que le palier 2 de `_line_tier`). Les deux appelants (`_parse_lines` et `_page_lines_with_bbox`) transmettent ces tailles.
**Vérifié** par 7 tests sur géométrie réelle : reproduction du bug avec l'ancienne signature, disparition du bug avec la nouvelle, et non-régression de tous les cas de mobilier réellement mesurés (pied de page magazine à 95,9 % de la hauteur, running header à 3,1 %, numéro de page 24 pt et mention de copyright 18 pt de la diapositive, ligne de corps à 94,3 % jamais retirée).

### 42. Deuxième voie de disparition d'un titre : suppression comme en-tête répété
**Cause** : `_strip_repeated_headers_footers` supprime toute ligne figurant parmi les 3 premières ou 3 dernières d'au moins `max(3 ; 40 % des pages)` pages. Un intitulé de section revient légitimement en tête de plusieurs diapositives consécutives (« La Virtualisation lourde » sur 3 pages d'affilée dans le PDF fourni). Sur un cours COURT, ce seuil tombe à 3 pages : le vrai titre était alors supprimé, fusionnant silencieusement plusieurs sections. Le garde-fou existant (`_looks_like_content`) ne protège que les lignes de plus de 6 mots terminées par une ponctuation — donc jamais un titre.
**Correctif** : les textes reconnus comme TITRES par l'analyse de mise en page sont désormais exclus du repérage de mobilier, quelle que soit leur répétition. La comparaison se fait sur les formes préfixées `#`/`##` telles que produites par `_text_from_lines`, sans quoi le garde-fou n'aurait jamais reconnu une ligne de titre.

### 43. Hiérarchie incohérente : le niveau d'un titre dépendait de la page où il se trouvait
Signalé par l'utilisateur (« il place les sous-titres d'une façon incorrecte »).
**Cause** : `_line_tier` décide du niveau en comparant la taille de la ligne au corps de texte, avec des seuils fixes (1,45× pour un chapitre, 1,15× pour un sous-chapitre). Or le corps de référence est recalé PAR PAGE dès qu'un gabarit s'écarte de plus de 40 % du reste du document. Conséquence : une même taille de police — donc un même style visuel de titre, joué par le même gabarit — pouvait ressortir en chapitre sur une page et en sous-chapitre sur une autre, ce qui rattachait les sous-titres suivants au mauvais parent.
**Correctif** : nouvelle méthode `_global_heading_levels`, qui classe UNE SEULE FOIS, sur l'ensemble du document, les tailles de police atteignant le seuil de titre : la plus grande devient le niveau 1, toutes les autres le niveau 2. Ce classement est appliqué dans `_parse_lines` UNIQUEMENT aux lignes que `_line_tier` a déjà reconnues comme titres — tous ses garde-fous (puce agrandie, lettrine, signature d'auteurs, chapô en italique) restent donc prioritaires, et aucun corps de texte ne peut être promu. La hiérarchie devient monotone par construction : un titre visuellement plus grand ne peut jamais se retrouver à un niveau plus profond qu'un titre plus petit.
**Vérifié** par 8 tests, dont la non-régression complète de georgieva.pdf (titre de couverture 36 pt toujours niveau 1 ; intertitre gras à taille de corps, promu par le repli gras, conserve son niveau 2 puisque sa taille n'entre pas dans le classement).

### 44. La normalisation Unicode NFKC détruisait toute la notation scientifique
**Cause** : `TextCleaner.clean` appliquait `unicodedata.normalize("NFKC", …)` au texte de TOUT le document. NFKC applique les équivalences dites « de compatibilité », qui écrasent des caractères porteurs de sens. Mesuré : `x² + y² = z²` → `x2 + y2 = z2` ; `H₂O` → `H2O` ; `10⁻⁶` → `10−6` ; `ℝ ℕ 𝔼` → `R N E` ; `½` → `1⁄2`. Pour un cours scientifique — et plus encore pour la génération de quiz à partir de ce texte — ces pertes produisent des énoncés faux.
**Correctif** : passage à NFC (composition CANONIQUE, sans perte de sens : elle ne fait que recombiner les accents décomposés), complété par une table de remplacement CIBLÉE reprenant les seuls apports souhaitables de NFKC — ligatures typographiques (ﬁ → fi), espaces exotiques (insécable, fine, cadratin → espace simple), caractères invisibles (largeur nulle, marques de direction, BOM) — plus une table de correspondance pour les glyphes de puce de la zone d'usage privé (Wingdings/Symbol embarqués par PowerPoint), ramenés sur leur équivalent Unicode standard au lieu de s'afficher en « tofu ».
**Vérifié** par 10 tests portant sur le FICHIER RÉELLEMENT LIVRÉ (`app/services/text_cleaner.py` est chargé directement par la suite de tests, ce module n'ayant aucune dépendance au projet) : exposants, indices, exposant négatif, lettres d'ensembles, fractions, opérateurs et lettres grecques tous préservés ; ligatures, espaces insécables, caractères invisibles et composition des accents toujours traités comme avant.

### 45. Filtrage des images : la définition en pixels ne dit rien de l'importance
**Cause** : une image était retenue si sa source faisait au moins 80 × 80 pixels. Ce critère se trompe dans les DEUX sens : une icône très définie affichée en 14 × 14 pt était conservée comme une figure de cours, tandis qu'une capture d'écran peu définie mais étirée sur un quart de diapositive pouvait être écartée. Mesuré sur le PDF fourni : le bandeau décoratif du bas de page est composé de milliers de pastilles de 8 × 8 pt affichés, toutes candidates à l'extraction.
**Correctif** : le critère principal devient la taille à laquelle l'image est RÉELLEMENT AFFICHÉE sur la page (nouvelle méthode `_image_render_rect`, qui retient la plus grande occurrence quand une image est placée plusieurs fois). Trois seuils explicites et documentés, désormais réglables dans `config.py` sans toucher au code : `min_image_render_pt` (48 pt de côté minimum, ≈ 1,7 cm), `min_image_page_ratio` (1,2 % de la surface de la page) et `max_image_aspect_ratio` (10, pour écarter filets et bandeaux). L'ancien critère sur les pixels source reste utilisé en repli quand la position d'affichage est indisponible.
**Vérifié** par 10 tests sur les dimensions d'affichage RÉELLES extraites du PDF (pastille décorative 8 × 8 pt écartée, figure principale 556 × 323 pt conservée, schéma 543 × 379 pt conservé, icônes 44 × 44 pt écartées, vignette 97 × 52 pt écartée pour surface insuffisante, illustration 153 × 69 pt conservée), y compris les deux cas que l'ancien critère traitait à l'envers.

### 46. Vérification sur le pipeline RÉEL : script `verify_ocr.py`
Les correctifs de cette session ont été validés par une suite de tests autonome, faute de pouvoir exécuter PyMuPDF dans l'environnement de vérification. Cette limite a produit au moins un diagnostic erroné (voir la mise à jour du correctif n° 40). Un script `verify_ocr.py` est donc ajouté à la racine du service : il exécute le VRAI pipeline (`OCRService.extract_document`) sur un ou plusieurs PDF, puis relit le PDF d'origine pour comparer le résultat obtenu à la vérité terrain. Il contrôle automatiquement : (1) qu'aucune ligne composée à plus de 1,45× le corps n'a disparu du texte extrait, (2) qu'une même taille de police donne toujours le même niveau de titre, (3) qu'aucune image extraite n'a les quatre coins noirs (masque de transparence non appliqué), (4) que les caractères scientifiques présents dans le PDF survivent au nettoyage, et (5) il journalise le tri des images avec le critère décisif pour chacune, afin de pouvoir ajuster les seuils en connaissance de cause. La suite de tests autonome est par ailleurs déplacée dans le dépôt (`tests/test_pipeline_logic.py`, 142 vérifications) pour être versionnée avec le code.

### 47. Disposition côte à côte perdue : l'image quittait le regard du texte qu'elle illustre
Signalé par l'utilisateur : « je veux que tu laisses les images au même emplacement que le PDF original et l'écriture au même emplacement, dans le cas où il y a une image dans la diapositive ; dans les autres, tu continues comme d'habitude. »
**Cause** : le pipeline aplatit toute la page en un flux VERTICAL unique (colonne par colonne, puis haut → bas). Cet ordre est correct pour la lecture, mais il perd l'information de disposition : une image placée à DROITE d'un paragraphe se retrouvait au-dessus ou en dessous de lui, séparant le texte explicatif du schéma qu'il commente — alors que c'est précisément leur mise en regard qui porte le sens dans un cours.
**Correctif** : nouvelle méthode `_group_side_by_side`, appliquée en fin d'`_assemble_elements`. Elle regroupe en RANGÉES les éléments réellement côte à côte, en s'appuyant sur les dimensions RÉELLEMENT AFFICHÉES de chaque visuel (`_image_render_rect` pour les images raster, dimensions de la zone pour les figures/tableaux/encadrés recadrés), collectées dans un dictionnaire `render_sizes` transmis par `_extract_page_images` et `_crop_regions`. Une rangée n'est formée que si la géométrie l'établit sans ambiguïté : le texte doit chevaucher VERTICALEMENT l'image ET se trouver ENTIÈREMENT d'un seul côté de celle-ci. Dès qu'une ligne de la bande chevauche aussi l'image horizontalement (légende posée dessus, texte habillé autour), la mise en côte à côte est abandonnée pour cette image et l'empilement vertical est conservé — un rendu empilé reste lisible, un rendu faussement côte à côte, non. Les membres d'une rangée sont replacés de façon CONTIGUË dans le flux pour pouvoir être rendus ensemble. Chaque élément reçoit `layout_row`, `layout_col` et `layout_width` (part de largeur de page réellement occupée), propagés jusqu'au client via `TextBlock`. Une page sans image n'est jamais modifiée, conformément à la demande.
**Côté frontend** : le rendu d'un bloc est factorisé dans un `ng-template` réutilisable, et la diapositive parcourt désormais des RANGÉES (`buildRows`) plutôt qu'une liste plate : une rangée d'une seule colonne conserve exactement le rendu vertical historique, une rangée à plusieurs colonnes s'affiche en `flex` avec les proportions d'origine (et repasse en empilement sous 768 px de large).
**Vérifié** par 10 tests sur une géométrie de type page 5 du PDF fourni (titre au-dessus laissé en flux vertical, image + texte de droite regroupés, lignes de texte d'un même côté réunies dans une seule colonne, contiguïté des membres, texte situé sous le schéma non aspiré, proportions exactes) plus les deux garde-fous (texte chevauchant l'image, page sans image). Côté frontend, `tsc --noEmit` passe sans erreur sur l'ensemble du projet Angular et le gabarit modifié a été contrôlé (balises équilibrées, toutes les références de template résolues).

### 48. Un titre de diapositive restait seul sur une diapositive vide, son contenu partant sous un « Introduction » suivant
Signalé par l'utilisateur : « le titre seul dans un slide, et le contenu supposé dans ce slide il l'écrit dans le prochain avec un titre "Introduction" ».
**Cause** : conséquence directe du correctif n° 43. Chaque titre de diapositive devenant un chapitre cohérent au niveau 1, le sous-chapitre « Introduction » automatique du correctif n° 24 s'intercalait systématiquement entre le titre et son propre contenu. Ce mécanisme a pourtant sa raison d'être : il nomme la section d'ouverture d'un chapitre qui commence par du contenu AVANT son premier vrai sous-titre (cas d'un article : titre de couverture, chapô, puis premier intertitre). Mais il n'a de sens que s'il COEXISTE avec de vraies sous-sections, qu'il permet alors de distinguer — ce qui n'arrive jamais sur une diapositive, dont le titre est immédiatement suivi de son contenu sans autre sous-titre.
**Correctif** : nouvelle passe finale `_merge_lone_intro_subchapters`. Lorsqu'un sous-chapitre « Introduction » créé automatiquement se révèle être le SEUL sous-chapitre de son chapitre — il ne distingue donc rien de rien —, son contenu, ses points clés et ses images remontent dans le chapitre, et son bloc de titre est retiré du flux. Les sous-chapitres « Introduction » créés sont mémorisés à la volée avec leur parent et leur bloc, ce qui permet de les défaire avec précision sans jamais toucher à un chapitre possédant de vraies sous-sections.
**Vérifié** par 7 tests : cas diapositive (contenu, points clés et images remontés sous le titre d'origine, plus aucun sous-chapitre parasite, bloc de titre retiré du flux) et non-régression du cas article (« Introduction » conservée à l'identique lorsqu'elle coexiste avec une vraie sous-section, bloc de titre maintenu, contenu du chapitre non écrasé).

### 49. Taille et emplacement d'origine restitués : d'abord les visuels, puis le texte
Demandé par l'utilisateur en deux temps : « je veux que tu gardes la taille des images et leur emplacement comme dans le PDF uploadé », puis « maintenant qu'il met les images, je veux le texte aussi dans le même emplacement que celui dans le PDF original ».
**Cause** : la feuille de style ramenait TOUTE figure à une largeur de référence commune (`max-width: 680px`) et la recentrait (`margin: 0.6rem auto`), avec un commentaire explicite — « toutes les images à la même largeur d'affichage ». Le texte, de son côté, occupait systématiquement la pleine largeur du flux. Résultat : la hiérarchie visuelle du cours était écrasée (un petit pictogramme d'illustration prenait autant de place qu'un schéma pleine largeur), une image alignée à gauche se retrouvait au centre, et un paragraphe cantonné à la moitié droite de la diapositive s'étalait sur toute la largeur.
**Correctif** : le service mesure, pour chaque visuel ET chaque bloc de corps de texte, sa largeur et la position de son bord gauche, exprimées en FRACTIONS de la largeur de page (`layout_width`, `layout_left`). Le choix de la fraction plutôt que du point absolu est délibéré : une diapositive ne s'affiche jamais à la taille physique du PDF, seule une proportion reste fidèle quelle que soit la taille d'écran. `x` étant le CENTRE de l'élément aussi bien pour une ligne de texte (`_parse_lines`) que pour une image (`_image_xy_position`), le bord gauche se déduit de façon identique dans les deux cas. Côté client, largeur et marge gauche sont posées en ligne, en pourcentage de la diapositive.
**Quatre détails qui auraient fait échouer le rendu** : (1) un élément DÉJÀ dans une rangée côte à côte ne reçoit pas ce dimensionnement — sa colonne porte déjà la proportion d'origine, l'appliquer une seconde fois le rétrécirait deux fois ; (2) un visuel réellement collé au bord gauche doit recevoir `margin-left: 0` et non `null`, sinon la règle `margin: auto` le recentre malgré tout ; (3) la règle d'origine étant imbriquée (`.normal-slide .slide-flow .flow-figure`), une nouvelle règle moins spécifique aurait laissé les contraintes de largeur et de hauteur maximales s'appliquer : le sélecteur correctif reprend la même imbrication ; (4) pour une puce, la position mesurée dans le PDF exprime DÉJÀ le niveau d'imbrication — cumuler le retrait par niveau et la position réelle décalerait la puce deux fois, d'où une valeur de marge unique calculée par `listMargin`.
**Garde-fou de lisibilité** : la police d'une diapositive est plus grande que celle du PDF. Reprendre la largeur mesurée à l'identique enfermerait parfois un paragraphe dans une colonne beaucoup trop étroite (une ligne courte mesure peu de points dans le PDF, alors que le même texte rendu plus grand a besoin de place). Une largeur minimale (`MIN_TEXT_WIDTH_RATIO`, 30 % de la page) est donc garantie pour le texte, et aucun bloc ne peut dépasser le bord droit. Sous 768 px de large, tout reprend la pleine largeur — à cette taille, une image réduite à 20 % serait indéchiffrable et un paragraphe à 30 % illisible — le niveau d'imbrication des puces étant alors restitué par un retrait sobre.
**Périmètre** : conformément à la consigne initiale (« dans le cas où il y a une image dans le slide […] dans les autres tu continues comme d'habitude »), ce placement ne s'applique qu'aux pages comportant au moins un visuel ; une page de texte seul conserve la présentation pleine largeur, plus lisible.
**Limite de vérification** : l'environnement d'exécution étant tombé en cours de travail (une mise à jour Windows du 8 septembre empêchant l'accès aux fichiers depuis le bac à sable), ni `py_compile`, ni la suite de tests, ni `tsc` n'ont pu être relancés pour cette passe. Les modifications ont été relues et contrôlées manuellement (indentation, portée des variables, correspondance des noms de champs de bout en bout, chaîne de spécificité CSS, équilibrage des balises du gabarit), et la suite de tests n'a volontairement PAS été modifiée pour ne pas risquer de casser des vérifications qui passent. À confirmer par `python tests/test_pipeline_logic.py`, `tsc --noEmit` et `verify_ocr.py`.

### 50. Texte justifié éclaté mot par mot — un mot par ligne, en cascade, et une diapositive quasi vide
Signalé par capture d'écran : sur la diapositive « Introduction » du cours DevOps, la phrase « Recréent un serveur complet pour chaque application, y compris son propre système d'exploitation. » s'affichait à raison d'UN MOT PAR LIGNE, chaque mot décalé un peu plus à droite que le précédent — une cascade diagonale occupant une demi-page pour une seule phrase, le reste de la diapositive restant vide.
**Cause** : le texte de cette zone est JUSTIFIÉ. Pour aligner les deux bords, les espaces entre les mots sont étirés ; quand cet étirement devient important — cas courant d'une zone de texte étroite dans une diapositive PowerPoint — PyMuPDF ne renvoie plus une ligne mais une SUITE DE LIGNES d'un mot chacune, toutes sur la même ligne de base. Le JSON réel le confirmait déjà : onze blocs distincts (« Recréent », « un », « serveur », « complet »…), seule la DERNIÈRE ligne du paragraphe — non justifiée par définition — restant d'un seul bloc (« propre système d'exploitation. »). Ces fragments étaient donc traités comme onze paragraphes indépendants ; le placement de chaque bloc à sa position d'origine (correctif n° 49) a rendu le défaut spectaculaire, mais il préexistait : chacun de ces mots était aussi candidat au repli « sous-titre en gras » de `_line_tier`.
**Correctif** : nouvelle passe `_merge_justified_word_fragments`, appliquée juste après l'extraction et AVANT tout tri (l'index de bloc est tenu dans une liste parallèle à `raw`, que le tri par colonne désynchroniserait). Deux fragments ne sont recollés que s'ils partagent le même BLOC PyMuPDF, la même ligne de base, une taille de police du même ordre et un écart horizontal positif et plausible. L'appartenance au même bloc est le garde-fou déterminant : les colonnes voisines d'un article appartiennent toujours à des blocs distincts, donc leurs lignes de même hauteur ne peuvent jamais fusionner — ce qui permet d'être généreux sur l'écart toléré, puisque c'est précisément l'objet de la justification que de l'étirer. Un fragment porteur de son propre marqueur de liste n'est jamais absorbé : il ouvre une nouvelle puce, pas la suite d'une ligne.

### 51. Deux corrections dans la mise en côte à côte, révélées par le placement réel
**(a) Étendue horizontale du texte mal calculée** : `_group_side_by_side` traitait `x` comme le bord GAUCHE des lignes de texte. Or `_parse_lines` retient volontairement le CENTRE (et non le bord gauche) pour fiabiliser le classement en colonne — comme `_image_xy_position` pour les images. Toute l'étendue du texte était donc décalée d'une demi-largeur vers la droite, faussant les décisions de mise en côte à côte. Une fonction `horizontal_span` unique calcule désormais les deux bords, de façon identique pour un visuel et pour du texte, avec la bonne convention.
**(b) Deux visuels côte à côte ne formaient jamais une rangée** : seuls les couples image + texte étaient reconnus. Deux schémas placés l'un à côté de l'autre — comparaison « avant / après », très fréquente dans un cours (ici « Virtualisation Classique » et « Utilisation des Conteneurs ») — étaient donc empilés verticalement, chacun conservant sa largeur d'origine d'environ 40 % : la moitié de la diapositive restait vide, deux fois de suite. Les visuels sont maintenant des partenaires de rangée valides.
**(c) Colonnes déduites du chevauchement réel** : l'index de colonne était calculé en alternant selon la NATURE des éléments (image / texte), ce qui attribuait la même colonne à deux images voisines — donc de nouveau un empilement. Les colonnes sont désormais déduites du chevauchement horizontal réel : plusieurs lignes de texte superposées forment une seule colonne, deux schémas disjoints en forment deux.
**Limite de vérification** : l'environnement d'exécution reste inaccessible (mise à jour Windows du 8 septembre). Ni `py_compile`, ni la suite de tests, ni `tsc` n'ont pu être relancés. Conséquence importante et assumée : la COPIE de `_group_side_by_side` présente dans `tests/test_pipeline_logic.py` n'a pas pu être réalignée sur ces trois changements, et ses vérifications passent donc sans plus refléter le comportement réel. C'est exactement le piège du correctif n° 37 (deux implémentations de la même règle divergeant en silence) : un avertissement explicite a été inscrit dans le fichier de tests, à traiter en priorité dès que la suite peut être relancée.

### 52. Diapositives annotées de FLÈCHES : libellés opposés recollés en une phrase, et flèches prises pour des encadrés
Signalé par captures d'écran comparant le PDF d'origine et le résultat, sur des diapositives où des libellés sont reliés par des flèches à une capture d'écran commentée (`Résultat du build - Job Jenkins`, `Configuration d'un projet - Freestyle`).
**Cause (a) — libellés recollés** : la fusion des lignes de continuation (deux passes : la fusion géométrique de `_parse_lines` et la passe `merged_result`) exigeait que l'indentation ne DÉCROISSE pas, sans jamais borner son AUGMENTATION. Or une véritable ligne de continuation reprend au même bord gauche que la précédente, au retrait de première ligne ou au retrait pendant d'une puce près. Sur une diapositive annotée, les libellés sont dispersés autour de l'illustration : « Lancer un build », collé au bord gauche, et « Job réussi », à l'extrême droite au bout de sa flèche, se suivent dans l'ordre de lecture avec un écart vertical parfaitement normal. Le premier ne se terminant par aucune ponctuation, les deux étaient recollés en une phrase absurde — « Lancer un build Job réussi » — et l'annotation de droite disparaissait du cours.
**Correctif (a)** : l'écart d'indentation est désormais borné DES DEUX CÔTÉS dans les deux passes — au plus trois interlignes (ou 24 pt) de décalage vers la droite. Un retrait pendant reste accepté, un saut d'un bord à l'autre de la diapositive non.
**Cause (b) — flèches prises pour des encadrés** : `_detect_box_regions` annonçait dans sa propre docstring repérer les « encadrés colorés contenant du contenu », mais ne vérifiait jamais la présence de ce contenu. Une flèche est un tracé COLORÉ dont le rectangle englobant passe sans peine les filtres de dimensions : chacune produisait donc une fausse « image de cours » — un rectangle blanc contenant une unique flèche bleue — insérée en plein milieu du texte.
**Correctif (b)** : une zone colorée ne devient un encadré que si au moins une ligne de texte a son centre à l'intérieur (nouvelle méthode `_region_contains_text`, qui réutilise la détection d'appartenance déjà en place). Flèches, traits de séparation et cadres vides sont ainsi écartés, sans toucher aux encadrés-callouts réels, qui entourent par définition du texte.
**Reste à traiter, non corrigé faute de pouvoir exécuter le pipeline** : sur une diapositive à schéma SmartArt (`Configuration d'un projet - Pipeline`), chaque forme du schéma ressort comme une image distincte ET son texte apparaît une seconde fois en clair juste en dessous. Deux hypothèses restent à départager par une exécution réelle : soit PowerPoint a embarqué le schéma en image raster tout en conservant sa couche texte (il faudrait alors exclure du flux le texte contenu dans l'emprise de l'image), soit le schéma est fragmenté en autant d'encadrés que de formes (il faudrait alors les regrouper en une seule figure). Le diagnostic à l'aveugle a déjà produit une erreur dans cette session (correctif n° 40) et cette zone du code — le regroupement de régions — est celle qui a historiquement causé les pires régressions du projet : aucune modification ne sera faite avant d'avoir vu une exécution.
**Limite de vérification** : environnement d'exécution toujours inaccessible (mise à jour Windows du 8 septembre). Ni `py_compile`, ni la suite de tests, ni `tsc` relancés ; aucun test ajouté pour ces deux correctifs, pour ne pas introduire de code non exécuté dans une suite qui passe.

### 53. Planche annotée de flèches recadrée en UNE SEULE image
Suite du correctif n° 52, validé par l'utilisateur : les libellés ne sont plus recollés entre eux et les fausses images de flèches ont disparu, mais « il les met [les libellés], il ne met pas les flèches pour pointer sur la partie correspondante ». Constat juste : sans la flèche, « Lancer un build » ou « Job réussi » ne désignent plus rien. Demande explicite — extraire l'ensemble « en tant qu'image complète, pas image et texte sans les flèches ».
**Analyse** : l'information portée par une flèche est purement graphique. Ni le texte extrait, ni l'illustration recadrée séparément ne peuvent la restituer : c'est le LIEN entre les deux qui fait le sens pédagogique. Une planche annotée n'est donc pas décomposable — illustration, flèches et libellés forment un tout.
**Correctif** : nouveau détecteur `_detect_arrow_annotated_regions`. Il reconnaît les flèches par un signal simple et robuste — une flèche d'annotation est DIAGONALE (elle relie deux points qui ne partagent ni horizontale ni verticale), là où les traits de décor, filets de séparation et soulignements sont strictement horizontaux ou verticaux ; la diagonale est cherchée dans les segments du tracé, pas dans son rectangle englobant. Plusieurs flèches sont exigées sur la page (`min_arrows_for_annotation`, 2 par défaut) : une forme diagonale isolée peut n'être qu'un décor. La zone renvoyée est l'union des flèches, des illustrations qu'elles touchent et des libellés qui leur sont reliés. Elle rejoint les régions « figure » du pipeline, ce qui suffit à obtenir tout le comportement voulu sans autre intervention : recadrage en une seule image, retrait du flux du texte qu'elle contient (il est déjà dans l'image), et élimination automatique des encadrés plus petits qu'elle contient par `_drop_contained_regions`.
**Garde-fous** : une image quasi pleine page est un fond de gabarit et non le sujet de l'annotation — l'inclure étendrait la zone à toute la diapositive, titre compris ; une zone dérisoire ou couvrant plus de 92 % de la page est rejetée (signe d'une mauvaise identification des flèches). Par ailleurs, une illustration désormais contenue dans une zone recadrée en bloc n'est plus réextraite séparément (nouveau paramètre `skip_regions` d'`_extract_page_images`) : sans cela, la même capture d'écran apparaissait deux fois — une fois dans la planche complète, une fois isolée. Le comportement est désactivable par `group_arrow_annotations`.
**Limite de vérification** : identique aux deux correctifs précédents — environnement d'exécution inaccessible, donc aucune exécution ni test ajouté. Ce correctif touche la détection de régions, la zone la plus sensible du pipeline : à valider sur le cours Jenkins avant d'aller plus loin.

### 54. Le cours s'intitulait « Introduction », son vrai titre relégué au contenu de la première diapositive
Signalé par l'utilisateur, avec demande d'afficher le titre « avec un design sympathique avant la première slide ».
**Cause** : sur une page de garde, les visuels (logos, bandeau, illustration de couverture) précèdent presque toujours le titre dans l'ordre de lecture. Le premier visuel rencontré déclenchait `ensure_orphan_subchapter`, qui crée un chapitre « Introduction » faute de chapitre courant. Ce chapitre fabriqué devenait donc le PREMIER du cours — et le titre du cours étant défini comme `chapters[0].title`, tout le cours s'intitulait « Introduction ». Son vrai titre, rencontré quelques lignes plus bas, n'était plus qu'un chapitre parmi d'autres, dont le contenu de page de garde s'affichait sous une diapositive « Introduction ».
**Correctif (racine)** : les visuels rencontrés AVANT le moindre titre sont mis de côté puis rattachés au premier vrai chapitre, juste après son titre — ils ne peuvent donc plus inventer de chapitre. Trois points de reversement couvrent tous les cas (titre de chapitre, sous-titre, ou contenu textuel ouvrant une section), plus un filet de sécurité en fin de traitement pour qu'un document composé uniquement de visuels ne les perde pas.
**Correctif (choix du titre)** : nouvelle méthode `_pick_course_title`, qui retient le premier titre de chapitre RÉEL en écartant les intitulés fabriqués par le pipeline lui-même (« Introduction », « Contenu principal », « Section »). Ils ne sont écartés que s'il existe un titre réel ailleurs : un document qui n'en contient véritablement aucun conserve le repli habituel plutôt que de se retrouver sans titre.
**Effet de bord traité** : le client écarte volontairement la diapositive d'un chapitre dont le titre répète celui du cours (pour ne pas l'afficher deux fois). Ce mécanisme, jusque-là inopérant puisque les deux titres différaient, redevient actif une fois le titre corrigé — et le contenu de la page de garde retombait alors dans une diapositive ouverte d'office, nommée « Introduction » : le problème même que l'on corrige, sous un autre nom. Cette diapositive porte désormais le titre du cours.
**Présentation** : la diapositive de titre existait déjà mais se contentait d'afficher `analysis.title` (donc « Introduction ») au-dessus du résumé. Elle devient un bandeau reprenant la charte de l'application — fond bleu nuit dégradé, filet doré, intitulé « Cours », titre, sous-titre et pastilles d'information (langue, nombre de diapositives, nombre de pages, date). Le sous-titre reprend la première sous-section du premier chapitre lorsqu'elle complète réellement le titre : sur une page de garde, titre et sous-titre sont deux lignes voisines (« DevOps » puis « Chapitre 3 : La livraison continue - Docker ») et n'en afficher qu'une perdait la moitié de l'intitulé.
**Limite de vérification** : environnement d'exécution toujours inaccessible ; ni `py_compile`, ni la suite de tests, ni `tsc` relancés.

### Fichiers modifiés dans cette passe (marqueurs réels + gras inline + wrap)

### Fichiers modifiés dans cette passe (marqueurs réels + gras inline + wrap)
- `app/services/ocr_service.py` (tokens par span, `marker`/`is_list`/
  `bold_ranges` capturés à l'extraction, fusion des lignes de continuation)
- `app/schemas/course.py` (`TextBlock.marker`, `TextBlock.bold_ranges`)
- `app/services/structure_analyzer.py` (`_classify_line` accepte `is_list`/
  `marker`/`bold_ranges`, repli sur `LIST_PATTERN` seulement si absent)
- `wifak-frontoffice/.../models/course-analysis.model.ts` (`TextBlock.marker`,
  `TextBlock.bold_ranges`)
- `wifak-frontoffice/.../ai-analysis.component.ts` (`SlideBlock.marker`/
  `segments`, `segmentsFromRanges`)
- `wifak-frontoffice/.../ai-analysis.component.html` (rendu du marqueur réel
  et des segments gras/normal)
- `wifak-frontoffice/.../ai-analysis.component.scss` (`.list-marker`,
  `.has-marker`)

### Fichiers modifiés dans cette passe (fidélité structurelle avancée)
- `app/services/ocr_service.py` (`_is_bullet_glyph` catégorie Unicode "Pd",
  algorithme de pile d'indentation pour `indent_level`, champ `bold` conservé
  sans promotion en titre)
- `app/schemas/course.py` (`TextBlock.indent_level`, `TextBlock.is_bold`)
- `app/services/structure_analyzer.py` (`_BULLET_MARKER_RE`, propagation
  `indent_level`/`is_bold` dans `_classify_line`)
- `wifak-frontoffice/src/app/models/course-analysis.model.ts`
  (`TextBlock.indent_level`, `TextBlock.is_bold`)
- `wifak-frontoffice/src/app/pages/ai-analysis/ai-analysis.component.ts`
  (`SlideBlock.indentLevel`/`isBold`/`isNumbered`)
- `wifak-frontoffice/src/app/pages/ai-analysis/ai-analysis.component.html`
  (rendu du retrait, du gras et du marqueur numéroté)
- `wifak-frontoffice/src/app/pages/ai-analysis/ai-analysis.component.scss`
  (symboles de puce par niveau `[data-indent]`, `.is-bold`, `.is-numbered`)

### Fichiers modifiés dans la passe précédente (tableaux/encadrés)
- `app/core/config.py` (`detect_bordered_boxes`, `extract_grid_tables`)
- `app/services/ocr_service.py` (colonnes, tableaux, encadrés à bordure, rôle
  d'encadré, gabarit adaptatif par page, audit qualité)
- `app/services/structure_analyzer.py` (blocs `table`/`box`, dédoublonnage
  global final)
- `wifak-frontoffice/src/app/pages/ai-analysis/ai-analysis.component.ts`
  (blocs `table`/`box`)
- `wifak-frontoffice/src/app/pages/ai-analysis/ai-analysis.component.html`
  (rendu figure pour `table`/`box`)
- `wifak-frontoffice/src/app/pages/ai-analysis/ai-analysis.component.scss`
  (`.flow-table`, `.flow-box`, `figcaption`)

### Limite de vérification
Le bac à sable d'exécution (sandbox) est resté indisponible pendant toute cette
passe : les correctifs ont été vérifiés par relecture manuelle complète et
attentive du code (cohérence des signatures, absence de référence orpheline,
équilibre des blocs), **pas par exécution/compilation réelle**. Avant de
relancer le service, exécutez localement :
```
python -m py_compile app/services/ocr_service.py app/services/structure_analyzer.py app/core/config.py
```
puis testez avec plusieurs types de pages réelles (texte simple, portrait,
paysage, images, tableaux, encadrés, formules) comme demandé, et remontez tout
écart observé pour un ajustement ciblé.

## Fichiers modifiés

- `app/core/config.py`
- `app/services/ocr_service.py`
- `app/services/ocr_improver_service.py`
- `app/services/summary_service.py`
- `app/services/quiz_service.py`
- `app/services/structure_analyzer.py`
- `requirements.txt`

## Refactoring #55 : ocr_service.py découpé en mixins (aucun changement de comportement)

**Contexte** : `ocr_service.py` avait grossi à 3561 lignes, une seule classe
`OCRService` de 60 méthodes — difficile à naviguer, à relire et à tester par
domaine. Objectif : le découper en modules cohérents SANS changer un seul appel
ni un seul comportement.

**Correctif** : les méthodes sont réparties dans 10 mixins (un module chacun,
package `app/services/ocr/`), et `OCRService` en hérite. Aucune signature, aucun
corps de méthode, aucun site d'appel n'est modifié — les corps sont déplacés
VERBATIM (extraction par AST, pas de réécriture). Tous les appels internes
passaient déjà par `self`/`cls` (aucune référence `OCRService.` dans le
fichier), donc la composition par héritage est transparente.

Répartition :
- `orchestration` (reste dans `ocr_service.py`) : `__init__`,
  `extract_document`, `_process_pdf`, `_process_image`, `_render_page`,
  `_audit_pages`.
- `metrics` (`MetricsMixin`) : tailles de corps/titre par document et par page
  (`_global_body_size`, `_global_heading_levels`, `_page_body_size`,
  `_page_bold_ratio`).
- `typography` (`TypographyMixin`) : puces, gras/italique, niveaux de titre,
  marges de page, signatures/chapôs (`_is_bullet_glyph`, `_line_tier`,
  `_looks_like_byline`, `_is_page_margin_line`, …).
- `region_geometry` (`RegionGeometryMixin`) : géométrie et fusion des régions,
  recadrage, dédoublonnage (`_cluster_rects`, `_merge_regions`, `_crop_regions`,
  `_drop_contained_regions`, `_drop_content_duplicate_regions`, …).
- `formulas` (`FormulaMixin`) : détection math, matrices/vecteurs, crochets,
  libellés (`_detect_math_regions`, `_detect_bracket_regions`, …).
- `visual_regions` (`VisualRegionMixin`) : encadrés, tableaux, figures,
  planches à flèches (`_detect_box_regions`, `_detect_table_regions`,
  `_detect_figure_regions`, `_detect_arrow_annotated_regions`, …).
- `images` (`ImageMixin`) : extraction/rendu des images embarquées
  (`_extract_page_images`, `_image_render_rect`, `_image_xy_position`,
  `_compute_template_xrefs`).
- `layout` (`LayoutMixin`) : colonnes, assemblage des éléments, côte à côte
  (`_detect_columns`, `_assemble_elements`, `_group_side_by_side`).
- `lines` (`LineAnalysisMixin`) : analyse des lignes et fusions
  (`_parse_lines`, `_merge_justified_word_fragments`, `_text_from_lines`,
  `_page_lines_with_bbox`).
- `ocr_fallback` (`OcrFallbackMixin`) : OCR de secours (`_ocr_image`,
  `_preprocess`).
- `headers` (`HeaderFooterMixin`) : en-têtes/pieds répétés
  (`_strip_repeated_headers_footers`, `_looks_like_content`).

**Garde-fous / vérification** : contrairement aux passes précédentes bloquées
par la panne du bac à sable, cette passe a pu être vérifiée automatiquement, mais
dans un environnement cloud (le poste Windows restant inaccessible à cause de la
MAJ du 8 septembre). La suite de vérification, rejouée APRÈS chaque mixin :
1. `ruff --select F821,F811,F822` sur tout le package — garantit qu'aucun nom
   n'est utilisé sans être défini/importé (le risque n°1 d'un découpage : un
   mixin qui oublie un import ; les 142 tests ne le voient pas car ils
   réimplémentent la logique sans importer `ocr_service`).
2. `py_compile` des 4 fichiers cibles + des 10 mixins.
3. Import de la classe `OCRService` composée (résolution de tous les mixins,
   aucun import circulaire).
4. Les 142 (désormais 144) tests autonomes, toujours au vert.
5. Un instantané AST du code source de chacune des 60 méthodes, comparé à la
   baseline d'avant refactoring : **corps identiques au caractère près**.

Résultat : `ocr_service.py` passe de 3561 à 494 lignes (orchestration), les 10
mixins totalisent ~3187 lignes, sans couplage entre eux.

**Limite de vérification** : le vrai pipeline (`verify_ocr.py`,
`OCRService.extract_document`) n'a PAS pu être exécuté dans le cloud — il dépend
de PyMuPDF (`fitz`), or l'installation depuis PyPI est bloquée par la politique
de sortie réseau de l'environnement. La garantie d'iso-comportement repose donc
sur : corps de méthodes identiques au caractère près + classe composée
équivalente + résolution statique de tous les noms (ruff) + import composé. Une
exécution de `verify_ocr.py` sur le poste (où PyMuPDF est installé) reste
recommandée pour confirmer le comportement de bout en bout — elle validera ce
refactoring EN MÊME TEMPS que les correctifs 49-54 encore non exécutés.

### Fichiers du refactoring #55
- `app/services/ocr_service.py` (réduit à l'orchestration + composition des mixins)
- `app/services/ocr/__init__.py` (nouveau package)
- `app/services/ocr/{metrics,typography,region_geometry,formulas,visual_regions,images,layout,lines,ocr_fallback,headers}.py` (nouveaux)
- `tests/test_pipeline_logic.py` (copie de `_group_side_by_side` réalignée sur le code réel, cf. priorité 1)

## Correctif #56 : deux titres/hiérarchies perdus sur slides atypiques (diagnostic sur pipeline RÉEL)

Vérifié en exécutant `verify_ocr.py` sur un cours réel (DevOps/Jenkins, 31
pages), qui a signalé deux échecs. Diagnostic mené sur la géométrie et les
polices réelles (pas sur hypothèse), correction en place, puis re-exécution du
VRAI pipeline confirmant **44/44 titres retrouvés, 0 hiérarchie incohérente, et
aucune régression** sur les autres PDF testés.

### 56.a — Hiérarchie incohérente : une même taille de titre (44pt) sortait niveau 1 ET niveau 2
**Cause (prouvée)** : le filet de sécurité anti-explosion de `_parse_lines`
(qui, sur une slide « agenda » promouvant trop de lignes en titres, ne conserve
que la ligne à la plus grande taille) **forçait `level = 1` en dur** pour le
titre conservé, court-circuitant le classement global des tailles
(`_global_heading_levels`). Résultat mesuré sur le cours réel : « Plan du
cours » (44pt, slide-agenda) ressortait chapitre (niveau 1) tandis que tous les
autres titres de 44pt (« Qu'est-ce que l'intégration continue ? », etc.)
passaient bien sous-chapitre (niveau 2) via le remap global — d'où
`44pt -> niveaux [1, 2]`.
**Correctif** : le titre conservé par le filet prend désormais son niveau du
**classement global** (`heading_levels.get(round(size), 1)`) au lieu d'un 1
forcé, exactement comme les titres des pages non explosées. Une même taille de
titre donne donc toujours le même niveau dans tout le document.

### 56.b — Grand titre perdu sur une slide de transition pauvre en texte
**Cause (prouvée)** : sur une slide de transition (page 30 : « La suite » en
haut à 44pt + « Jobs/builds distribués ! » au centre à 60pt, ~47 caractères au
total), la couche texte native — pourtant EXACTE et contenant « La suite » —
était **jetée** parce que sa longueur passait sous `min_chars_for_text_layer`
(60), déclenchant le repli OCR. L'OCR (Tesseract) lisait le gros titre central
mais ratait le petit titre du haut, et « La suite » disparaissait (page.text
réduit à 24 caractères, éléments vides). La géométrie réelle a confirmé que « La
suite » n'était exclu ni par le garde-fou de marge, ni par une région
détectée : la seule cause était ce basculement en OCR.
**Correctif** : le repli OCR ne se déclenche plus que pour une page SANS couche
texte exploitable (réellement scannée : `page.get_text()` quasi vide). Une
couche texte native, **même courte**, prime toujours — conforme au principe du
correctif #1 (« l'OCR n'est qu'un repli pour les pages réellement scannées »).
`min_chars_for_text_layer` ne sert plus que de plafond au petit plancher « la
page possède une couche texte », au lieu d'un seuil de volume qui envoyait à
tort les slides pauvres en texte vers l'OCR.

### Méthode et garde-fous (#56)
Le vrai pipeline ne pouvant tourner dans le cloud (PyMuPDF bloqué via PyPI),
chaque modification a été vérifiée côté cloud par : `ruff --select
F821,F811,F822` (aucun nom non défini), `py_compile`, import de la classe
`OCRService` composée, les 144 tests autonomes, et un instantané AST confirmant
que **seules** `_parse_lines` et `_process_pdf` ont changé. La validation de
bout en bout (exécution réelle de `verify_ocr.py` sur le poste) a confirmé 0
échec sur les trois PDF. Fichiers modifiés : `app/services/ocr/lines.py`
(56.a + garde-fou de marge sur corps global), `app/services/ocr_service.py`
(56.b).
