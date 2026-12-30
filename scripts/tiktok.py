"""Manda a TikTok, tramite Buffer, lo stesso post preparato per Instagram.

Al massimo un post per esecuzione, solo reel, immagini singole e caroselli (niente storie).
tiktok.json viene salvato PRIMA dell'invio: un post non parte mai due volte.
"""
import datetime as dt
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

import pubblica as p

CHIAVE = os.environ.get("BUFFER_TOKEN", "").strip()
API = os.environ.get("BUFFER_API", "https://api.buffer.com")
CARICA = os.environ.get("BUFFER_UPLOAD", "https://uploads.buffer.com/uploads/url")
INIZIO = dt.date(2026, 12, 28)  # i giorni precedenti erano gia' programmati a mano


def chiama(url, dati):
    r = urllib.request.Request(url, data=json.dumps(dati).encode(), method="POST", headers={
        "Authorization": f"Bearer {CHIAVE}", "Content-Type": "application/json",
        "User-Agent": "daisy-publisher"})
    try:
        with urllib.request.urlopen(r, timeout=120) as x:
            return json.load(x)
    except urllib.error.HTTPError as e:
        testo = e.read().decode(errors="replace").replace(CHIAVE, "***")[:400]
        raise p.Errore(f"Buffer ha risposto {e.code}: {testo}") from None
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise p.Errore(f"Buffer non raggiungibile: {type(e).__name__}") from None


def chiedi(query, **variabili):
    r = chiama(API, {"query": query, "variables": variabili})
    if r.get("errors"):
        raise p.Errore("Buffer: " + "; ".join(str(e.get("message")) for e in r["errors"])[:400])
    return r["data"]


def canale():
    """Restituisce (organizzazione, id, nome) dell'unico canale TikTok collegato."""
    trovati = []
    for o in chiedi("query { account { organizations { id } } }")["account"]["organizations"]:
        q = ("query C($o: OrganizationId!) { channels(input: {organizationId: $o}) "
             "{ id name service isDisconnected isLocked } }")
        trovati += [(o["id"], c) for c in chiedi(q, o=o["id"])["channels"] if c["service"] == "tiktok"]
    if len(trovati) != 1:
        raise p.Errore(f"canali TikTok trovati su Buffer: {len(trovati)}, ne serve uno solo")
    org, c = trovati[0]
    if c["isDisconnected"] or c["isLocked"]:
        raise p.Errore("il TikTok di Daisy va ricollegato su Buffer")
    return org, c["id"], c["name"]


def importa(org, url, nome):
    """Fa scaricare il file a Buffer e aspetta che sia pronto."""
    a = chiama(CARICA, {"url": url, "metadata": {"filename": nome, "organizationId": org}})
    pausa = p.ATTESA / 2
    for _ in range(12):
        if a.get("status") == "ready":
            return a["id"]
        if a.get("status") == "failed":
            break
        time.sleep(pausa)
        pausa = min(pausa * 2, 60)
        q = ("query A($o: OrganizationId!, $i: [AssetId!]) { assets(input: {organizationId: $o, ids: $i}) "
             "{ edges { node { id status } } } }")
        nodi = chiedi(q, o=org, i=[a["id"]])["assets"]["edges"]
        a = nodi[0]["node"] if nodi else a
    raise p.Errore(f"Buffer non riesce a leggere {nome}")


def durata_ms(f):
    """Durata di un MP4 in millisecondi, letta dal blocco mvhd; None se non si trova."""
    dati = f.read_bytes()
    i = dati.rfind(b"mvhd")
    if i < 0:
        return None
    lungo = dati[i + 4] == 1  # la versione 1 usa date e durata a 64 bit
    q = i + (24 if lungo else 16)
    scala = int.from_bytes(dati[q:q + 4], "big")
    durata = int.from_bytes(dati[q + 4:q + (12 if lungo else 8)], "big")
    return durata * 1000 // scala if scala else None


def copertina(c):
    """Per i reel sceglie il file e il punto (ms) da usare come copertina.

    TikTok accetta come copertina solo un fotogramma del video: tiktok.mp4 e' il reel con la cover
    negli ultimi 0,5 secondi. Se manca o non va bene si usa video.mp4, senza copertina.
    """
    f = c / "tiktok.mp4"
    if not f.is_file():
        print(f"::warning::{c.name}: manca tiktok.mp4, su TikTok esce senza la cover")
        return "video.mp4", None
    durata = durata_ms(f) if b"ftyp" in f.read_bytes()[:32] else None
    if not durata or durata < 1000:
        print(f"::warning::{c.name}: tiktok.mp4 non leggibile, su TikTok esce senza la cover")
        return "video.mp4", None
    return f.name, durata - 250


