# Um resumo de alertas por dia no RJ

Regra de 18/12/2026: no máximo uma edição por dia em America/Sao_Paulo,
agendada às 14h (17h UTC), quando houver risco elegível. Reel e Story usam
essa mesma edição. As previsões regulares das 6h e 18h continuam separadas.

O incidente veio de `publicar_radar.yml`, acionado por `radar_edicao` do
previsao-modelo. Cada ocorrência/cidade/legenda tinha sua própria trava.
Entre 22h30 e 23h09 de 18/12 houve 12 execuções desse receptor. O run
50429755877 confirmou o Reel 17918992872475753 às 23h10 BRT.
O receptor agora só registra o bloqueio, sem secrets ou publicador.
O script central também recusa o destino previsaorj, inclusive quando
invocado por uma reexecução antiga. A consulta local continua sendo feita
pelo plantao_rj e gera uma edição consolidada.

A reserva `alerta-diario-<IG_USER_ID>-<data-BRT>` é criada atomicamente no
GitHub antes de chamar a Meta. A data não depende da cidade, aviso, gravidade,
legenda ou run. Recibos antigos também contam. Variáveis de ambiente e
avisos vermelhos não abrem exceção. Não há publicação por push.

Em falha ou resposta incerta, a reserva permanece: não tentar outro vídeo
automaticamente. Conferir a mídia na Meta, os containers e o artifact do run
antes de qualquer recuperação. Não apagar a tag para tentar novamente às
cegas. Uma falha pode deixar a edição incompleta (por exemplo, só o Reel),
mas não libera outra edição. O processamento que cruza meia-noite bloqueia
as publicações restantes. A pontualidade do agendamento depende do GitHub.

Validação: testes de fuso, horário, recibos antigos, concorrência, reexecução,
erros de rede/permissão, aviso vermelho e bloqueio antes do POST da Meta.
