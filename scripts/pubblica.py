"""Pubblica su Instagram la storia di oggi e il prossimo post in coda (al massimo uno).

Coda: posts/AAAA-MM-GG-titolo/ con caption.txt, commento.txt (facoltativo) e
  - reel:      video.mp4 e cover.jpg
  - post:      una sola immagine 01.jpg
  - carosello: da 2 a 10 immagini 01.jpg, 02.jpg, ...
Esce il post piu' vecchio con data <= oggi (ora italiana) senza stato.json.
Storia: stories/AAAA-MM-GG/ con storia.jpg oppure storia.mp4. Esce solo nel suo giorno.
stato.json viene salvato su GitHub PRIMA di pubblicare: se qualcosa si
interrompe a meta', il post resta fermo e non esce due volte.
"""
import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

TOKEN = os.environ.get("IG_TOKEN", "").strip()
# I token "Instagram Login" iniziano con IG; quelli "Unified Login" usano graph.facebook.com.
VECCHIO = TOKEN.startswith("IG")
API = os.environ.get("IG_API") or (
    "https://graph.instagram.com/v24.0" if VECCHIO else "https://graph.facebook.com/v27.0")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
MODO = os.environ.get("MODO", "pubblica")
PROVA = os.environ.get("SOLO_CONTROLLO", "") == "true"
ATTESA = float(os.environ.get("ATTESA", "10"))
POSTS = pathlib.Path("posts")
STORIE = pathlib.Path("stories")
IO = "me"  # ID dell'account, impostato in main()
NOME = re.compile(r"^(\d{4}-\d{2}-\d{2})(-.+)?$")


problemi = []


def salta(nome, motivo):
    problemi.append(nome)
    print(f"::warning::{nome}: {motivo}, saltato")


class Errore(Exception):
    pass


def api(metodo, percorso, **dati):
    url, corpo = f"{API}/{percorso}", None
    if metodo == "GET":
        url += "?" + urllib.parse.urlencode({**dati, "access_token": TOKEN})
    else:
        corpo = urllib.parse.urlencode({**dati, "access_token": TOKEN}).encode()
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, data=corpo, method=metodo), timeout=90
        ) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        testo = e.read().decode(errors="replace").replace(TOKEN, "***")
        raise Errore(f"Instagram ha risposto {e.code}: {testo}") from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise Errore(f"Instagram non raggiungibile: {type(e).__name__}") from None


def trova_account():
    """Restituisce l'ID dell'unico account Instagram collegato al token."""
    if VECCHIO:
        return "me"
    fisso = os.environ.get("IG_ACCOUNT_ID", "").strip()
    if fisso:
        return fisso
    trovati = set()
    try:
        dati = api("GET", "me/assigned_instagram_accounts", fields="id")["data"]
        trovati = {str(x["id"]) for x in dati}
    except (Errore, KeyError):
        pass
    if not trovati:
        try:
            info = api("GET", "debug_token", input_token=TOKEN)["data"]
            trovati = {str(i) for g in info.get("granular_scopes", [])
                       if g.get("scope", "").startswith("instagram") for i in g.get("target_ids", [])}
        except (Errore, KeyError):
            pass
    if len(trovati) != 1:
        raise Errore(f"account Instagram trovati: {len(trovati)}, ne serve uno solo. "
                     "Indica quello giusto nella variabile IG_ACCOUNT_ID.")
    return trovati.pop()


def git(*a):
    return subprocess.run(["git", *a], check=True, capture_output=True, text=True).stdout.strip()


