# Fusion Component Manager

Bibliothèque locale de composants CAO pour Windows : classement, recherche tolérante aux fautes, visualiseur 3D et ouverture dans Autodesk Fusion 360.

## Démarrer

Double-clique sur `Lancer Fusion Component Manager.bat`.

Installation sur un autre PC (Python 3.13 64 bits requis) :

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

## Données

| Emplacement | Contenu |
|---|---|
| `FUSION_COMPONENT_LIBRARY/` | composants copiés, rangés par catégorie |
| `FUSION_COMPONENT_LIBRARY/.fcm/library.db` | base SQLite |
| `FUSION_COMPONENT_LIBRARY/.fcm/backups/` | sauvegardes de la base (une à chaque démarrage, 15 gardées) |
| `FUSION_COMPONENT_LIBRARY/.fcm/thumbnails`, `cache` | miniatures et modèles convertis |
| `config/settings.json` | préférences |
| `logs/fcm.log` | journal technique |

Les sauvegardes contiennent la base, pas les fichiers CAO.

## Architecture

`models` (données) ← `database` (SQLite) ← `services` (bibliothèque, recherche, conversions) ← `ui` (PySide6). `viewers` lit et affiche les modèles, `integrations/fusion360` parle à Fusion.

Choix techniques :

- **OpenCascade (`cadquery-ocp`) + VTK** plutôt que FreeCAD : même noyau géométrique, installable par pip, sans application tierce.
- **Conversions dans des processus séparés** : OpenCascade bloque Python pendant une lecture et peut planter sur un fichier abîmé. Seul le processus concerné est tué, l'interface reste fluide et l'annulation est réelle.
- **Recherche en mémoire** avec RapidFuzz pour la tolérance aux fautes, SQLite restant la source des données.

## Tests

```powershell
.venv\Scripts\python -m pytest
```

## Pas encore fait

Catalogues en ligne, gestionnaire de téléchargements, exécutable Windows.
