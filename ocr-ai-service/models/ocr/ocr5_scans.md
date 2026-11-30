# OCR 5 : pages lues comme des scans, avant / après

Référence : couche texte du PDF. Rappel = mots de la référence retrouvés ; précision = mots lus qui sont justes. Variantes « tournée » et « négatif » : pages transformées ARTIFICIELLEMENT.

| variante | pages | rappel avant | rappel après | précision avant | précision après | s/page avant | s/page après | pages redressées | zones foncées relues |
|---|---|---|---|---|---|---|---|---|---|
| normale | 30 | 92.3 % | 92.3 % | 77.5 % | 77.2 % | 1.0 | 1.2 | 0 | 2 |
| tournée 90 | 10 | 1.6 % | 98.2 % | 1.4 % | 89.3 % | 1.0 | 2.8 | 10 | 0 |
| tournée 180 | 10 | 1.9 % | 98.2 % | 1.5 % | 89.3 % | 1.0 | 2.7 | 10 | 0 |
| négatif | 10 | 98.5 % | 98.2 % | 88.3 % | 89.3 % | 1.1 | 1.2 | 0 | 0 |

## Pages qui changent (rappel ± 2 points ou plus), à relire

- **tournée 90** 01bec9d3 p7 : rappel 2.3 → 95.5 % · redressée 90° · gagnés : batch, conçu, dans, de, des, données, en, est, et, faible, grand, hadoop
- **tournée 90** 01bec9d3 p8 : rappel 1.4 → 95.8 % · redressée 90° · gagnés : appelées, au, augmentent, cluster, collection, consiste, copier, de, des, deux, directement, distributed
- **tournée 90** 06235f51 p3 : rappel 2.4 → 100.0 % · redressée 90° · gagnés : automatiquement, ce, code, construction, continue, contrôle, de, déclenchée, détectée, développeurs, est, immédiatement
- **tournée 90** 06235f51 p4 : rappel 1.2 → 97.5 % · redressée 90° · gagnés : attraper, automatique, base, besoin, bugs, ce, chaque, code, construire, continue, cycle, dans
- **tournée 90** 07ac935e p5 : rappel 0.0 → 100.0 % · redressée 90° · gagnés : any, clustering, clusters, creates, de, different, each, explicit, flat, graphs, hierarchical, hierarchy
- **tournée 90** 07ac935e p11 : rappel 0.0 → 100.0 % · redressée 90° · gagnés : algo, also, an, assignment, best, clustering, clusters, d1, de, desired, dn, documents
- **tournée 90** 07ac935e p13 : rappel 0.0 → 100.0 % · redressée 90° · gagnés : algo, book, centers, cluster, de, define, dimensional, distance, documents, focus, from, in
- **tournée 90** 08d73d35 p3 : rappel 2.4 → 92.7 % · redressée 90° · gagnés : application, architecture, complexité, coûts, dans, de, devops, difficultés, docker, evolution, flexibilité, gaspillage
- **tournée 90** 08d73d35 p8 : rappel 4.3 → 100.0 % · redressée 90° · gagnés : alloue, application, augmentant, besoin, chaque, continue, cpu, de, demande, des, devops, disque
- **tournée 90** 08d73d35 p18 : rappel 2.2 → 100.0 % · redressée 90° · gagnés : applications, augmenter, automatiquement, autonomes, autres, avantages, avec, beaucoup, ce, centre, complexes, conteneurisées
- **tournée 180** 01bec9d3 p7 : rappel 2.3 → 95.5 % · redressée 180° · gagnés : batch, conçu, dans, de, des, données, en, est, et, faible, grand, hadoop
- **tournée 180** 01bec9d3 p8 : rappel 1.4 → 95.8 % · redressée 180° · gagnés : appelées, au, augmentent, cluster, collection, consiste, copier, de, des, deux, directement, distributed
- **tournée 180** 06235f51 p3 : rappel 4.8 → 100.0 % · redressée 180° · gagnés : automatiquement, ce, code, construction, continue, contrôle, de, déclenchée, détectée, développeurs, est, immédiatement
- **tournée 180** 06235f51 p4 : rappel 1.2 → 97.5 % · redressée 180° · gagnés : attraper, automatique, base, besoin, bugs, ce, chaque, code, construire, continue, cycle, dans
- **tournée 180** 07ac935e p5 : rappel 0.0 → 100.0 % · redressée 180° · gagnés : any, clustering, clusters, creates, de, different, each, explicit, flat, graphs, hierarchical, hierarchy
- **tournée 180** 07ac935e p11 : rappel 0.0 → 100.0 % · redressée 180° · gagnés : algo, also, an, assignment, best, clustering, clusters, d1, de, desired, dn, documents
- **tournée 180** 07ac935e p13 : rappel 0.0 → 100.0 % · redressée 180° · gagnés : algo, book, centers, cluster, de, define, dimensional, distance, documents, focus, from, in
- **tournée 180** 08d73d35 p3 : rappel 2.4 → 92.7 % · redressée 180° · gagnés : application, architecture, complexité, coûts, dans, de, devops, difficultés, docker, evolution, flexibilité, gaspillage
- **tournée 180** 08d73d35 p8 : rappel 2.2 → 100.0 % · redressée 180° · gagnés : alloue, application, augmentant, besoin, chaque, continue, cpu, de, demande, des, devops, disque
- **tournée 180** 08d73d35 p18 : rappel 4.4 → 100.0 % · redressée 180° · gagnés : applications, augmenter, automatiquement, autonomes, autres, avantages, avec, beaucoup, ce, centre, complexes, conteneurisées
- **négatif** 08d73d35 p3 : rappel 100.0 → 92.7 % · **perdus** : continue, la, livraison
- **négatif** 08d73d35 p8 : rappel 97.8 → 100.0 % · gagnés : ressources · **perdus** : en