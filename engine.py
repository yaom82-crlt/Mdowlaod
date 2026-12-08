# engine.py
import glob
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import uuid
from datetime import datetime
from pathlib import Path

import yt_dlp

# ---------------------------------------------------------------------------
# CHEMINS SÉCURISÉS (compatibles PyInstaller + Windows)
# ---------------------------------------------------------------------------

def _base_dir():
    """Retourne le dossier de base, compatible avec le mode développement et le mode packagé."""
    if getattr(sys, "frozen", False):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))

def get_data_dir():
    """Dossier de stockage des données (base de données), dans LOCALAPPDATA pour éviter les problèmes de permissions."""
    appdata = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = Path(appdata) / "MDV05" / "data"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)

def get_output_dir():
    """Dossier de téléchargement par défaut, visible par l'utilisateur."""
    downloads = Path.home() / "Downloads" / "Mdownload"
    downloads.mkdir(parents=True, exist_ok=True)
    return str(downloads)

DOSSIER_SORTIE = get_output_dir()
DB_PATH = os.path.join(get_data_dir(), "historique.db")

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")
INVALID_FILENAME_RE = re.compile(r'[<>:"/\\|?*]')

# ---------------------------------------------------------------------------
# UTILITAIRES
# ---------------------------------------------------------------------------

def nettoyer_message(texte: str) -> str:
    return ANSI_ESCAPE_RE.sub("", texte or "").strip()

def traduire_erreur(exc_msg: str) -> str:
    clean = nettoyer_message(exc_msg)
    lower = clean.lower()
    if "timed out" in lower or "read timed out" in lower:
        return "Délai réseau dépassé. Vérifiez votre connexion ou essayez une qualité plus légère."
    if "private video" in lower or "sign in" in lower:
        return "Vidéo privée ou nécessitant une connexion."
    if "not available in your country" in lower or "geo" in lower:
        return "Contenu bloqué dans votre région géographique."
    if "video unavailable" in lower:
        return "Vidéo indisponible ou supprimée."
    return clean

def nettoyer_nom_fichier(nom: str) -> str:
    clean = INVALID_FILENAME_RE.sub("_", (nom or "media").strip())
    return clean.rstrip(". ") or "media"

def formater_duree(secondes) -> str:
    if not secondes or secondes <= 0:
        return "--:--"
    total = int(secondes)
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    if h > 0:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"

def formater_octets(octets) -> str:
    if not octets or octets <= 0:
        return ""
    val = float(octets)
    for unit in ("o", "Ko", "Mo", "Go"):
        if val < 1024 or unit == "Go":
            if unit in ("o", "Ko"):
                return f"{int(val)} {unit}"
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} Go"

# ---------------------------------------------------------------------------
# FFMPEG (priorité au build embarqué, puis fallback système)
# ---------------------------------------------------------------------------

def trouver_ffmpeg():
    # 1. Embarqué dans l'exe (PyInstaller)
    base = _base_dir()
    for candidate in (
        os.path.join(base, "bin", "ffmpeg", "ffmpeg.exe"),
        os.path.join(base, "ffmpeg", "ffmpeg.exe"),
    ):
        if os.path.isfile(candidate):
            return os.path.abspath(candidate)

    # 2. PATH système
    in_path = shutil.which("ffmpeg")
    if in_path:
        return in_path

    # 3. Emplacements connus Windows
    candidates = [
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe",
        r"C:\ProgramData\chocolatey\bin\ffmpeg.exe",
    ]
    user_profile = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    if user_profile:
        winget_pattern = os.path.join(
            user_profile, "AppData", "Local", "Microsoft", "WinGet",
            "Packages", "*FFmpeg*", "**", "ffmpeg.exe",
        )
        scoop_pattern = os.path.join(
            user_profile, "scoop", "apps", "ffmpeg", "current", "bin", "ffmpeg.exe",
        )
        candidates.extend(glob.glob(winget_pattern, recursive=True))
        candidates.append(scoop_pattern)

    for path in candidates:
        if path and os.path.isfile(path):
            return os.path.abspath(path)
    return None

FFMPEG_PATH = trouver_ffmpeg()
FFMPEG_DISPONIBLE = FFMPEG_PATH is not None

# ---------------------------------------------------------------------------
# FICHIERS
# ---------------------------------------------------------------------------

