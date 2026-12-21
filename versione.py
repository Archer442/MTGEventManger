"""Versione dell'app e controllo degli aggiornamenti su GitHub Releases."""
import json
import re
import urllib.request

# Da aumentare a ogni release, con lo stesso numero del tag su GitHub (es. tag "v2.2.0")
VERSIONE = "2.4.0"
REPO_GITHUB = "Archer442/MTGEventManger"
PAGINA_RELEASE = f"https://github.com/{REPO_GITHUB}/releases/latest"


def _numeri(versione):
    """'v2.10.1' -> (2, 10, 1)."""
    return tuple(int(n) for n in re.findall(r"\d+", str(versione))[:3])


def controlla_aggiornamenti(timeout=5):
    """
    Chiede a GitHub qual è l'ultima release pubblicata. Restituisce (versione, url) se è più
    recente di quella in uso, altrimenti None. Non scarica né installa nulla.
    """
    richiesta = urllib.request.Request(
        f"https://api.github.com/repos/{REPO_GITHUB}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "MTGA-Event-Manager"},
    )
    with urllib.request.urlopen(richiesta, timeout=timeout) as risposta:
        dati = json.load(risposta)
    tag = str(dati.get("tag_name") or "")
    if dati.get("draft") or dati.get("prerelease") or not _numeri(tag):
        return None
    if _numeri(tag) > _numeri(VERSIONE):
        url = str(dati.get("html_url") or "")
        return tag.lstrip("vV"), url if url.startswith("https://github.com/") else PAGINA_RELEASE
    return None
