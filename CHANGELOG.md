# Changelog

Toutes les modifications notables de **LabelPrint** sont documentées dans ce fichier.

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
