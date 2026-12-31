# Publicação no Instagram e no Facebook

Nada neste repositório publica sozinho. `POSTING_ENABLED` não vem ligado, e nenhum cron foi ativado.

## O que a API exige

A Meta baixa cada imagem a partir de uma URL HTTPS pública. PNG serve para revisão. A publicação usa JPEG, porque a API de conteúdo do Instagram aceita JPEG.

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

O Facebook é opcional e vale só para o carrossel: fotos não publicadas em `/{page-id}/photos` e depois um post em `/{page-id}/feed` com `attached_media`.

## Variáveis

| Variável | Uso |
| --- | --- |
| `IG_USER_ID` | ID da conta profissional do Instagram, não o @ |
| `FB_PAGE_ID` | ID da Página ligada ao Instagram, só se for publicar no Facebook |
| `META_ACCESS_TOKEN` | Token da Página, de preferência o de longa duração |
| `PUBLIC_BASE_URL` | Origem HTTPS onde os JPEG ficam públicos, sem barra no fim |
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

6. Guarde o `access_token` da Página como `META_ACCESS_TOKEN`, o `id` da Página como `FB_PAGE_ID` e o `instagram_business_account.id` como `IG_USER_ID`.
7. Confira o token no depurador de tokens da Meta. Um token de Página obtido a partir de um token de usuário longo costuma ficar sem data de expiração, até a senha mudar, o app ser removido ou a permissão ser revogada.

Se a Página exigir Page Publishing Authorization ou autenticação em dois fatores, isso precisa estar concluído antes da primeira publicação.

## Hospedagem das imagens

O caminho mais simples é um site estático público.

1. Renderize o dia.
2. Rode `python3 scripts/stage_public.py`. Os JPEG vão para `host/media/`.
3. Publique a pasta `host/` como site estático público. No Grok Build, isso é um app estático com `index.html` na raiz dessa pasta. A visibilidade precisa ser pública: a Meta não entra numa página com login.
4. Defina `PUBLIC_BASE_URL` com a URL pública desse site, por exemplo `https://exemplo.grok.me`.
5. Confirme no navegador que `PUBLIC_BASE_URL/media/2027-01-01/0730/slide_01.jpg` abre a imagem.

Os arquivos precisam continuar públicos enquanto a Meta cria o container. Não apague o JPEG no mesmo minuto da publicação.

Outra opção estável é um bucket público, como Cloudflare R2 ou S3, com a mesma estrutura de pastas. O importante é HTTPS, JPEG e URL que a Meta consiga baixar sem cookie.

## Agendador

Origin CI roda em push e pull request. Ele não tem gatilho de horário, então não serve para os posts do dia.

Use um cron externo, sem modelo de linguagem:

- GitHub Actions, se o repositório for espelhado no GitHub. O cron do GitHub usa UTC. Em `America/Sao_Paulo`, sem horário de verão, 07:30 é 10:30 UTC.
- Ou `cron` numa máquina pequena, com `TZ=America/Sao_Paulo`.

Horários:

| Hora local | O que sai |
| --- | --- |
| 07:30 | Carrossel |
| 07:35 | Story: post novo no feed |
| 10:00 | Story com dica |
| 12:30 | Carrossel |
| 12:35 | Story: post novo no feed |
| 19:30 | Carrossel |
| 19:35 | Story: post novo no feed |
| 21:30 | Story com dica |

Cada linha do cron deve chamar o horário de forma explícita, porque o atraso do agendador pode passar de cinco minutos:

```cron
TZ=America/Sao_Paulo
30 7 * * * cd /caminho/do/repo && POSTING_ENABLED=1 python3 scripts/due_post.py --feed 07:30
35 7 * * * cd /caminho/do/repo && POSTING_ENABLED=1 python3 scripts/due_post.py --story 07:35
0 10 * * * cd /caminho/do/repo && POSTING_ENABLED=1 python3 scripts/due_post.py --story 10:00
30 12 * * * cd /caminho/do/repo && POSTING_ENABLED=1 python3 scripts/due_post.py --feed 12:30
35 12 * * * cd /caminho/do/repo && POSTING_ENABLED=1 python3 scripts/due_post.py --story 12:35
30 19 * * * cd /caminho/do/repo && POSTING_ENABLED=1 python3 scripts/due_post.py --feed 19:30
35 19 * * * cd /caminho/do/repo && POSTING_ENABLED=1 python3 scripts/due_post.py --story 19:35
30 21 * * * cd /caminho/do/repo && POSTING_ENABLED=1 python3 scripts/due_post.py --story 21:30
```

O job renderiza, copia os JPEG para `host/media` e chama `post.py`. A hospedagem pública precisa ser atualizada antes da Meta buscar a imagem. Se o site estático só muda quando alguém publica de novo, o cron também precisa publicar `host/` ou enviar os JPEG ao bucket.

`data/posted-log.json` impede publicar o mesmo id duas vezes. `--dry-run` não chama a API e não grava o log.

Antes de ligar o cron, rode:

```bash
python3 render.py --date 2027-01-01 --slot 07:30
python3 post.py --date 2027-01-01 --slot 07:30 --dry-run
python3 render.py --stories --date 2027-01-01 --slot 07:35
python3 post.py --stories --date 2027-01-01 --slot 07:35 --dry-run
```