def salva(cartella, messaggio, nome="stato.json", **stato):
    f = cartella / nome
    f.write_text(json.dumps(stato, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    git("add", str(f))
    git("commit", "-m", messaggio)
    for tentativo in range(4):
        try:
            git("pull", "--rebase", "--autostash")
            git("push")
            return
        except subprocess.CalledProcessError:
            if tentativo == 3:
                raise Errore("non riesco a salvare lo stato su GitHub") from None
            time.sleep(ATTESA)


def jpg_ok(f):
    return f.read_bytes()[:3] == b"\xff\xd8\xff" and f.stat().st_size <= 8_000_000


def controlla(c):
    """Restituisce (problema, slide); slide e' vuoto per i reel."""
    cap, video = c / "caption.txt", c / "video.mp4"
    slide = sorted(f.name for f in c.iterdir() if re.fullmatch(r"\d{2}\.jpg", f.name))
    if not cap.is_file():
        return "manca caption.txt", []
    if not 0 < len(cap.read_text(encoding="utf-8-sig").strip()) <= 2200:
        return "didascalia vuota o oltre 2200 caratteri", []
    commento = c / "commento.txt"
    if commento.is_file() and not 0 < len(commento.read_text(encoding="utf-8-sig").strip()) <= 500:
        return "commento.txt vuoto o oltre 500 caratteri", []
    if video.is_file() and slide:
        return "contiene sia un reel sia un carosello", []
    if video.is_file():
        with video.open("rb") as f:
            if b"ftyp" not in f.read(32):
                return "video.mp4 non e' un vero MP4", []
        cover = c / "cover.jpg"
        if not cover.is_file():
            return "manca cover.jpg", []
        return ("" if jpg_ok(cover) else "cover.jpg non e' un vero JPG o supera 8 MB"), []
    if not 1 <= len(slide) <= 10:
        return "manca video.mp4, oppure le slide 01.jpg, 02.jpg... non sono da 1 a 10", []
    if slide != [f"{n:02}.jpg" for n in range(1, len(slide) + 1)]:
        return "manca una slide nella numerazione", []
    for n in slide:
        if not jpg_ok(c / n):
            return f"{n} non e' un vero JPG o supera 8 MB", []
    return "", slide


def prossimo(oggi):
    for c in sorted(p for p in POSTS.iterdir() if p.is_dir()):
        m = NOME.match(c.name)
        if not m or (c / "stato.json").exists():
            continue
        try:
            data = dt.date.fromisoformat(m[1])
        except ValueError:
            salta(c.name, "data non valida")
            continue
        if data > oggi:
            continue
        problema, slide = controlla(c)
        if problema:
            salta(c.name, problema)
            continue
        return c, (c / "caption.txt").read_text(encoding="utf-8-sig").strip(), slide
    return None


def storia_di(oggi):
    c = STORIE / oggi.isoformat()
    if not c.is_dir() or (c / "stato.json").exists():
        return None
    foto, video = c / "storia.jpg", c / "storia.mp4"
    if foto.is_file() == video.is_file():
        salta(f"storia {c.name}", "serve un solo file, storia.jpg oppure storia.mp4")
        return None
    if foto.is_file() and jpg_ok(foto):
        return c, "image_url", foto.name
    if video.is_file():
        with video.open("rb") as f:
            if b"ftyp" in f.read(32):
                return c, "video_url", video.name
    salta(f"storia {c.name}", "il file non e' un vero JPG (massimo 8 MB) o MP4")
    return None


def attendi(cid):
    for _ in range(60):
        s = api("GET", cid, fields="status_code,status")
        if s.get("status_code") == "FINISHED":
            return cid
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise Errore(f"file rifiutato: {s.get('status')}")
        time.sleep(ATTESA)
    raise Errore("Instagram non ha finito di elaborare i file in tempo")


def prepara(base, testo, slide):
    if not slide:
        return attendi(api("POST", IO + "/media", media_type="REELS", video_url=f"{base}/video.mp4",
                           cover_url=f"{base}/cover.jpg", caption=testo)["id"])
    if len(slide) == 1:
        return attendi(api("POST", IO + "/media", image_url=f"{base}/{slide[0]}", caption=testo)["id"])
    figli = [attendi(api("POST", IO + "/media", image_url=f"{base}/{n}", is_carousel_item="true")["id"])
             for n in slide]
    return attendi(api("POST", IO + "/media", media_type="CAROUSEL",
                       children=",".join(figli), caption=testo)["id"])


def pubblica(cartella, crea):
    """Prepara i file su Instagram, segna lo stato e pubblica."""
    nome = cartella.as_posix()
    sha, rel = git("rev-parse", "HEAD"), urllib.parse.quote(nome)
    try:
        cid = crea(f"https://raw.githubusercontent.com/{REPO}/{sha}/{rel}")
    except Errore as e:
        print(f"Primo indirizzo non riuscito ({e}); provo il secondo.")
        cid = crea(f"https://cdn.jsdelivr.net/gh/{REPO}@{sha}/{rel}")
    ora = dt.datetime.now(ZoneInfo("Europe/Rome")).isoformat(timespec="seconds")
    salva(cartella, f"In pubblicazione: {nome}", stato="in_pubblicazione", inizio=ora)
    try:
        mid = api("POST", IO + "/media_publish", creation_id=cid)["id"]
    except Errore as e:
        raise Errore(
            f"{e}\nControlla su Instagram se {nome} e' uscito. Se NON e' uscito, "
            "cancella il suo stato.json per riprovare."
        ) from None
    salva(cartella, f"Pubblicato: {nome}", stato="pubblicato", quando=ora, id_instagram=mid)
    print(f"Pubblicato {nome} (id {mid})")
    commento = cartella / "commento.txt"
    if commento.is_file():
        try:
            api("POST", f"{mid}/comments", message=commento.read_text(encoding="utf-8-sig").strip())
            print("Primo commento inserito.")
        except Errore as e:
            raise Errore(f"{nome} e' uscito, ma il primo commento no: {e}") from None


def main():
    """Instagram e TikTok sono indipendenti: se uno si ferma, l'altro va avanti."""
    try:
        instagram()
    except Errore as e:
        problemi.append("Instagram")
        print("::error::" + str(e).replace("\n", "%0A"))
    if PROVA or MODO == "statistiche":
        import statistiche_tiktok
        try:
            statistiche_tiktok.aggiorna()
        except statistiche_tiktok.t.p.Errore as e:
            problemi.append("Statistiche TikTok")
            print("::error::" + str(e).replace("\n", "%0A"))
    if MODO == "statistiche":
        return
    import tiktok
    try:
        tiktok.invia(dt.datetime.now(ZoneInfo("Europe/Rome")).date(), PROVA)
    except tiktok.p.Errore as e:
        problemi.append("TikTok")
        print("::error::" + str(e).replace("\n", "%0A"))


def instagram():
    global IO
    oggi = dt.datetime.now(ZoneInfo("Europe/Rome")).date()
    storia, post = storia_di(oggi), prossimo(oggi)
    print(f"Storia da pubblicare: {storia[0].name if storia else 'nessuna'}")
    print(f"Post da pubblicare: {post[0].name if post else 'nessuno'}")
    if not TOKEN:
        print("::warning::Manca il Secret IG_TOKEN: non pubblico niente.")
        return
    IO = trova_account()
    print("Account collegato: @" + api("GET", IO, fields="username")["username"])
    if PROVA or MODO == "statistiche":
        import statistiche
        statistiche.p.IO = IO
        try:
            statistiche.aggiorna()
        except statistiche.p.Errore as e:
            raise Errore(str(e)) from None
        return
    lavori = []
    if storia:
        c, campo, nome = storia
        lavori.append((c, lambda base: attendi(
            api("POST", IO + "/media", media_type="STORIES", **{campo: f"{base}/{nome}"})["id"])))
    if post:
        cartella, testo, slide = post
        lavori.append((cartella, lambda base: prepara(base, testo, slide)))
    for c, crea in lavori:  # se la storia fallisce, il post esce lo stesso
        try:
            pubblica(c, crea)
        except Errore as e:
            problemi.append(c.as_posix())
            print("::error::" + str(e).replace("\n", "%0A"))


if __name__ == "__main__":
    try:
        main()
        if problemi:
            raise Errore("Da sistemare: " + ", ".join(problemi))
    except Errore as e:
        print("::error::" + str(e).replace("\n", "%0A"))
        sys.exit(1)
