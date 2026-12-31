# Casa Prática Utilidades

Pipeline determinístico de carrosséis e stories educativos para o Instagram [@casapraticautilidade](https://www.instagram.com/casapraticautilidade/).

A copy fica em `content/calendar.json`. Depois disso, renderizar e publicar não chama nenhum modelo de linguagem.

O calendário cobre 30 dias a partir de 2027-01-01, no fuso `America/Sao_Paulo`:

- Carrossel às 07:30, 12:30 e 19:30.
- Story de divulgação às 07:35, 12:35 e 19:35, com o título da capa e o texto "Post novo no feed".
- Story com uma dica curta às 10:00 e 21:30.

Nada é publicado e nenhum agendamento é ativado por este repositório.

## Instalação

```bash
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
```

## Comandos

```bash
python3 content/build_calendar.py
python3 -m unittest tests/test_calendar.py

python3 render.py --date 2027-01-01 --slot 07:30
python3 render.py --id 2027-01-01-1230
python3 render.py --date 2027-01-02
python3 render.py --all

python3 render.py --stories --date 2027-01-01
python3 render.py --stories --id 2027-01-01-tip-1000
python3 render.py --stories --all

python3 scripts/contact_sheet.py --date 2027-01-01 --dest out/contact-2027-01-01.png
python3 scripts/stage_public.py

python3 post.py --date 2027-01-01 --slot 07:30 --dry-run
python3 post.py --stories --date 2027-01-01 --slot 10:00 --dry-run
```

Saída do carrossel: `out/<data>/<hhmm>/slide_01.png`, os JPEG correspondentes, `caption.txt` e `alt.txt`.

Saída do story: `out/<data>/stories/<hhmm>/story.png` e `story.jpg`.

Se o texto não couber no slide, a renderização para com erro.

## Publicação

Leia `docs/POSTING.md` antes de criar token, hospedar as imagens ou ligar qualquer cron.

`post.py --dry-run` mostra o que seria enviado e não chama a API. O arquivo `data/posted-log.json` impede publicar o mesmo id duas vezes.

A API de stories não adiciona enquete, pergunta, link nem outro sticker interativo.
