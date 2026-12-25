# Changelog

Toutes les modifications notables de **LabelPrint** sont documentées dans ce fichier.

## [1.9.2] - 2026-12-26

### Amélioré
- **Badge de version cliquable** : le badge de version dans l'en-tête est désormais un lien `<a>` ouvrant le dépôt GitHub (ou la dernière release) dans un nouvel onglet (`target="_blank" rel="noopener noreferrer"`), avec retour visuel au survol/tap et URL injectée dynamiquement depuis le backend (`detect_github_repo`).

## [1.9.1] - 2026-12-25

### Modifié
- Activation par défaut du montage `.:/app` dans `docker-compose.yml` pour permettre la mise à jour en un clic depuis l'interface web.

## [1.9.0] - 2026-12-25

### Ajouté
- **Mise à jour en un clic depuis l'interface web (`POST /api/apply-update`)** :
  - Bouton **« Mettre à jour maintenant »** dans **Paramètres > Mise à jour** lorsqu'une nouvelle version est détectée, avec confirmation, état de chargement et rechargement automatique de la page dès que `/api/health` répond.
  - Exécution de `git fetch origin main` + `git reset --hard origin/main` et redémarrage propre du serveur (`SIGTERM` + `restart: unless-stopped`), avec gestion explicite des erreurs (`.git` absent, permissions, conflit).
  - Ajout de `git` dans le `Dockerfile` et documentation du montage `.:/app` dans `docker-compose.yml` et `README.md`.

## [1.8.1] - 2026-12-25

### Corrigé
- **En-tête mobile** : compaction du logo/titre sur petit écran (`<= 430px`), réduction du padding/police du badge d'état imprimante et masquage du port `:9100` sur très petit écran afin que l'adresse IP complète reste toujours lisible sans troncature.

## [1.8.0] - 2026-12-25

### Ajouté
- **Vérificateur de mises à jour GitHub (`app/updater.py`)** :
  - Détection automatique du dépôt GitHub via `GITHUB_REPO` ou `git remote get-url origin`, avec support optionnel de `GITHUB_TOKEN` pour les dépôts privés.
  - Endpoint authentifié `GET /api/check-update` interrogeant `/releases/latest` (avec repli sur `VERSION` + `CHANGELOG.md` sur `main`), mis en cache **1 heure** côté serveur et tolérant aux erreurs réseau/rate-limit.
  - Section **« Mise à jour »** dans la modale des paramètres (version actuelle, bouton « Vérifier les mises à jour », lien vers GitHub et notes de version) + pastille de notification discrète sur l'icône ⚙️ lorsqu'une mise à jour est disponible.

## [1.7.0] - 2026-12-25

### Amélioré
- **PWA & Web Share Target Android (compatible Auth & HTTPS)** :
  - Ajout de `file_handlers` pour `.pdf` (`application/pdf`) dans `static/manifest.json` et normalisation du champ `share_target` (`file`).
  - `static/sw.js` : exclusion explicite de `/share-target`, `/login`, `/logout` et `/api/*` du cache, mise en cache limitée aux assets `/static/*`.
  - `POST /share-target` : accepte `file` et `files`, redirige en `303` vers `/?shared_id=<uuid>` si connecté ou `/login?next=/?shared_id=<uuid>` sinon, et ouvre directement l'étape 1 (Rognage) avec nettoyage d'URL via `history.replaceState`.
  - Ajout de `--proxy-headers --forwarded-allow-ips *` dans le `Dockerfile` pour préserver `X-Forwarded-Proto: https` derrière un reverse proxy HTTPS (`Secure` + `SameSite=Lax` + redirections `303`).

## [1.6.0] - 2026-12-25

### Ajouté
- **Option « Mémoriser ma session » sur `/login`** :
  - Case à cocher tactile (cochée par défaut) juste au-dessus du bouton « Se connecter ».
  - Si cochée (`remember=true`), le cookie de session persiste **30 jours** (`Max-Age=2592000`).
  - Si décochée, un **cookie de session temporaire** (sans `Max-Age` ni `Expires`) est créé et supprimé automatiquement à la fermeture du navigateur/PWA.

