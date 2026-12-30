"""Legge da Buffer le statistiche di TikTok e le salva nel repository PRIVATO.

Finiscono accanto a quelle di Instagram: riepilogo-tiktok.md e storico/tiktok-AAAA-MM-GG.json.
Buffer le aggiorna circa una volta al giorno e conosce solo i post usciti tramite Buffer.
I log di questo repository sono pubblici: qui non si stampano mai numeri.
"""
import datetime as dt
import json
from zoneinfo import ZoneInfo

import statistiche as s
import tiktok as t

PAGINE = 5  # 20 post per pagina: al massimo gli ultimi 100
ROMA = ZoneInfo("Europe/Rome")
# (nome in Buffer, titolo della colonna)
COLONNE = [("views", "Visualizzazioni"), ("reach", "Copertura"), ("reactions", "Mi piace"),
           ("comments", "Commenti"), ("shares", "Condivisioni"), ("engagementRate", "Interazione (%)"),
           ("averageTimeWatched", "Visione media (s)"), ("totalTimeWatched", "Visione totale (min)")]


def domanda(campi):
    return ("query S($a: String, $i: PostsInput!) { posts(first: 20, after: $a, input: $i) { "
            "edges { node { id text dueAt sentAt externalLink " + campi + " } } "
            "pageInfo { endCursor hasNextPage } } }")


def raccogli():
    org, cid, nome = t.canale()
    filtro = {"organizationId": org, "filter": {"channelIds": [cid], "status": ["sent"]},
              "sort": [{"field": "dueAt", "direction": "desc"}]}
    completa = domanda("metricsUpdatedAt metrics { type name value unit }")
    post, dopo = [], None
    for _ in range(PAGINE):
        try:
            pagina = t.chiedi(completa, a=dopo, i=filtro)["posts"]
        except t.p.Errore as e:
            try:  # senza le metriche funziona? Allora il problema e' il permesso della chiave
                t.chiedi(domanda(""), a=dopo, i=filtro)
            except t.p.Errore:
                raise e from None
            raise t.p.Errore("Buffer mostra i post di TikTok ma non le statistiche. Probabilmente la "
                             f"chiave BUFFER_TOKEN non ha il permesso insightsRead. ({e})") from None
        post += [x["node"] for x in pagina.get("edges") or []]
        dopo = pagina["pageInfo"].get("endCursor")
        if not pagina["pageInfo"].get("hasNextPage") or not dopo:
            break
    return {"canale": nome, "post": post}


def ora_italiana(testo):
    if not testo:
        return "-"
    return dt.datetime.fromisoformat(testo.replace("Z", "+00:00")).astimezone(ROMA).strftime("%Y-%m-%d %H:%M")


def numero(v):
    return "-" if v is None else f"{v:.1f}".removesuffix(".0")


def riepilogo(giorno, d):
    r = [f"# Statistiche TikTok di {d['canale']} al {giorno}", "",
         "Fonte: Buffer, solo post usciti tramite Buffer, con un ritardo fino a circa 24 ore.",
         "`-` = dato non disponibile. Uno 0 puo' anche voler dire che TikTok non ha fornito il dato.", "",
         "| Uscito il | Inizio didascalia | " + " | ".join(c for _, c in COLONNE)
         + " | Dati aggiornati al | Link |", "|" + "---|" * (len(COLONNE) + 4)]
    for m in d["post"]:
        valori = {x["type"]: x["value"] for x in m.get("metrics") or []}
        testo = " ".join((m.get("text") or "").split())[:60].replace("|", "/")
        r.append("| " + " | ".join(
            [ora_italiana(m.get("sentAt") or m.get("dueAt")), testo]
            + [numero(valori.get(k)) for k, _ in COLONNE]
            + [ora_italiana(m.get("metricsUpdatedAt")), m.get("externalLink") or "-"]) + " |")
    if not d["post"]:
        r.append("\nNessun post pubblicato tramite Buffer.")
    return "\n".join(r) + "\n"


def aggiorna():
    if not t.CHIAVE:
        print("::warning::Statistiche TikTok non attive: manca il Secret BUFFER_TOKEN.")
        return
    if not s.CHIAVE or not s.DOVE:
        print("::warning::Statistiche TikTok non attive: manca il Secret STATS_TOKEN.")
        return
    if not s.github("GET", "").get("private"):
        raise t.p.Errore("il repository delle statistiche non e' privato: non salvo niente")
    dati = raccogli()
    giorno = dt.datetime.now(ROMA).date().isoformat()
    s.scrivi(f"storico/tiktok-{giorno}.json", json.dumps(dati, indent=2, ensure_ascii=False) + "\n")
    s.scrivi("riepilogo-tiktok.md", riepilogo(giorno, dati))
    print("Statistiche TikTok salvate nel repository privato.")
    if dati["post"] and not any(m.get("metrics") for m in dati["post"]):
        print("::warning::Buffer non ha ancora statistiche per questi post: di solito arrivano entro 24 ore.")
