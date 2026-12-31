# Agendador automático da Casa Prática

O workflow `.github/workflows/scheduler.yml` espera usando os ambientes
`casa-wait-*`, que têm temporizadores fixos e gratuitos neste repositório público.
Poucos minutos antes de cada horário, ele inicia um runner, espera a hora exata
e aciona `.github/workflows/post.yml`, incluindo o story de divulgação cinco
minutos depois do carrossel. Ao final, cada ciclo inicia o próximo ciclo.

Somente `post.yml` publica no Instagram, usando `data/posted-log.json` na main.
Não reinicie o publicador local antigo em paralelo.

A variável do repositório `CASA_SCHEDULER_ENABLED=1` mantém a cadeia ligada.
Para parar: defina essa variável como `0` e cancele as execuções ativas de
`Casa Prática scheduler`.

Para iniciar novamente, habilite a variável e execute:
`gh workflow run scheduler.yml -R Riicksouzaa/casa-pratica-conteudo --ref main`

Não remova os ambientes `casa-wait-*`. A cadeia termina quando todo o calendário
acabar. Os crons do GitHub continuam apenas como reserva.