## [1.5.0] - 2026-12-25

### Ajouté
- **Authentification par cookie de session signé** (`app/auth.py`) :
  - Variables d'environnement `AUTH_ENABLED` (défaut `true`), `AUTH_USERNAME`, `AUTH_PASSWORD` et `SESSION_SECRET` (générée et persistée dans `/data/.session_secret` si absente).
  - Cookie `HttpOnly`, `SameSite=Lax`, `Secure` automatique sous HTTPS (`X-Forwarded-Proto`), valable **30 jours** pour une utilisation fluide sur mobile/PWA.
  - Routes `GET /login`, `POST /login` (vérification en temps constant via `secrets.compare_digest`) et `POST /logout`.
  - Protection de l'interface `/` et de toutes les routes `/api/*` (hors `/api/health`, `/manifest.json`, `/sw.js` et `/static/*`).
  - Prise en charge fluide de `/share-target` : si l'utilisateur n'est pas encore connecté, le PDF partagé est mis en file d'attente puis restauré automatiquement après connexion via `/login?next=/?shared=...`.
  - Page `/login` mobile-first (thème sombre) et bouton **« Déconnexion »** discret dans la modale des paramètres.
  - Fichier `.env.example` et variables ajoutées dans `docker-compose.yml`.

## [1.4.0] - 2026-12-25

### Modifié
- **Refonte plein écran mobile en 2 étapes (`100dvh`, sans défilement vertical)** :
  - **Étape 1 (Rognage & Modèles prédéfinis)** : en-tête compact (nom du fichier + « Changer PDF » + Paramètres), zone centrale `flex: 1` avec Cropper.js (marge interne `20px` + 4 poignées rondes), bouton « Détection automatique » intégré, et barre basse regroupant modèles prédéfinis (Vinted, Mondial Relay, Colissimo, Chronopost, cadres perso, formats génériques), rotation compacte et bouton **« Suivant : Aperçu › »**.
  - **Étape 2 (Aperçu & Impression)** : remplace l'écran précédent dans `100dvh` avec en-tête compact (« ‹ Retour » + badge format/DPI), aperçu N&B centré (`object-fit: contain`), choix du rendu (`Net (Codes-barres)` / `Tramage`), sélecteur de copies, bouton `PDF` et bouton principal `Imprimer`.

## [1.3.0] - 2026-12-25

### Ajouté
- **Formats d'étiquettes configurables** :
  - Ajout du champ persistant `label_size` (`4x6in` par défaut, `100x150mm`, `100x100mm`, `custom` avec largeur/hauteur en mm) dans `config.py` et dans la modale **Paramètres**.
  - Calcul dynamique des dimensions en pixels (`DPI * pouces`) pour le redimensionnement image, la génération ZPL `^PW`/`^LL`/`^GFA`, l'export PDF et CUPS (`media=Custom.<W>x<H>mm`).
  - Mise à jour dynamique des libellés et du ratio d'aperçu dans l'interface web (remplacement des mentions fixes `10×15`).

## [1.2.0] - 2026-12-25

### Amélioré
- **Ergonomie mobile de la zone de recadrage** :
  - Ajout d'une marge interne (`padding: 20px`) autour de l'image PDF dans `.cropper-wrapper` pour que les 4 poignées rondes aux coins ne soient jamais coupées sur les bords.
  - Élargissement de la zone tactile des poignées (`26×26 px` visibles avec zone cliquable étendue) pour une manipulation plus fluide au doigt.
- **Zone d'import compacte** : une fois un PDF chargé, la carte d'import se replie en une barre fine sur une seule ligne affichant le nom du fichier / nombre de pages et un bouton « Changer PDF ».
- **Aperçu 10×15 cm adapté au smartphone** : hauteur contrainte (`max-height: 44vh`, `object-fit: contain`) pour voir l'étiquette complète d'un coup d'œil sans scroller, et `padding-bottom` augmenté pour éviter tout chevauchement avec la barre d'action fixe.
- **Barre « Tailles de rognage »** : état actif nettement marqué sur le cadre sélectionné et dégradé subtil sur le bord droit indiquant le défilement horizontal.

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