def trouver_fichier_existant(dossier: str, titre: str, ext: str):
    titre_propre = nettoyer_nom_fichier(titre)
    extensions = [ext.lstrip(".")] if ext else ["mp4", "mkv", "webm", "mp3", "m4a"]
    for candidate_ext in extensions:
        chemin = os.path.join(dossier, f"{titre_propre}.{candidate_ext}")
        if os.path.isfile(chemin):
            return os.path.abspath(chemin)
    return None

def trouver_chemin_disponible(dossier: str, titre: str, ext: str) -> str:
    titre_propre = nettoyer_nom_fichier(titre)
    ext_propre = (ext or "mp4").lstrip(".")
    chemin_base = os.path.join(dossier, f"{titre_propre}.{ext_propre}")
    if not os.path.exists(chemin_base):
        return os.path.abspath(chemin_base)
    index = 1
    while True:
        candidat = os.path.join(dossier, f"{titre_propre} ({index}).{ext_propre}")
        if not os.path.exists(candidat):
            return os.path.abspath(candidat)
        index += 1

def resoudre_chemin_item(item: dict):
    chemin = (item.get("chemin_fichier") or "").strip()
    if chemin and os.path.exists(chemin):
        return os.path.abspath(chemin)
    titre = item.get("titre") or ""
    qualite = item.get("qualite") or ""
    ext = "mp3" if qualite == "mp3" else ""
    trouve = trouver_fichier_existant(DOSSIER_SORTIE, titre, ext)
    if trouve:
        return trouve
    dossier_playlist = os.path.join(DOSSIER_SORTIE, nettoyer_nom_fichier(titre))
    if os.path.isdir(dossier_playlist):
        return os.path.abspath(dossier_playlist)
    return None

def ouvrir_sur_systeme(chemin: str, reveler_dossier: bool = False):
    cible = os.path.abspath(chemin)
    if sys.platform.startswith("win"):
        if reveler_dossier:
            if os.path.isfile(cible):
                subprocess.Popen(["explorer", "/select,", cible])
            else:
                os.startfile(cible)
        else:
            os.startfile(cible)
    elif sys.platform == "darwin":
        if reveler_dossier:
            subprocess.Popen(["open", "-R", cible])
        else:
            subprocess.Popen(["open", cible])
    else:
        dossier = os.path.dirname(cible) if (reveler_dossier and os.path.isfile(cible)) else cible
        subprocess.Popen(["xdg-open", dossier])

# ---------------------------------------------------------------------------
# BASE DE DONNÉES
# ---------------------------------------------------------------------------

db_lock = threading.Lock()

def init_db():
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS historique (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    titre TEXT NOT NULL,
                    url TEXT NOT NULL,
                    qualite TEXT NOT NULL,
                    type_media TEXT NOT NULL,
                    statut TEXT NOT NULL,
                    message TEXT,
                    chemin_fichier TEXT,
                    date_telechargement TEXT NOT NULL
                )
            """)
            cols = [row[1] for row in conn.execute("PRAGMA table_info(historique)").fetchall()]
            if "chemin_fichier" not in cols:
                conn.execute("ALTER TABLE historique ADD COLUMN chemin_fichier TEXT")
            conn.commit()
        finally:
            conn.close()

def ajouter_historique(titre, url, qualite, type_media, statut, message, chemin_fichier=""):
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            conn.execute("""
                INSERT INTO historique
                (titre, url, qualite, type_media, statut, message, chemin_fichier, date_telechargement)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (titre, url, qualite, type_media, statut, message, chemin_fichier, date_str))
            conn.commit()
        finally:
            conn.close()

def lire_historique(limit: int = 40):
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT * FROM historique ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            items = []
            for r in rows:
                d = dict(r)
                chemin = resoudre_chemin_item(d)
                d["chemin_fichier"] = chemin or ""
                d["file_exists"] = bool(chemin and os.path.exists(chemin))
                items.append(d)
            return items
        finally:
            conn.close()

