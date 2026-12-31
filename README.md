# Casa Prática Utilidades

Pipeline determinístico de carrosséis, stories e reels educativos para o Instagram [@casapraticautilidade](https://www.instagram.com/casapraticautilidade/).

A copy fica em `content/calendar.json`. Depois disso, renderizar e publicar não chama nenhum modelo de linguagem.

A fila começa em 2026-12-31, fuso `America/Sao_Paulo`, no primeiro horário que ainda não tinha passado: carrossel às 12:30. Os horários 07:30, 07:35 e 10:00 desse dia ficam vazios. A ordem do conteúdo é a mesma de antes; os últimos itens só andam para a frente.

Horários cheios, a partir de 2027-01-01:

- Carrossel às 07:30, 12:30 e 19:30.
- Story de divulgação às 07:35, 12:35 e 19:35, com o título da capa e o texto "Post novo no feed".
- Story com uma dica curta às 10:00 e 21:30.
- Reel educativo às 18:00, montado com o carrossel das 12:30 do mesmo dia.

Em 2026-12-31 saem só 12:30, 12:35, 18:00, 19:30, 19:35 e 21:30.

O último dia da fila, 2027-01-30, não tem carrossel às 12:30, então não há reel nesse dia. Os horários e o conteúdo dos carrosséis e stories não mudam.

Nada é publicado e nenhum agendamento é ativado por este repositório.

## Instalação

```bash
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
```

## Comandos

```bash
python3 content/build_calendar.py
python3 content/build_reels.py
python3 -m unittest tests/test_calendar.py tests/test_due_post.py tests/test_reel_music.py

python3 render.py --date 2026-12-31 --slot 12:30
python3 render.py --id 2026-12-31-1230
python3 render.py --date 2026-12-31
python3 render.py --all

python3 render.py --stories --date 2026-12-31
python3 render.py --stories --id 2026-12-31-tip-2130
python3 render.py --stories --all

python3 render_reel.py --date 2026-12-31
python3 render_reel.py --all

python3 scripts/contact_sheet.py --date 2026-12-31 --dest out/contact-2026-12-31.png

python3 post.py --date 2026-12-31 --slot 12:30 --dry-run
python3 post.py --stories --date 2026-12-31 --slot 12:35 --dry-run
python3 post.py --reels --date 2026-12-31 --dry-run
python3 scripts/due_post.py --dry-run
python3 scripts/due_post.py --dry-run --now 2026-12-31T18:05:00-03:00
```

Saída do carrossel: `out/<data>/<hhmm>/slide_01.png`, os JPEG correspondentes, `caption.txt` e `alt.txt`.

Saída do story: `out/<data>/stories/<hhmm>/story.png` e `story.jpg`.

Saída do reel: `out/<data>/reel/reel.mp4` e `out/<data>/reel/cover.jpg`. O vídeo é 1080×1920, H.264, 30 fps, com faixa AAC estéreo. A música de fundo é instrumental, CC0, e entra já no MP4. A faixa do dia é `índice % 5`, com ponto de entrada fixo, fade-in de 0,5 s, fade-out de 1,0 s e cerca de -16 LUFS. As licenças estão em `assets/music/LICENSES.md`. Não há narração.

Os caminhos relativos ficam em cada item do calendário (`images` para PNG, `publish_images` para JPEG) e em `content/manifest.json`.

Se o texto não couber no slide, a renderização para com erro.

## Publicação

Leia `docs/POSTING.md` antes de criar token, hospedar as imagens ou ligar qualquer cron.

`post.py --dry-run` e `scripts/due_post.py --dry-run` mostram o que seria enviado e não chamam a API. O arquivo `data/posted-log.json` impede publicar o mesmo id duas vezes. Item com mais de 90 minutos de atraso é registrado como pulado. O workflow `.github/workflows/post.yml` chama `scripts/due_post.py` a cada 5 minutos.

A API de stories não adiciona enquete, pergunta, link nem outro sticker interativo.
