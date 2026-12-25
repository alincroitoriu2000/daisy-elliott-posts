"""Legge le statistiche di Instagram e le salva nel repository PRIVATO.

I log di questo repository sono pubblici: qui non si stampano mai numeri.
"""
import base64
import datetime as dt
import json
import os
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

import pubblica as p

CHIAVE = os.environ.get("STATS_TOKEN", "").strip()
DOVE = os.environ.get("STATS_REPO", "").strip()
GITHUB = os.environ.get("GH_API", "https://api.github.com")
BASE = ["reach", "views", "saved", "shares", "total_interactions"]


def github(metodo, percorso, dati=None):
    r = urllib.request.Request(
        f"{GITHUB}/repos/{DOVE}{percorso}", method=metodo,
        data=json.dumps(dati).encode() if dati else None,
        headers={"Authorization": f"Bearer {CHIAVE}", "Accept": "application/vnd.github+json",
                 "User-Agent": "daisy-publisher"})
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            return json.load(x)
    except urllib.error.HTTPError as e:
        if e.code == 404 and metodo == "GET" and percorso:
            return None
        raise p.Errore(f"repository delle statistiche: GitHub ha risposto {e.code}. "
                       "Controlla il Secret STATS_TOKEN.") from None
    except (urllib.error.URLError, TimeoutError):
        raise p.Errore("repository delle statistiche non raggiungibile") from None


def scrivi(nome, testo):
    vecchio = github("GET", f"/contents/{nome}")
    dati = {"message": f"Statistiche: {nome}", "content": base64.b64encode(testo.encode()).decode()}
    if vecchio:
        dati["sha"] = vecchio["sha"]
    github("PUT", f"/contents/{nome}", dati)


def metriche(mid, nomi):
    """Chiede le metriche insieme; se una non e' valida, le chiede una alla volta."""
    def leggi(elenco):
        dati = p.api("GET", f"{mid}/insights", metric=",".join(elenco))["data"]
        return {d["name"]: d["values"][0]["value"] if d.get("values")
                else d.get("total_value", {}).get("value") for d in dati}
    try:
        return leggi(nomi)
    except p.Errore:
        esito = {}
        for n in nomi:
            try:
                esito.update(leggi([n]))
            except p.Errore:
                pass
        return esito


def raccogli():
    campi = "id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count"
    profilo = p.api("GET", p.IO, fields="username,followers_count,media_count")
    post = p.api("GET", p.IO + "/media", fields=campi, limit="30")["data"]
    for m in post:
        reel = m.get("media_product_type") == "REELS"
        m["statistiche"] = metriche(m["id"], BASE + (["ig_reels_avg_watch_time"] if reel else []))
    storie = p.api("GET", p.IO + "/stories", fields="id,media_type,timestamp,permalink").get("data", [])
    for m in storie:
        m["statistiche"] = metriche(m["id"], ["reach", "views", "replies", "shares"])
    return {"profilo": profilo, "post": post, "storie_ultime_24_ore": storie}


def riepilogo(giorno, d):
    r = [f"# Statistiche di @{d['profilo'].get('username')} al {giorno}", "",
         f"Follower: {d['profilo'].get('followers_count')}", "",
         "| Data | Tipo | Inizio didascalia | Copertura | Visualizzazioni | Mi piace | Commenti "
         "| Salvataggi | Condivisioni | Visione media (s) |", "|" + "---|" * 10]
    for m in d["post"]:
        s = m["statistiche"]
        attesa = s.get("ig_reels_avg_watch_time")
        testo = " ".join((m.get("caption") or "").split())[:60].replace("|", "/")
        tipo = "reel" if m.get("media_product_type") == "REELS" else (
            "carosello" if m["media_type"] == "CAROUSEL_ALBUM" else "post")
        r.append("| " + " | ".join(str("-" if v is None else v) for v in [
            m["timestamp"][:10], tipo, testo, s.get("reach"), s.get("views"), m.get("like_count"),
            m.get("comments_count"), s.get("saved"), s.get("shares"),
            None if attesa is None else round(attesa / 1000, 1)]) + " |")
    return "\n".join(r) + "\n"


def aggiorna():
    if not CHIAVE or not DOVE:
        print("::warning::Statistiche non attive: manca il Secret STATS_TOKEN.")
        return
    if not github("GET", "").get("private"):
        raise p.Errore("il repository delle statistiche non e' privato: non salvo niente")
    dati = raccogli()
    if dati["post"] and not any(m["statistiche"] for m in dati["post"]):
        raise p.Errore("nessuna statistica leggibile: controlla il permesso instagram_manage_insights")
    giorno = dt.datetime.now(ZoneInfo("Europe/Rome")).date().isoformat()
    scrivi(f"storico/{giorno}.json", json.dumps(dati, indent=2, ensure_ascii=False) + "\n")
    scrivi("riepilogo.md", riepilogo(giorno, dati))
    print("Statistiche salvate nel repository privato.")
