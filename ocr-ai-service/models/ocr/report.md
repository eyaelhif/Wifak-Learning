# Mesure de l'OCR (Tesseract + prétraitement OpenCV)

Généré le 2026-10-26 19:25 · 60 pages de 22 documents · langues fra+eng · 300 dpi

Vérité : le texte exact des PDF numériques de la plateforme (couche texte). Chaque page est rendue en image puis lue par la même chaîne OCR que les pages scannées. Le « scan simulé » ajoute les défauts d'un scanner (200 dpi, rotation, flou, bruit, JPEG) : ce n'est pas un vrai scan.

| Condition | CER [IC 95 %] | WER [IC 95 %] | Mots retrouvés | Mots lus corrects |
|---|---|---|---|---|
| Image nette (300 dpi) | 21,4 % [15,2 % ; 27,9 %] | 24,5 % [18,2 % ; 30,9 %] | 91,2 % | 89,3 % |
| Scan simulé | 20,1 % [14,6 % ; 26,4 %] | 23,7 % [17,9 % ; 30,1 %] | 91,2 % | 89,0 % |

Médianes (une page typique) : Image nette (300 dpi) CER 12,8 % · Scan simulé CER 10,3 %.

## Comment lire

- CER 2 % = environ 2 caractères faux sur 100. Il dépend de l'ordre de lecture : sur une diapositive à plusieurs blocs, un ordre différent du PDF compte comme des erreurs alors que les mots sont justes. « Mots retrouvés » ne dépend pas de l'ordre.
- Sur la plateforme, un PDF numérique n'utilise PAS l'OCR (texte exact lu directement) : ces chiffres concernent les pages scannées et les images.

## Pages les plus difficiles (scan simulé)

| Document | Page | CER scan | Mots retrouvés |
|---|---|---|---|
| Chapitre 2 - CI-Jenkins.pdf | 27 | 128,6 % | 87,2 % |
| IT_Control_Objectives_for_Sarbanes-Oxley_2nd_resea | 100 | 80,8 % | 1,8 % |
| BackToDeepLearning.pdf | 7 | 70,2 % | 30,4 % |
| DeepLearningIntro.pdf | 3 | 64,9 % | 44,6 % |
| DeepLearningIntro.pdf | 12 | 62,8 % | 93,3 % |

Détail par page : `models/ocr/pages.csv`.

## Où la mesure a été faite

Mesure lancée le 26/10 par Claude, pas sur ton PC : mêmes fichiers de langue Tesseract que les tiens
(`fra.traineddata`, `eng.traineddata` copiés depuis `C:\Program Files\Tesseract-OCR\tessdata`), Tesseract 5.3.4,
même prétraitement que `ocr_fallback.py` (agrandissement à 1 600 px, filtre bilatéral, Otsu, `--oem 3 --psm 3`),
même tirage des pages (graine 42, 3 pages par document, 60 au maximum). Différences : pages rendues par poppler
au lieu de PyMuPDF, texte de référence lu par `pdftotext` ; 3 PDF trop lourds pour être copiés ont été laissés
de côté (22 documents au lieu de 25). Sans Ollama ici : la correction par le LLM n'est pas mesurée.
Pour refaire la mesure sur ton PC (et ajouter la correction par le LLM) : `run_ocr_eval.bat`.

## Ce qu'il faut retenir

- **Les mots sont bien lus** : 91 % des mots retrouvés en moyenne, 97 % sur une page typique (médiane) ;
  48 pages sur 60 dépassent 90 %.
- **Le CER moyen (≈ 20 %) est gonflé par l'ordre de lecture** et par quelques pages ratées : la médiane est
  de 10 à 13 % et un quart des pages est sous 5 %.
- **Le scan simulé ne dégrade presque rien** : l'agrandissement et la binarisation d'Otsu absorbent le flou,
  le bruit et la compression simulés.
- **Échecs observés** : une page en paysage tournée de 90° (tableau, 2 % des mots) — la chaîne ne détecte pas
  l'orientation ; des diapositives avec formules mathématiques ; des diapositives très chargées.

