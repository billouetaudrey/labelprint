# LabelPrint

Application web auto-hébergée (Docker + Docker Compose) pour rogner vos étiquettes d'envoi PDF (format A4 vers **10×15 cm / 4×6"**) et les imprimer directement sur une imprimante thermique **Zebra** en réseau ou en USB.

## Fonctionnalités

- **Import mobile & multi-PDF** : importez un ou plusieurs PDF (Mondial Relay, Colissimo, Vinted, Chronopost…) ou utilisez **« Partager vers LabelPrint »** sur Android (Web Share Target API).
- **Rognage intelligent & tactile** :
  - Préréglages 1 clic : *Auto-détection*, *A4 complet*, *Moitié haute*, *Moitié basse*, *Quart H-G*, *Quart H-D*, et profils personnalisés.
  - Ajustement tactile au doigt avec Cropper.js et rotation (`0°`, `90°`, `180°`, `270°`).
- **Rendu thermique net** :
  - Redimensionnement exact **203 DPI (`812×1218 px`)** ou **300 DPI (`1200×1800 px`)**.
  - Aperçu N&B temps réel avec mode *Net (Codes-barres)* ou *Tramage (Dithering)* et seuil réglable.
- **Impression Zebra directe** :
  - **Réseau TCP 9100** : conversion ZPL `^GFA` en pur Python, sans dépendance lourde.
  - **USB / CUPS** : impression via `lp -d <imprimante>`.
  - Téléchargement secondaire en **PDF 10×15 cm**.

---

## Déploiement avec Docker Compose

1. Rendez-vous dans le dossier du projet :
   ```bash
   cd /mnt/SSD/Serveur/labelprint
   ```

2. Configurez vos identifiants dans un fichier `.env` (voir `.env.example`) et adaptez `docker-compose.yml` si besoin (IP de la Zebra, port, DPI, etc.) :
   ```bash
   cp .env.example .env
   nano .env
   ```

3. Construisez et démarrez le conteneur :
   ```bash
   docker compose up -d --build
   ```

4. Ouvrez l'interface dans votre navigateur :
   ```text
   http://<IP-DU-SERVEUR>:8085
   ```

Les paramètres et profils personnalisés sont persistés dans `./data/config.json`.

### Découverte automatique d'imprimantes sur le réseau local

Le bouton **« Rechercher des imprimantes »** dans les paramètres scanne le sous-réseau `/24` sur le port TCP `9100` (avec requête ZPL `~HI` pour identifier le modèle Zebra) ainsi que les imprimantes CUPS.

> [!TIP]
> Par défaut, Docker utilise un réseau *bridge* isolé du LAN. Pour que le scan réseau atteigne votre réseau local, décommentez `network_mode: host` dans `docker-compose.yml` (et commentez la section `ports:`, l'interface restera accessible sur le port `8085`).

### Mise à jour en un clic depuis l'interface web

Dans **Paramètres > Mise à jour**, si une nouvelle version est disponible sur GitHub, le bouton **« Mettre à jour maintenant »** exécute `git fetch` + `git reset --hard origin/main` puis redémarre le conteneur (`restart: unless-stopped`).

Pour que le conteneur ait accès au dépôt `.git`, décommentez la ligne suivante dans `docker-compose.yml` :
```yaml
volumes:
  - ./data:/data
  - .:/app
```

---

## Impression USB via CUPS (optionnel)

Si votre Zebra est branchée en USB sur le serveur hôte et configurée dans CUPS :

1. Dans `docker-compose.yml`, décommentez le montage du socket CUPS et la variable `CUPS_SERVER` :
   ```yaml
   environment:
     - PRINT_METHOD=cups
     - CUPS_PRINTER=Zebra_LP2844
     - CUPS_SERVER=/var/run/cups/cups.sock
   volumes:
     - ./data:/data
     - /var/run/cups/cups.sock:/var/run/cups/cups.sock
   ```
2. Redémarrez le conteneur : `docker compose up -d`.

---

## PWA & « Partager vers LabelPrint » sur Android

> [!NOTE]
> Les navigateurs mobiles exigent un accès **HTTPS** (ex. via reverse proxy Caddy/Nginx/Traefik) pour installer la PWA et activer le menu de partage Android (**Web Share Target API**).

1. Ouvrez LabelPrint dans **Chrome sur Android**.
2. Touchez le menu `⋮` → **Ajouter à l'écran d'accueil** / **Installer l'application**.
3. Ouvrez un PDF d'étiquette depuis Gmail, Vinted ou Fichiers, touchez **Partager**, puis sélectionnez **LabelPrint**.

---

## Tests locaux

```bash
pip install -r requirements.txt
pytest -v tests/
```
