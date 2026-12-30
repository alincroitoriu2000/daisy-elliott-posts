# Istruzioni per ChatGPT / Codex

Questo repository serve solo a pubblicare: riceve i post di Daisy Elliott gia' finiti e uno script
li manda su Instagram e, tramite Buffer, su TikTok. I file si preparano una volta sola: reel, post
singoli e caroselli escono uguali su tutti e due, le storie e il primo commento solo su Instagram. Queste regole riguardano nomi, formati e caricamento dei file. Non cambiano
stile, testi, musica, struttura o metodo con cui i post vengono creati.

Ogni post ha una cartella nuova nel ramo `main`: `posts/AAAA-MM-GG-titolo-breve/`

Reel:

    video.mp4     reel finito, verticale, H.264 + audio AAC, sotto i 50 MB
    cover.jpg     la cover del reel, verticale 9:16
    tiktok.mp4    lo stesso reel con la cover negli ultimi 0,5 secondi, solo per TikTok
    caption.txt   didascalia con hashtag

TikTok accetta come copertina solo un fotogramma del video, per questo serve `tiktok.mp4`. Crealo da
`video.mp4` e `cover.jpg` gia' finiti, senza modificare `video.mp4`:

    ffmpeg -y -i video.mp4 -loop 1 -framerate 30 -t 0.5 -i cover.jpg -filter_complex "[0:v]scale=1080:1920,setsar=1,fps=30,format=yuv420p[a];[1:v]scale=1080:1920:out_color_matrix=bt709:out_range=tv,setsar=1,fps=30,format=yuv420p[b];[a][b]concat=n=2:v=1:a=0[v];[0:a]apad=pad_dur=0.5[s]" -map "[v]" -map "[s]" -c:v libx264 -crf 18 -preset medium -c:a aac -b:a 192k -shortest -movflags +faststart tiktok.mp4

Prima di caricare controlla che l'ultimo fotogramma di `tiktok.mp4` sia la cover intera.

Post singolo:

    01.jpg        una sola immagine
    caption.txt   didascalia con hashtag

Carosello:

    01.jpg, 02.jpg, 03.jpg ...   le slide in ordine, da 2 a 10, tutte dello stesso formato
    caption.txt                  didascalia con hashtag

Per reel, post singoli e caroselli aggiungi anche il primo commento, che lo script pubblica subito dopo il post:

    commento.txt  una domanda breve e gentile legata al post, UTF-8, massimo 500 caratteri

Storia, una al giorno, in una cartella separata: `stories/AAAA-MM-GG/`

    storia.jpg    immagine verticale 9:16, oppure storia.mp4 (massimo 60 secondi). Un solo file.

- Le storie escono solo nel loro giorno: vanno caricate verso le 17:00, ogni giorno, solo il contenuto del giorno. Niente sondaggi, box domande, link o musica da aggiungere: conta solo cio' che si vede e
  si sente nel file. Tieni testi e volti lontani dai bordi alto e basso.
- La storia puo' uscire nello stesso giorno di un post.
- La data e' il giorno di uscita. Esce al massimo un post al giorno, reel, post singolo o carosello: una data
  diversa per ogni post.
- Le immagini devono essere veri JPG sotto gli 8 MB. Se sono PNG, convertile ad alta qualita'
  senza cambiarne l'aspetto: rinominare il file non basta.
- Immagini singole e slide devono avere proporzioni tra 4:5 e 1.91:1 (per esempio 1080x1350 o 1080x1080). Se sono
  diverse, non ritagliarle: chiedi prima ad Alin.
- caption.txt e' in UTF-8, massimo 2200 caratteri.
- Il caricamento su `main` fa partire subito la pubblicazione: carica solo file definitivi e gia' controllati.
- Carica la storia e l'eventuale post del giorno, con tutti i loro file, in un solo commit. Devono essere i file veri, non link.
- Le statistiche sono nel repository privato `daisy-elliott-statistiche`, aggiornate ogni mattina:
  `riepilogo.md` per Instagram, `riepilogo-tiktok.md` per TikTok, `storico/` per i giorni passati.
  Leggile tutte e due prima di preparare nuovi
  post e di' ad Alin cosa funziona meglio. Non cambiare stile o metodo senza il suo consenso e non
  copiare mai quei numeri in questo repository.
- Non creare, modificare o cancellare i file `stato.json` e `tiktok.json`: li scrive lo script.
- Non modificare `scripts/` e `.github/`, e non toccare le cartelle gia' pubblicate.
- Il repository e' pubblico: mai password, token o dati personali.
- Le cartelle che iniziano con `prova` servono per i test e non vengono mai pubblicate.
