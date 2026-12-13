"""Accès HTTPS commun. L'application s'identifie par son nom, sans donnée personnelle."""
from __future__ import annotations

import socket
import urllib.error
import urllib.request

from config.version import VERSION

USER_AGENT = f"FusionComponentManager/{VERSION}"
TIMEOUT = 30


class OnlineError(RuntimeError):
    """Échec réseau ou réponse inattendue, avec un message lisible."""


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise OnlineError("Le site redirige vers une adresse non sécurisée")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_HttpsOnly)


def open_url(url: str, headers: dict | None = None):
    """Réponse ouverte, ou None si le serveur répond « non modifié »."""
    if not url.lower().startswith("https://"):
        raise OnlineError("Adresse refusée : seul HTTPS est accepté")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        return _opener.open(request, timeout=TIMEOUT)
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            return None
        texts = {401: "connexion requise", 403: "accès refusé par le site", 404: "fichier ou page introuvable",
                 416: "reprise impossible", 429: "trop de demandes, réessaie plus tard"}
        error = OnlineError(f"Erreur {exc.code} : {texts.get(exc.code, exc.reason)}")
        error.code = exc.code
        raise error from exc
    except (urllib.error.URLError, socket.timeout, OSError) as exc:
        raise OnlineError(f"Connexion impossible : {getattr(exc, 'reason', None) or exc}") from exc


def read(url: str, limit: int = 64 * 1024 * 1024) -> bytes:
    with open_url(url) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise OnlineError("Réponse anormalement volumineuse")
    return data
