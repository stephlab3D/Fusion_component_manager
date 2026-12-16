# Fusion Component Manager

Bibliothèque locale de composants CAO pour Windows : classement, recherche tolérante aux fautes, visualiseur 3D et ouverture dans Autodesk Fusion 360.

## Démarrer

Télécharge le ZIP de la [dernière version](https://github.com/stephlab3D/Fusion_component_manager/releases/latest), extrais-le, puis double-clique sur `Installer.cmd`.

Sur le PC de développement, double-clique sur `dist\FusionComponentManager\FusionComponentManager.exe` (voir [Exécutable](#exécutable)), ou sur `Lancer Fusion Component Manager.bat` pour la version source.

Sur un autre PC : voir [Installer sur un autre PC](#installer-sur-un-autre-pc).

Version source sur un autre PC (Python 3.13 64 bits requis) :

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Ajouter des composants

Glisse des fichiers ou un dossier dans la fenêtre, ou utilise « Importer ». Deux modes :

- **Copier dans la bibliothèque** : le fichier est copié et contrôlé (SHA-256), puis classé dans `FUSION_COMPONENT_LIBRARY`. L'original n'est pas touché. Un fichier déjà présent est signalé comme doublon.
- **Indexer sur place** (dossiers) : aucune copie. Renommer, déplacer ou supprimer dans l'application ne change que la fiche, jamais le fichier.

Le classement automatique se base sur le nom du fichier et de ses dossiers. C'est une proposition, modifiable à tout moment.

## Rechercher

Exemples : `6204-2RS`, `M4x20`, `JST-XH`, `condensateur 100 µF 400 V`, `diamètre 10`, `longueur 25`.
Les mots français et anglais courants sont équivalents (roulement / bearing). Sans correspondance exacte, les références les plus proches sont proposées et signalées comme telles.

## Collections mécanique et électronique

Deux pages sur le même principe, une par dossier de `FUSION_COMPONENT_LIBRARY` :

- **Collection mécanique** : `FUSION360_BIBLIOTHEQUE_MECANIQUE`, 18 familles.
- **Collection électronique** : `FUSION360_BIBLIOTHEQUE_ELECTRONIQUE`, 18 familles. Elle classe aussi les modèles électroniques indexés dans tes propres dossiers, sans les copier, les déplacer ni les renommer.

Ce sont des composants comme les autres : même recherche, mêmes fiches, même visualiseur, même ouverture dans Fusion.

- **Filtres** : famille, sous-famille, fabricant, format, état du contrôle.
- **Compléter la collection** : interroge les sources libres et télécharge les pièces absentes. Interruptible, reprend où elle s'était arrêtée. Une pièce que tu as supprimée ne revient pas.
- **Contrôler** : relit la sélection, ou toutes les pièces affichées, et compare leurs cotes à la référence.
- **Ajouter des fichiers** : copie tes fichiers dans la sous-famille choisie. Un fichier déposé dans un dossier de la collection avec l'Explorateur est repris au scan suivant.
- **Triangle** : références sans modèle libre, avec un lien par site. Télécharge le STEP avec ton compte, puis range-le avec « Ajouter des fichiers ».
- **Rapports** : met à jour les cinq documents ci-dessous et ouvre le bilan.

| État | Sens |
|---|---|
| Vérifié | fichier lisible, cotes conformes à la référence |
| Importé, non contrôlé | fichier lisible, aucune cote fiable à comparer |
| Vérification manuelle nécessaire | cotes différentes, ou fichier illisible |
| Indisponible | aucun modèle libre utilisable, liens fournis |

Noms : `FAMILLE_REFERENCE_DIMENSIONS_FABRICANT.ext`. `GENERIC` : fabricant non donné par la source. `_V2` : autre modèle de la même référence. `_GENERE` : pièce construite par l'application, voir plus bas.

Documents, à la racine de chaque collection (les versions précédentes vont dans `Anciens_rapports`) : `RAPPORT_COLLECTION_MECANIQUE.html` (ou `_ELECTRONIQUE`), `CATALOGUE_COMPOSANTS.html`, `RAPPORT_VERIFICATION.html`, `INDEX_COLLECTION.csv`, `REFERENCES_INDISPONIBLES.csv`.

Sources de la collection mécanique :

| Source | Contenu | Licence |
|---|---|---|
| step.parts | visserie, roulements, guidages, moteurs, profilés | MIT, CC-BY-SA 4.0 (KiCad), CC-BY 3.0 ; non précisée pour les modèles de constructeurs |
| FreeCAD-library | profilés acier, pignons à chaîne, vérins, divers | CC-BY 3.0 |
| Adafruit CAD Parts | 13 pièces en STEP et F3D d'origine | MIT |
| BlacksmithAI | 14 pièces | gratuit avec attribution |

Une partie du catalogue step.parts est générée en série et ne correspond pas aux références annoncées (poulies sans dents, engrenages lisses, rails aux mauvaises cotes). Ces séries, mesurées et regardées le 13/12/2026, sont écartées ; la liste et les motifs sont dans `collection/step_parts_rules.py` et dans le bilan.

Sources de la collection électronique (dépôts GitHub publics des auteurs et site du fabricant) :

| Source | Contenu | Licence |
|---|---|---|
| Bibliothèque KiCad, déjà sur ton disque | boîtiers, connecteurs, passifs | CC-BY-SA 4.0 avec exception pour les circuits conçus |
| Adafruit CAD Parts | cartes, capteurs, écrans, modules, en STEP et F3D d'origine | MIT |
| SparkFun KiCad, SparkFun 3D Models | connecteurs, boutons, relais, modules | CC-BY 4.0, CC-BY-SA 4.0 |
| Espressif | modules ESP32 | CC-BY-SA 4.0 avec exception |
| Seeed Studio | 3 pièces | CC-BY-SA 4.0 |
| FreeCAD-library | connecteurs, boutons de panneau, afficheurs, divers | CC-BY 3.0 |
| Raspberry Pi | Pi 5, Pico, Pico W, Pico 2, Compute Module 5 | MIT, ou non jointe au fichier |
| step.parts | dissipateurs, caloducs, supports de circuits | MIT |

### Pièces générées

Les pièces mécaniques sans modèle libre, mais aux cotes normalisées, sont construites par l'application : engrenages, poulies, courroies, ressorts, joints, roulements, rails et patins, paliers et écrous de vis à billes, visserie. **Ce ne sont pas des modèles de fabricant** : nom terminé par `_GENERE`, fabricant vide, source « Généré par Fusion Component Manager », même mention dans l'en-tête du STEP. Elles sont relues et mesurées comme les autres.

La note de chaque pièce donne la norme ou le catalogue suivi et ce qui est simplifié : filetages lisses, profil des dents de poulie approché, intérieur des roulements et des patins déduit de l'encombrement, largeurs et alésages usuels quand la norme ne les fixe pas. « Vérifié » signifie donc que le modèle a bien les cotes du tableau suivi, pas qu'il remplace le plan du fabricant.

Cotes et formes : `collection/generated.py` et `collection/shapes.py`.

En ligne de commande : `.venv\Scripts\python -m collection [bibliothèque] [--domaine mecanique|electronique] [--etape 1..7] [--actualiser]`, application fermée.

## Visualiseur 3D

Formats : STEP, STP, IGES, IGS, STL, 3MF. Les fichiers F3D sont propriétaires : seul l'aperçu enregistré par Fusion est montré.
Souris : gauche pour tourner, milieu ou Maj+gauche pour déplacer, molette pour zoomer. Touches `0` à `6` pour les vues, `F` pour ajuster.
Les dimensions affichées sont l'encombrement du modèle. Un STL n'a pas d'unité : il est supposé en millimètres.

## Fusion 360

L'application détecte `Fusion360.exe` et lui transmet le fichier. Un STEP ouvert dans Fusion est un solide sans historique de construction.

### Module dans Fusion

À installer depuis **Paramètres > Module dans Fusion**, puis redémarrer Fusion. Dans l'espace Conception : **Insérer > Bibliothèque de composants**.

- Recherche identique à celle de l'application, avec miniatures et filtre par catégorie.
- **Insérer** place le composant dans la conception active (STEP, IGES, F3D ; STL et 3MF en maillage, supposés en millimètres).
- **Ouvrir** crée un nouveau document.
- **Exporter vers la bibliothèque** enregistre le composant sélectionné, ou à défaut le composant actif. STEP ne garde que la géométrie ; F3D garde l'historique. Un fichier existant n'est jamais remplacé : le nouveau est numéroté.

Le module lit la base sans jamais l'écrire. L'application indexe un export en quelques secondes si elle est ouverte, sinon au prochain scan.

En ligne de commande : `.venv\Scripts\python.exe -m integrations.fusion360.installer install` (ou `uninstall`, `status`).

## Sources en ligne

La page montre d'abord ce que contient déjà la bibliothèque, puis les pièces en ligne avec leur source, leur licence et leurs formats. Seul le texte tapé est envoyé, et uniquement quand tu ouvres un site externe : la recherche dans les trois catalogues intégrés se fait sur une copie locale, mise à jour chaque semaine et utilisable hors connexion.

Téléchargement intégré :

| Source | Accès | Formats | Licence |
|---|---|---|---|
| step.parts | API publique officielle | STEP | dépôt MIT |
| BlacksmithAI | document public `llms-full.txt` et pages des pièces | STEP, STL | gratuit avec attribution, détail sur chaque fiche |
| Schutawill | page de la bibliothèque, 2 assemblages | STEP | CC BY 4.0 |

Ouverture dans le navigateur (vérifié le 13/12/2026) :

| Site | Raison | Recherche pré-remplie |
|---|---|---|
| TraceParts | l'API demande une clé délivrée par TraceParts | oui |
| MISUMI | compte obligatoire, téléchargement en masse interdit | oui |
| PARTcommunity | remplacé par 3Dfindit, accès automatique bloqué | oui |
| SKF, NSK, igus | aucune API CAO publique trouvée | oui |
| Innerscene | recherche automatique interdite par le site | oui, non vérifiée |
| GrabCAD | accès automatique refusé | non, texte copié |
| norelem | robots exclus par le site | non, texte copié |
| Normtorial | téléchargement automatique interdit par le site | non, texte copié |

### Téléchargements

Trois transferts à la fois, avec annulation et reprise au même endroit quand le serveur le permet. Un fichier arrive dans `.fcm/downloads`, est contrôlé (taille, empreinte si la source la publie, contenu STEP complet), puis attend que tu cliques sur **Classer**. Un fichier identique à un composant existant est signalé et n'est pas ajouté. Rien n'est remplacé.

L'onglet **Depuis ton navigateur** liste les fichiers CAO et archives ZIP des 7 derniers jours de ton dossier Téléchargements. Les originaux ne sont ni déplacés ni modifiés.

## Données

| Emplacement | Contenu |
|---|---|
| `FUSION_COMPONENT_LIBRARY/` | composants copiés, rangés par catégorie |
| `FUSION_COMPONENT_LIBRARY/.fcm/library.db` | base SQLite |
| `FUSION_COMPONENT_LIBRARY/.fcm/backups/` | sauvegardes de la base (une à chaque démarrage, 15 gardées) |
| `FUSION_COMPONENT_LIBRARY/.fcm/thumbnails`, `cache` | miniatures et modèles convertis |
| `FUSION_COMPONENT_LIBRARY/.fcm/catalogs`, `downloads` | catalogues en ligne et fichiers en attente de classement |
| `config/settings.json` | préférences |
| `logs/fcm.log` | journal technique |

Les sauvegardes contiennent la base, pas les fichiers CAO.

## Architecture

`models` (données) ← `database` (SQLite) ← `services` (bibliothèque, recherche, conversions) ← `ui` (PySide6). `viewers` lit et affiche les modèles, `integrations/fusion360` parle à Fusion, `online` gère les catalogues et les téléchargements, `collection` les deux collections (sources, règles de classement, contrôle des cotes, rapports). Ses tables s'ajoutent à la base sans changer le schéma de la version 1.0.0.

Choix techniques :

- **OpenCascade (`cadquery-ocp`) + VTK** plutôt que FreeCAD : même noyau géométrique, installable par pip, sans application tierce.
- **Conversions dans des processus séparés** : OpenCascade bloque Python pendant une lecture et peut planter sur un fichier abîmé. Seul le processus concerné est tué, l'interface reste fluide et l'annulation est réelle.
- **Recherche en mémoire** avec RapidFuzz pour la tolérance aux fautes, SQLite restant la source des données.

## Tests

```powershell
.venv\Scripts\python -m pytest
```

## Exécutable

```powershell
.venv\Scripts\python installer\build.py
```

Le programme est créé dans `dist\FusionComponentManager` (environ 500 Mo, dont OpenCascade, VTK et Qt). Python n'est pas nécessaire pour l'utiliser. Le dossier peut être déplacé en entier ; l'exécutable seul ne suffit pas.

- Une reconstruction remplace le programme et conserve `config` et `logs`. À la première construction, les préférences de la version source sont reprises.
- Le fichier n'est pas signé : sur un autre PC, Windows peut afficher un avertissement SmartScreen.
- N'ouvre pas en même temps la version source et l'exécutable sur la même bibliothèque.

## Installer sur un autre PC

La construction crée aussi `livraison\FusionComponentManager-X.Y.Z.zip` et `livraison\version.json`. Le ZIP ne contient ni tes réglages ni ta bibliothèque. Sur l'autre PC : extraire le ZIP, double-cliquer sur `Installer.cmd`, choisir les dossiers. Aucun droit administrateur ; `LISEZ-MOI.txt` donne le détail.

La bibliothèque y est vide. « Compléter la collection » la remplit sur les deux pages de collection (environ 5 Go). Les modèles KiCad indexés dans tes propres dossiers n'en font pas partie.

## Mises à jour

1. Augmenter `VERSION` et décrire la nouveauté dans `NOTES` (`config/version.py`), puis lancer `installer\build.py`.
2. Transmettre le ZIP (Paramètres, « Mises à jour », « Depuis un ZIP »), ou déposer **le ZIP et `version.json`** à l'emplacement indiqué dans les paramètres : un dossier (réseau, clé, dossier synchronisé) ou une adresse `https` directe. L'application y regarde au démarrage et propose la nouvelle version.

`UPDATE_SOURCE` dans `config/version.py` fixe l'emplacement livré avec le programme : la dernière publication de [ce dépôt](https://github.com/stephlab3D/Fusion_component_manager/releases). Pour publier, pousse le tag `vX.Y.Z` : GitHub construit le programme, l'essaie et publie le ZIP avec `version.json` (`.github/workflows/publier.yml`).

Avant de s'installer, la nouvelle version est comparée à l'empreinte annoncée, extraite à part, puis essayée sur le PC (construction et affichage d'une pièce). La base est sauvegardée. Si un fichier ne peut pas être remplacé, l'ancien programme est remis. `config`, `logs` et la bibliothèque ne sont pas touchés. Moteur : `services/updates.py`.

L'empreinte protège d'un fichier abîmé, pas d'un emplacement piraté : n'indique qu'un emplacement que tu contrôles.

## Limites connues

- Les F3D ne s'affichent pas en 3D dans l'application : format propriétaire, seule leur miniature est lue.
- L'insertion d'un 3MF depuis le module Fusion n'a pas été essayée.
- Les catalogues BlacksmithAI et Schutawill sont lus dans leurs pages : si les sites changent de présentation, l'application le signale et garde la dernière copie.