def lire_item_historique(item_id: int):
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute("SELECT * FROM historique WHERE id = ?", (item_id,)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

def supprimer_item_historique(item_id: int):
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            conn.execute("DELETE FROM historique WHERE id = ?", (item_id,))
            conn.commit()
        finally:
            conn.close()

# ---------------------------------------------------------------------------
# MOTEUR DE TÉLÉCHARGEMENT
# ---------------------------------------------------------------------------

jobs = {}
jobs_lock = threading.Lock()

def build_format_string(qualite: str, ffmpeg_ok: bool) -> str:
    if qualite == "mp3":
        return "bestaudio[ext=m4a]/bestaudio/best"
    if not ffmpeg_ok:
        if qualite == "1080p":
            return "best[height<=1080][ext=mp4]/best[height<=1080]/best"
        if qualite == "720p":
            return "best[height<=720][ext=mp4]/best[height<=720]/best"
        return "best[ext=mp4]/best"
    if qualite == "1080p":
        return "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=1080]+bestaudio/best[height<=1080]/best"
    if qualite == "720p":
        return "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=720]+bestaudio/best[height<=720]/best"
    return "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best[ext=mp4]/best"

def run_download_job(job_id, url, qualite, telecharger_playlist, forcer_redownload=False):
    ffmpeg_path = trouver_ffmpeg()
    ffmpeg_ok = ffmpeg_path is not None
    type_media = "Audio (MP3)" if qualite == "mp3" else "Vidéo (MP4)"
    ext_cible = "mp3" if qualite == "mp3" else "mp4"
    titre_global = url
    fichier_final = ""

    def progress_hook(d):
        nonlocal titre_global, fichier_final
        status = d.get("status")
        with jobs_lock:
            job = jobs.get(job_id)
            if not job:
                return
            info_dict = d.get("info_dict") or {}
            titre_actuel = info_dict.get("title") or job.get("current_title") or "Préparation..."
            if titre_actuel != "Préparation...":
                titre_global = titre_actuel
            playlist_index = info_dict.get("playlist_index")
            playlist_count = info_dict.get("n_entries") or info_dict.get("playlist_count")
            if playlist_index and playlist_count:
                job["playlist_info"] = f"Élément {playlist_index} / {playlist_count}"
            elif playlist_index:
                job["playlist_info"] = f"Élément #{playlist_index}"
            job["current_title"] = titre_actuel

            if status == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                downloaded = d.get("downloaded_bytes", 0)
                if total and total > 0:
                    pct = round((downloaded / total) * 100, 1)
                    job["progress"] = min(max(pct, 0.0), 99.0)
                    job["size_info"] = f"{formater_octets(downloaded)} / {formater_octets(total)}"
                else:
                    pct_str = str(d.get("_percent_str", "0%")).replace("%", "").strip()
                    try:
                        job["progress"] = min(max(float(pct_str), 0.0), 99.0)
                    except ValueError:
                        pass
                    if downloaded:
                        job["size_info"] = formater_octets(downloaded)
                speed = nettoyer_message(str(d.get("_speed_str", "")))
                eta = nettoyer_message(str(d.get("_eta_str", "")))
                details = []
                if job.get("size_info"):
                    details.append(job["size_info"])
                if speed:
                    details.append(f"Vitesse : {speed}")
                if eta:
                    details.append(f"ETA : {eta}")
                job["message"] = f"Téléchargement : {titre_actuel}" + (
                    f" ({' · '.join(details)})" if details else ""
                )
            elif status == "finished":
                fn = d.get("filename")
                if fn:
                    fichier_final = os.path.abspath(fn)
                job["progress"] = 99.0
                job["message"] = f"Conversion… ({titre_actuel})"

    def postprocessor_hook(d):
        nonlocal fichier_final
        status = d.get("status")
        if status in ("started", "processing"):
            with jobs_lock:
                if job_id in jobs:
                    jobs[job_id]["progress"] = 99.2
                    jobs[job_id]["message"] = "Conversion… (fusion audio/vidéo ou encodage avec FFmpeg)"
        elif status == "finished":
            info_dict = d.get("info_dict") or {}
            fp = info_dict.get("filepath")
            if fp:
                fichier_final = os.path.abspath(fp)

    base_opts = {
        "format": build_format_string(qualite, ffmpeg_ok),
        "noplaylist": not telecharger_playlist,
        "socket_timeout": 90,
        "retries": 20,
        "fragment_retries": 20,
        "file_access_retries": 10,
        "skip_unavailable_fragments": True,
        "http_chunk_size": 10485760,
        "continuedl": True,
        "quiet": True,
        "no_warnings": True,
    }
    if ffmpeg_path:
        base_opts["ffmpeg_location"] = ffmpeg_path
    if qualite == "mp3":
        base_opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }]
    elif ffmpeg_ok:
        base_opts["merge_output_format"] = "mp4"

    try:
        with jobs_lock:
            jobs[job_id]["status"] = "running"
            jobs[job_id]["message"] = "Analyse du lien et vérification des fichiers existants..."

        if not telecharger_playlist:
            probe_opts = {**base_opts, "skip_download": True}
            with yt_dlp.YoutubeDL(probe_opts) as ydl:
                info = ydl.extract_info(url, download=False)
            titre_video = info.get("title", "Video") if isinstance(info, dict) else "Video"
            titre_global = titre_video
            ext_detectee = (info.get("ext") if isinstance(info, dict) else None) or ext_cible
            if qualite == "mp3":
                ext_detectee = "mp3"
            elif ffmpeg_ok:
                ext_detectee = "mp4"
            existant = trouver_fichier_existant(DOSSIER_SORTIE, titre_video, ext_detectee)
            if existant and not forcer_redownload:
                msg_exist = f"Le fichier '{os.path.basename(existant)}' existe déjà."
                with jobs_lock:
                    jobs[job_id]["status"] = "exists"
                    jobs[job_id]["progress"] = 100.0
                    jobs[job_id]["current_title"] = titre_video
                    jobs[job_id]["existing_file"] = os.path.basename(existant)
                    jobs[job_id]["file_path"] = existant
                    jobs[job_id]["message"] = msg_exist
                ajouter_historique(titre_video, url, qualite, type_media, "Existant", msg_exist, existant)
                return
            if existant and forcer_redownload:
                chemin_cible = trouver_chemin_disponible(DOSSIER_SORTIE, titre_video, ext_detectee)
                base_sans_ext = os.path.splitext(chemin_cible)[0]
                outtmpl_cible = base_sans_ext + ".%(ext)s"
                fichier_final = chemin_cible
            else:
                titre_propre = nettoyer_nom_fichier(titre_video)
                outtmpl_cible = os.path.join(DOSSIER_SORTIE, f"{titre_propre}.%(ext)s")
                fichier_final = os.path.abspath(os.path.join(DOSSIER_SORTIE, f"{titre_propre}.{ext_detectee}"))
            dl_opts = {
                **base_opts,
                "outtmpl": outtmpl_cible,
                "progress_hooks": [progress_hook],
                "postprocessor_hooks": [postprocessor_hook],
            }
            with yt_dlp.YoutubeDL(dl_opts) as ydl:
                ydl.extract_info(url, download=True)
            if not os.path.isfile(fichier_final):
                base_check = os.path.splitext(fichier_final)[0]
                for ext_alt in ("mp4", "mp3", "mkv", "webm", "m4a"):
                    if os.path.isfile(f"{base_check}.{ext_alt}"):
                        fichier_final = f"{base_check}.{ext_alt}"
                        break
        else:
            outtmpl_playlist = os.path.join(
                DOSSIER_SORTIE, "%(playlist_title)s", "%(playlist_index)s - %(title)s.%(ext)s"
            )
            dl_opts = {
                **base_opts,
                "outtmpl": outtmpl_playlist,
                "progress_hooks": [progress_hook],
                "postprocessor_hooks": [postprocessor_hook],
            }
            with yt_dlp.YoutubeDL(dl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if isinstance(info, dict) and info.get("title"):
                    titre_global = info["title"]
                    dossier_pl = os.path.join(DOSSIER_SORTIE, nettoyer_nom_fichier(titre_global))
                    if os.path.isdir(dossier_pl):
                        fichier_final = os.path.abspath(dossier_pl)

        msg_ok = f"Terminé : {titre_global}"
        with jobs_lock:
            jobs[job_id]["status"] = "completed"
            jobs[job_id]["progress"] = 100.0
            jobs[job_id]["current_title"] = titre_global
            jobs[job_id]["file_path"] = fichier_final
            jobs[job_id]["message"] = msg_ok
        ajouter_historique(titre_global, url, qualite, type_media, "Succès", msg_ok, fichier_final)

    except Exception as exc:
        msg_err = f"Erreur : {traduire_erreur(str(exc))}"
        with jobs_lock:
            jobs[job_id]["status"] = "error"
            jobs[job_id]["message"] = msg_err
        ajouter_historique(titre_global, url, qualite, type_media, "Erreur", msg_err, "")

# ---------------------------------------------------------------------------
# API MÉTIER (appelée par ApiBridge ou Flask)
# ---------------------------------------------------------------------------

def start_job(url: str, qualite: str, playlist: bool, force: bool) -> str:
    job_id = str(uuid.uuid4())
    with jobs_lock:
        jobs[job_id] = {
            "id": job_id, "url": url, "qualite": qualite,
            "playlist": playlist, "force": force,
            "status": "queued", "progress": 0.0,
            "current_title": "", "playlist_info": "", "size_info": "",
            "existing_file": "", "file_path": "",
            "message": "En attente de démarrage...",
        }
    threading.Thread(
        target=run_download_job,
        args=(job_id, url, qualite, playlist, force),
        daemon=True,
    ).start()
    return job_id

def get_status(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
    if not job:
        return {"error": "Tâche introuvable."}
    return job

def preview_media(url: str, qualite: str = "max"):
    if not url:
        return {"error": "URL manquante."}
    opts = {
        "skip_download": True, "noplaylist": True,
        "socket_timeout": 30, "quiet": True, "no_warnings": True,
    }
    if FFMPEG_PATH:
        opts["ffmpeg_location"] = FFMPEG_PATH
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        if not isinstance(info, dict):
            return {"error": "Impossible de lire les métadonnées."}
        titre = info.get("title") or "Sans titre"
        chaine = info.get("uploader") or info.get("channel") or "Source inconnue"
        duree = formater_duree(info.get("duration"))
        thumbnail = info.get("thumbnail") or ""
        est_playlist = bool(info.get("entries")) or ("list=" in url)
        taille_estimee = info.get("filesize") or info.get("filesize_approx")
        heights = sorted({
            int(f["height"]) for f in (info.get("formats") or [])
            if f.get("height") and f.get("vcodec") != "none"
        }, reverse=True)
        resolutions = [f"{h}p" for h in heights[:5]]
        ext_cible = "mp3" if qualite == "mp3" else ("mp4" if FFMPEG_DISPONIBLE else (info.get("ext") or "mp4"))
        existant = trouver_fichier_existant(DOSSIER_SORTIE, titre, ext_cible)
        return {
            "title": titre, "channel": chaine, "duration": duree,
            "thumbnail": thumbnail, "is_playlist": est_playlist,
            "resolutions": resolutions,
            "estimated_size": formater_octets(taille_estimee) or "Variable",
            "existing_file": os.path.basename(existant) if existant else "",
        }
    except Exception as exc:
        return {"error": traduire_erreur(str(exc))}

def open_history_file(item_id: int):
    item = lire_item_historique(item_id)
    if not item:
        return {"error": "Entrée introuvable."}
    chemin = resoudre_chemin_item(item)
    if not chemin or not os.path.exists(chemin):
        return {"error": "Fichier introuvable sur le disque."}
    try:
        ouvrir_sur_systeme(chemin, reveler_dossier=False)
        return {"ok": True}
    except Exception as exc:
        return {"error": str(exc)}

def open_history_folder(item_id: int):
    item = lire_item_historique(item_id)
    if not item:
        return {"error": "Entrée introuvable."}
    chemin = resoudre_chemin_item(item)
    cible = chemin if (chemin and os.path.exists(chemin)) else DOSSIER_SORTIE
    try:
        ouvrir_sur_systeme(cible, reveler_dossier=bool(chemin))
        return {"ok": True}
    except Exception as exc:
        return {"error": str(exc)}

def open_job_file(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
    if not job:
        return {"error": "Tâche introuvable."}
    chemin = job.get("file_path") or ""
    if not chemin or not os.path.exists(chemin):
        return {"error": "Fichier non disponible."}
    try:
        ouvrir_sur_systeme(chemin, reveler_dossier=False)
        return {"ok": True}
    except Exception as exc:
        return {"error": str(exc)}

def open_output_dir():
    try:
        ouvrir_sur_systeme(DOSSIER_SORTIE, reveler_dossier=False)
        return {"ok": True}
    except Exception as exc:
        return {"error": str(exc)}

init_db()