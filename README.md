# MDV05 // DL-ENGINE

Application Windows autonome pour télécharger vidéos et musiques.

## Téléchargement

Récupère le dernier installateur sur la page [Releases](../../releases).

## Fonctionnalités

- Téléchargement YouTube, Vimeo, Dailymotion et 1000+ sites (via yt-dlp)
- Qualité jusqu'à 4K (MP4) ou audio MP3 192 kbps
- Playlists complètes
- Historique persistant
- Aucune installation de Python requise
- Aucun serveur : tout tourne sur votre machine

## Configuration requise

- Windows 10 ou 11 (64 bits)
- Connexion Internet

## Sécurité

- Communication locale chiffrée SSL
- Token CSRF sur chaque appel Python ↔ interface
- Aucune donnée envoyée à un serveur distant
- Historique stocké dans `%LOCALAPPDATA%\MDV05\data\`
- Téléchargements dans `%USERPROFILE%\Downloads\Mdownload\`

## Crédits

Ce logiciel embarque **FFmpeg** (version 9.1 essentials, build [gyan.dev](https://www.gyan.dev/ffmpeg/builds/)),
distribué sous licence GPLv3. Le code source de FFmpeg est disponible sur
[https://ffmpeg.org](https://ffmpeg.org).

## Licence

MIT (hors FFmpeg, voir ci-dessus).