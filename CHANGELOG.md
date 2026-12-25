# Changelog

Toutes les modifications notables de **LabelPrint** sont documentées dans ce fichier.

## [1.1.0] - 2026-12-25

### Ajouté
- **Rognage visuel tactile (style mobile)** :
  - Zone hors sélection assombrie et cadre sélectionné mis en évidence avec **4 grosses poignées rondes aux coins** adaptées au tactile.
  - Bouton **« Détection automatique »** proéminent juste sous l'aperçu de recadrage.
  - Sélecteur de pages en miniatures en bas (**« Pages adjacentes »**) via `/api/jobs/{job_id}/pages/{page_uid}/thumb` pour les PDF multi-pages.
- **Tailles de rognage & Transporteurs** :
  - Préréglages 1 clic : *A4 complet*, *Moitié haute*, *Moitié basse*, *Quart H-G*, ainsi que des profils transporteurs (**Colissimo**, **Mondial Relay**, **Vinted**, **Chronopost**).
  - Sauvegarde inline persistante et suppression directe de cadres personnalisés.
- **Recherche automatique d'imprimantes** (`GET /api/printers/discover`) :
  - Scan parallèle du sous-réseau local sur TCP `9100` avec interrogation ZPL `~HI` pour détecter le modèle et la résolution Zebra.
  - Détection des imprimantes locales via CUPS (`lpstat -p -d`).
  - Liste cliquable dans les paramètres pour pré-remplir la configuration en 1 clic, avec option `network_mode: host` documentée dans `docker-compose.yml` et `README.md`.

## [1.0.0] - 2026-12-25

### Ajouté
- **Backend FastAPI** avec traitement PDF/image haute performance via PyMuPDF (`fitz`) et Pillow (`PIL`).
- **Import multi-PDF & multi-pages** par glisser-déposer, sélection mobile ou **Web Share Target API** (« Partager vers LabelPrint » depuis Android).
- **Rognage intelligent** :
  - Préréglages en 1 clic : *Auto-détection* (bounding box non-blanche), *A4 complet*, *Moitié haute*, *Moitié basse*, *Quart haut-gauche*, *Quart haut-droite*.
  - Recadrage manuel tactile avec **Cropper.js**.
  - Rotation (`0°`, `90°`, `180°`, `270°`), redimensionnement exact **100×150 mm (4×6")** à **203 DPI (`812×1218 px`)** ou **300 DPI (`1200×1800 px`)**.
  - Aperçu temps réel noir & blanc avec mode **Net (Codes-barres)** ou **Tramage (Floyd-Steinberg)** et curseur de seuil/contraste.
- **Double moteur d'impression Zebra** :
  - Envoi direct réseau sur le port **TCP 9100** avec génération ZPL `^GFA` en pur Python.
  - Support optionnel **CUPS** (`lp -d <printer>`) via socket CUPS pour imprimantes USB.
  - Sélection du nombre de copies et export secondaire en **PDF 10×15 cm**.
- **Persistance & Ergonomie** :
  - Modale Paramètres sauvegardée dans `/data/config.json`, test de connexion imprimante et gestion de profils de rognage personnalisés.
  - Interface mobile-first en français, thème sombre épuré et support PWA installable.
- **Conteneurisation** : `Dockerfile` léger (`python:3.12-slim` + `cups-client`) et `docker-compose.yml`.
