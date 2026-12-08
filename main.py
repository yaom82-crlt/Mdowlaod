# main.py
import webview
import engine


class ApiBridge:
    """Expose les méthodes métier au JavaScript via pywebview.api."""

    def _check(self, token):
        """Valide le Token CSRF pour empêcher les appels non autorisés."""
        if token != webview.token:
            raise ValueError("Token de sécurité invalide.")

    def preview(self, token, url, qualite="max"):
        self._check(token)
        return engine.preview_media(url, qualite)

    def download(self, token, url, qualite, playlist, force):
        self._check(token)
        job_id = engine.start_job(url, qualite, bool(playlist), bool(force))
        return {"job_id": job_id}

    def status(self, token, job_id):
        self._check(token)
        return engine.get_status(job_id)

    def history(self, token):
        self._check(token)
        return {"items": engine.lire_historique(40)}

    def delete_history(self, token, item_id):
        self._check(token)
        engine.supprimer_item_historique(int(item_id))
        return {"ok": True}

    def open_file(self, token, item_id):
        self._check(token)
        return engine.open_history_file(int(item_id))

    def open_folder(self, token, item_id):
        self._check(token)
        return engine.open_history_folder(int(item_id))

    def open_job_file(self, token, job_id):
        self._check(token)
        return engine.open_job_file(job_id)

    def open_output_dir(self, token):
        self._check(token)
        return engine.open_output_dir()

    def output_dir(self, token):
        self._check(token)
        return {"path": engine.DOSSIER_SORTIE}

    def paste_clipboard(self, token):
        """Fallback si navigator.clipboard échoue (certaines versions de WebView2)."""
        self._check(token)
        try:
            import tkinter
            r = tkinter.Tk()
            r.withdraw()
            text = r.clipboard_get()
            r.destroy()
            return {"text": text}
        except Exception:
            return {"text": ""}


def main():
    api = ApiBridge()
    window = webview.create_window(
        "Mdownload",
        "index.html",
        js_api=api,
        width=1100,
        height=750,
        min_size=(800, 560),
        text_select=True,
    )
    # ssl=True : chiffre la communication locale
    # private_mode=True : ne persiste aucune donnée de session
    # http_server=True : sert les fichiers statiques (logo.png, etc.)
    webview.start(ssl=True, private_mode=True, http_server=True)
    return window


if __name__ == "__main__":
    main()