def da_inviare(oggi):
    for c in sorted(x for x in p.POSTS.iterdir() if x.is_dir()):
        m = p.NOME.match(c.name)
        if not m or (c / "tiktok.json").exists():
            continue
        try:
            data = dt.date.fromisoformat(m[1])
        except ValueError:
            continue
        if not INIZIO <= data <= oggi:
            continue
        problema, slide = p.controlla(c)
        if not problema:  # i problemi li segnala gia' la parte di Instagram
            return c, slide
    return None


def invia(oggi, solo_controllo):
    if not CHIAVE:
        print("::warning::TikTok non attivo: manca il Secret BUFFER_TOKEN.")
        return
    org, cid, nome = canale()
    print(f"TikTok collegato: {nome}")
    scelta = da_inviare(oggi)
    print(f"TikTok da pubblicare: {scelta[0].name if scelta else 'niente'}")
    if solo_controllo or not scelta:
        return
    c, slide = scelta
    base = f"https://raw.githubusercontent.com/{p.REPO}/{p.git('rev-parse', 'HEAD')}/" + \
        urllib.parse.quote(c.as_posix())
    punto = None
    if slide:
        tipo, file = "image", slide
    else:
        video, punto = copertina(c)
        tipo, file = "video", [video]
    try:
        media = [{tipo: {"id": importa(org, f"{base}/{f}", f)}} for f in file]
    except p.Errore as e:
        print(f"Caricamento su Buffer non riuscito ({e}); provo con l'indirizzo diretto.")
        media = [{tipo: {"url": f"{base}/{f}"}} for f in file]
    if punto is not None:
        media[0]["video"]["metadata"] = {"thumbnailOffset": punto}
    dati = {"channelId": cid, "text": (c / "caption.txt").read_text(encoding="utf-8-sig").strip(),
            "schedulingType": "automatic", "mode": "shareNow", "assets": media}
    if not slide:  # i reel hanno una voce generata con l'AI: TikTok chiede di segnalarlo
        dati["metadata"] = {"tiktok": {"isAiGenerated": True}}
    salva = lambda msg, **s: p.salva(c, f"{msg}: {c.as_posix()}", nome="tiktok.json", **s)
    salva("TikTok in invio", stato="in_invio")
    riprova = (f"\nControlla su TikTok se {c.name} e' uscito. Se NON e' uscito, cancella il suo "
               "tiktok.json per riprovare.")
    q = ("mutation P($i: CreatePostInput!) { createPost(input: $i) { __typename "
         "... on PostActionSuccess { post { id } } ... on MutationError { message } } }")
    try:
        r = chiedi(q, i=dati)["createPost"]
        if "post" not in r and punto is not None:  # rifiutato, quindi non creato: riprova senza cover
            print(f"::warning::Buffer ha rifiutato il post con la cover ({r.get('message')}); riprovo senza.")
            media[0]["video"].pop("metadata")
            r = chiedi(q, i=dati)["createPost"]
        if "post" not in r:
            raise p.Errore(f"Buffer ha rifiutato il post: {r.get('message')}")
    except p.Errore as e:
        raise p.Errore(f"{e}{riprova}") from None
    pid, stato = r["post"]["id"], {}
    q = "query S($i: PostId!) { post(input: {id: $i}) { status externalLink error { message } } }"
    for _ in range(40):
        time.sleep(p.ATTESA)
        try:
            stato = chiedi(q, i=pid)["post"]
        except p.Errore:
            continue
        if stato["status"] in ("sent", "error"):
            break
    if stato.get("status") == "error":
        salva("TikTok non riuscito", stato="errore", id_buffer=pid)
        raise p.Errore(f"TikTok: {(stato.get('error') or {}).get('message')}{riprova}")
    if stato.get("status") != "sent":
        raise p.Errore(f"TikTok: Buffer sta ancora lavorando su {c.name}, controlla tra poco sul profilo")
    salva("Pubblicato su TikTok", stato="pubblicato", id_buffer=pid, link=stato.get("externalLink"))
    print(f"Pubblicato su TikTok {c.name}: {stato.get('externalLink')}")
