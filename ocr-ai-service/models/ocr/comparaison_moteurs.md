# Pages scannées : Tesseract, PaddleOCR et mise en page PP-DocLayout

Mesure du 29/10/2026 sur ce PC (processeur, sans carte graphique).

## Ce qui a été mesuré

- **92 pages** tirées de 25 vrais documents de la plateforme (diapositives, articles, convention de stage, règlement, rapports).
- Chaque page est **rendue en image** (comme un scan), puis lue par le moteur. Elle passe ensuite par la même détection des chapitres, sous-chapitres, texte, images et logos qu'à l'import d'un cours.
- **Titres** : comparés à 123 titres attendus, relevés à la main sur les pages (`gt.py`). Une ligne prise à tort pour un titre compte comme « faux titre ».
- **Mots** : comparés au texte exact du PDF.
  - Le texte écrit *dans* un schéma ou un tableau est volontairement gardé dans l'image extraite, donc retiré du texte : cela baisse un peu ce chiffre.

## Résultats

| Mode | Titres retrouvés | Faux titres | Niveau juste | Mots retrouvés / justes | Temps par page |
|---|---|---|---|---|---|
| Tesseract, scan 300 dpi | **116 / 123 (94 %)** | 18 | 91 / 116 | 82 % / 87 % | **~1,5 s** |
| Tesseract, scan 150 dpi | 110 / 123 (89 %) | 19 | 88 / 110 | 82 % / 87 % | ~1 s |
| Tesseract + PP-DocLayout, 300 dpi | 112 / 123 (91 %) | **14** | **93 / 112** | 80 % / **90 %** | ~6 s |
| PaddleOCR (lecture), 150 dpi | 102 / 123 (83 %) | 51 | 75 / 102 | **88 %** / 86 % | ~21 s |

Notes sur les conditions de mesure :
- Les temps viennent de mesures faites un seul moteur à la fois.
- PaddleOCR a été mesuré avec une version du code antérieure aux deux dernières corrections (libellés de schémas, tableaux). Ces corrections ont réduit de 35 à 19 les faux titres de Tesseract à 150 dpi.
- Les réglages PaddleOCR utilisés :
  - Modèle de détection « mobile ». Le modèle « server » par défaut prend plusieurs minutes par page sur ce PC.
  - oneDNN désactivé : avec PaddlePaddle 3 sous Windows, il fait planter les modèles PP-OCRv5.

## Conclusion

- **Moteur gardé par défaut : Tesseract** (`OCR_ENGINE=tesseract`). Il retrouve le plus de titres et il est rapide : un cours scanné de 50 pages prend environ 1 minute, contre plus de 15 minutes avec PaddleOCR.
- **PaddleOCR** lit mieux les mots, surtout le texte dans les images et les fonds colorés. En contrepartie, il prend plus de libellés de schémas pour des titres, et il est environ 15 fois plus lent ici. Il reste disponible : `OCR_ENGINE=paddle`.
- **PP-DocLayout** (mise en page PaddleOCR) donne moins de faux titres et de meilleurs niveaux. En contrepartie, il retrouve 4 titres de moins et prend environ 6 s par page. Il reste disponible : `OCR_LAYOUT=true`.
  - Ses étiquettes sont combinées avec nos règles : pas de titre pour une puce ou une phrase, et une très grande taille reste un titre.

## Limites qui restent

- Un titre en texte clair sur une image foncée n'est pas lu par Tesseract (4 titres sur 123).
- Une capture d'écran remplie de texte (par exemple des tweets) est lue comme du texte, pas gardée en image.
- Des libellés courts en gras (« Exemple : », « Ce qu'on teste : ») sont parfois pris pour des sous-titres.
- Zéro faute de lecture ne peut pas être garanti sur un scan. Sur la capture de la convention de stage, il reste deux erreurs :
  - « Etudiant » sans accent ;
  - « sg. » là où le tampon recouvre le texte.

## Refaire la mesure

Route de développement, ordinateur local uniquement : `POST /api/v1/dev/ocr_compare?tag=…`
- Corps : `{"pages": [...], "engines": ["tesseract", "paddle", "tesseract+layout"], "dpi": 300}`.
- Résultats : `models/titles/compare_<tag>.json`.

## Complément : PaddleOCR + PP-DocLayout (20 pages difficiles)

Les 20 pages les plus difficiles de l'échantillon : convention, schémas, tableau, document à deux colonnes, logos, couvertures. Il y a 40 titres attendus.

| Mode | Titres retrouvés | Faux titres | Temps par page |
|---|---|---|---|
| PaddleOCR + PP-DocLayout (version finale) | **37 / 40** | 4 | ~24 s |
| PaddleOCR + PP-DocLayout (premier essai) | 29 / 40 | 12 | ~27 s |
| Tesseract seul | 36 / 40 | **2** | **~1,5 s** |

Deux corrections ont fait passer PaddleOCR + PP-DocLayout du premier essai à la version finale :
- Les lignes de PaddleOCR sont regroupées selon les zones de PP-DocLayout : deux colonnes ne sont plus jamais mélangées.
- Les mêmes garde-fous que pour nos titres sont appliqués à chaque zone « titre » prise en entier.

Sur ces pages, PaddleOCR + PP-DocLayout retrouve autant de titres que Tesseract (37 contre 36), mais avec 4 faux titres au lieu de 2. Surtout, il est environ 15 fois plus lent. Ce n'est pas encore confirmé sur les 92 pages.

Pour l'activer : `OCR_ENGINE=paddle` et `OCR_LAYOUT=true`.

## PDF numériques (couche texte) : titres

Mesure sur les mêmes 92 pages, lues par la couche texte du PDF (le chemin normal à l'import), avec 123 titres attendus.

| | Titres retrouvés | Faux titres | Titre du cours juste |
|---|---|---|---|
| Avant | 97 / 123 (79 %) | 5 | 15 / 24 |
| Après | **109 / 123 (89 %)** | **4** | **19 / 24** |

Les corrections, chacune trouvée sur un cas réel :
1. Une page avec beaucoup de titres n'est plus ramenée à un seul titre quand ses titres alternent avec du texte (règlement, notice). Sur une page où les titres repérés en gras sont trop nombreux, ce sont eux qui sont retirés en premier, et les vrais intertitres, repérés par leur taille, restent (« Les commandes SQL »).
2. Un signe collé au mot (« @GET », « // commentaire ») n'est plus pris pour une puce, et n'est donc plus effacé du texte.
3. Deux colonnes côte à côte dans un même bloc ne sont plus recollées en une seule ligne.
4. Couverture : le texte nettement le plus grand de la première page devient le titre. Sur une page de moins de 8 lignes, le gras compte à nouveau comme signal.
5. Un sous-titre qui commence par une minuscule est la suite d'une phrase : ce n'est plus un titre.
6. Le titre du cours est pris sur la première page : le titre de plus haut niveau, et à niveau égal le plus haut placé.

Ce qui reste :
- Une ligne du document Amazon mélange encore les deux colonnes (titres anglais et français sur la même ligne du PDF).
- Les titres en italique à peine plus grands que le texte (« Auditor Focus Under Sarbanes-Oxley ») ne sont pas repérés.
- Les annotations « @GET… » du cours REST ne sont pas repérées, pour une raison que je n'ai pas encore trouvée.
- Une couverture dont le titre est une image (SonarQube) n'a pas de titre lisible.
