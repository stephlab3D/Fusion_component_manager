# Fusion Component Manager

Bibliothèque locale de composants CAO pour Windows : classement, recherche tolérante aux fautes, visualiseur 3D et ouverture dans Autodesk Fusion 360.

## Démarrer

Double-clique sur `dist\FusionComponentManager\FusionComponentManager.exe` (voir [Exécutable](#exécutable)), ou sur `Lancer Fusion Component Manager.bat` pour la version source.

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

`models` (données) ← `database` (SQLite) ← `services` (bibliothèque, recherche, conversions) ← `ui` (PySide6). `viewers` lit et affiche les modèles, `integrations/fusion360` parle à Fusion, `online` gère les catalogues et les téléchargements.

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

## Limites connues

- Les F3D ne s'affichent pas en 3D dans l'application : format propriétaire, seule leur miniature est lue.
- L'insertion d'un 3MF depuis le module Fusion n'a pas été essayée.
- Les catalogues BlacksmithAI et Schutawill sont lus dans leurs pages : si les sites changent de présentation, l'application le signale et garde la dernière copie.
