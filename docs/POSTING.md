# Publicação no Instagram e no Facebook

Nada neste repositório publica sozinho. `POSTING_ENABLED` não vem ligado, e nenhum cron foi ativado.

## O que a API exige

A Meta baixa cada imagem a partir de uma URL HTTPS pública. A API de conteúdo do Instagram aceita só JPEG. Os PNG ficam para revisão. O poster envia os JPEG listados em `publish_images`.

Fluxo do carrossel:

1. `POST /{ig-user-id}/media` com `image_url`, `is_carousel_item=true` e `alt_text`, uma vez por slide.
2. Esperar `status_code=FINISHED` em cada container.
3. `POST /{ig-user-id}/media` com `media_type=CAROUSEL`, `children` e `caption`.
4. `POST /{ig-user-id}/media_publish` com `creation_id`.

Fluxo do story:

1. `POST /{ig-user-id}/media` com `image_url` e `media_type=STORIES`.
2. Esperar `FINISHED`.
3. `POST /{ig-user-id}/media_publish`.

A API não coloca sticker interativo no story: enquete, caixinha de pergunta, link, localização e música ficam de fora. O texto precisa estar na própria imagem. Story também não aceita legenda nem `alt_text`.

Fluxo do reel:

1. `POST /{ig-user-id}/media` com `media_type=REELS`, `video_url`, `caption`, `cover_url` e `share_to_feed=true`.
2. Consultar `status_code` até `FINISHED`. O vídeo pode levar alguns minutos; o poster espera até cerca de 5 minutos.
3. `POST /{ig-user-id}/media_publish` com `creation_id`.

O reel das 18:00 segue as mesmas regras de idempotência e de atraso: se já estiver no log, não publica de novo; se passar de 90 minutos, é pulado.

O Facebook é opcional e vale só para o carrossel: fotos não publicadas em `/{page-id}/photos` e depois um post em `/{page-id}/feed` com `attached_media`.

## Variáveis

| Variável | Uso |
| --- | --- |
| `IG_USER_ID` | ID da conta profissional do Instagram, não o @ |
| `FB_PAGE_ID` | ID da Página ligada ao Instagram, só se for publicar no Facebook |
| `META_ACCESS_TOKEN` | Token da Página. Use este ou `META_ACCESS_TOKEN_FILE` |
| `META_ACCESS_TOKEN_FILE` | Caminho de um arquivo com o token, se ele não estiver na variável |
| `PUBLIC_BASE_URL` | Prefixo HTTPS público. Pode terminar em `/out` ou ser a raiz do site. O poster aceita os dois |
| `META_GRAPH_VERSION` | Opcional. O padrão do código é `v21.0` |
| `POSTING_ENABLED` | Precisa ser `1` para `scripts/due_post.py` publicar |

Não grave token no repositório.

## Token de longa duração

1. Crie um app em [Meta for Developers](https://developers.facebook.com/) e adicione o produto Instagram.
2. A conta do Instagram precisa ser profissional e estar ligada a uma Página do Facebook. A pessoa que autoriza precisa poder criar conteúdo nessa Página.
3. No Graph API Explorer, escolha o app e gere um token de usuário com:
   - `instagram_basic`
   - `instagram_content_publish`
   - `pages_show_list`
   - `pages_read_engagement`
   - `pages_manage_posts`
4. Troque o token curto por um token de usuário de cerca de 60 dias. Faça isso no servidor ou na sua máquina, nunca numa página pública:

```bash
curl -G "https://graph.facebook.com/v21.0/oauth/access_token" \
  --data-urlencode "grant_type=fb_exchange_token" \
  --data-urlencode "client_id=APP_ID" \
  --data-urlencode "client_secret=APP_SECRET" \
  --data-urlencode "fb_exchange_token=TOKEN_CURTO"
```

5. Com o token longo, liste as Páginas:

```bash
curl -G "https://graph.facebook.com/v21.0/me/accounts" \
  --data-urlencode "fields=id,name,access_token,instagram_business_account" \
  --data-urlencode "access_token=TOKEN_LONGO"
```

6. Guarde o `access_token` da Página em `META_ACCESS_TOKEN` ou no arquivo apontado por `META_ACCESS_TOKEN_FILE`. Guarde o `id` da Página como `FB_PAGE_ID` e o `instagram_business_account.id` como `IG_USER_ID`.
7. Confira o token no depurador de tokens da Meta. Um token de Página obtido a partir de um token de usuário longo costuma ficar sem data de expiração, até a senha mudar, o app ser removido ou a permissão ser revogada.

Se a Página exigir Page Publishing Authorization ou autenticação em dois fatores, isso precisa estar concluído antes da primeira publicação.

## Hospedagem das imagens

A URL pública é montada assim:

```text
PUBLIC_BASE_URL/2026-12-31/1230/slide_01.jpg
```

O caminho depois da barra é o mesmo caminho relativo dentro de `out/`. Ele está no calendário e em `content/manifest.json`.

Para servir a pasta `out/` de um repositório GitHub público:

```bash
PUBLIC_BASE_URL=https://raw.githubusercontent.com/Riicksouzaa/casa-pratica-conteudo/main/out
```

`raw.githubusercontent.com` entrega JPEG, mas serve MP4 como `application/octet-stream`. A Meta pode recusar esse tipo no reel. Para o vídeo, use o GitHub Pages, que serve o MP4 como `video/mp4`:

```bash
PUBLIC_BASE_URL=https://riicksouzaa.github.io/casa-pratica-conteudo/out
```

O poster também aceita a raiz do Pages:

```bash
PUBLIC_BASE_URL=https://riicksouzaa.github.io/casa-pratica-conteudo
```

O Pages deste repositório sai da branch `main`, pasta raiz. O arquivo `.nojekyll` já está no repositório. Se o Pages ainda não estiver ligado, ative com:

```bash
gh api -X POST repos/Riicksouzaa/casa-pratica-conteudo/pages \
  -f "source[branch]=main" \
  -f "source[path]=/"
```

Ou em Settings → Pages: Deploy from a branch, `main`, `/ (root)`.

Confirme no navegador que a URL abre o JPEG e o MP4, sem login. A Meta não baixa arquivo de página privada. Os PNG podem ficar no mesmo repositório; a publicação do feed e do story usa o JPEG ao lado, porque a API recusa PNG.

`scripts/stage_public.py` copia os mesmos caminhos relativos para `host/media/`, se a hospedagem for uma pasta estática em vez do GitHub.

Os arquivos precisam continuar públicos enquanto a Meta cria o container.

## Agendador

O envio fica no GitHub Actions, em `.github/workflows/post.yml`. O workflow roda a cada 5 minutos e também pode ser disparado à mão. Ele usa os secrets e as variables já cadastrados no repositório e grava `data/posted-log.json` de volta em `main`.

Origin CI roda em push e pull request. Ele não tem gatilho de horário, então não serve para os posts do dia.

A fila começa em 2026-12-31 às 12:30. Nesse dia não há item às 07:30, 07:35 nem 10:00. O reel do dia sai às 18:00.

Rode a checagem com:

```bash
python3 scripts/due_post.py --dry-run
```

Ela publica só o que já chegou no horário, ainda não está em `data/posted-log.json`, e não passou de 90 minutos. O que passou de 90 minutos é registrado como pulado, para uma queda longa não disparar uma fila inteira.

Para publicar de verdade, depois de revisar token e URL:

```bash
POSTING_ENABLED=1 python3 scripts/due_post.py
```

Um cron a cada 5 ou 10 minutos basta. Não é preciso uma linha por horário:

```cron
*/10 * * * * cd /caminho/do/repo && POSTING_ENABLED=1 python3 scripts/due_post.py
```

`data/posted-log.json` impede publicar o mesmo id duas vezes. `--dry-run` não chama a API e não grava o log.

Antes de ligar o cron, rode:

```bash
python3 render.py --date 2026-12-31 --slot 12:30
python3 post.py --date 2026-12-31 --slot 12:30 --dry-run
python3 render.py --stories --date 2026-12-31 --slot 12:35
python3 post.py --stories --date 2026-12-31 --slot 12:35 --dry-run
python3 render_reel.py --date 2026-12-31
python3 post.py --reels --date 2026-12-31 --dry-run
python3 scripts/due_post.py --dry-run
python3 scripts/due_post.py --dry-run --now 2026-12-31T18:05:00-03:00
```
