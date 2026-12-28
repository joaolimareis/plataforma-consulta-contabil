# Operação do dia a dia

Todos os comandos rodam na pasta do projeto, no servidor.

| Quero... | Comando |
|---|---|
| Ver se a sincronização de hoje deu certo | `./scripts/psql.sh -c "SELECT * FROM plataforma.log_copia ORDER BY copiado_em DESC LIMIT 5"` |
| Ver o log do cron | `tail -50 /var/log/plataforma-sync.log` |
| Sincronizar agora | `sudo docker compose run --rm sincronizacao python sincronizacao/sincronizar.py --forcar` |
| Abrir o banco | `./scripts/psql.sh` |
| Ver logs da plataforma | `sudo docker compose logs -f plataforma` |
| Atualizar o código | `git pull && sudo docker compose up -d --build` |
| Reiniciar a plataforma (limpa o cache) | `sudo docker compose restart plataforma` |
| Backup do banco | `sudo docker compose exec banco sh -c 'pg_dumpall -U "$POSTGRES_USER"' > backup.sql` |
| Perguntas feitas ao assistente | `tail registros/perguntas.jsonl` |

## Exportar o razão completo para Excel

A tela *Razão* mostra até 50 mil linhas. Para períodos maiores, gere o arquivo no servidor:

```bash
sudo docker compose exec -T plataforma python scripts/exportar_razao.py \
  --inicio 2026-01-01 --fim 2026-11-30 --saida /tmp/razao.xlsx
sudo docker compose cp plataforma:/tmp/razao.xlsx ./razao.xlsx
```

Opções: `--entidades 1001,1002`, `--departamento-prefixo 8`, `--excluir-departamentos 8012`.
Uma aba por entidade; aguenta centenas de milhares de linhas.

## Atualizar o código (git pull)

O servidor é um clone do repositório. Para instalar uma versão nova:

```bash
cd <pasta da plataforma>
git pull
sudo docker compose up -d --build
```

Leia antes o `CHANGELOG.md`: algumas versões pedem migrações ou variáveis novas no `.env`.

## Atualização automática dos dados

A carga roda de madrugada pelo cron (`instalacao/crontab.txt`). Se os administradores virem o aviso
"o login salvo do Databricks venceu", alguém com acesso ao Databricks faz no servidor, com o túnel da
porta 8020 aberto:

```bash
cd <pasta da plataforma> && sh scripts/entrar_databricks.sh
```

Para ver como foram as últimas cargas: `tail -50 /var/log/plataforma-sync.log`.

Cada carga registra no log a abertura e o fechamento da conexão com o Databricks e quantas consultas fez:

```
Conexão com o Databricks aberta.
...
Conexão com o Databricks fechada: 45 consultas em 640s.
```

As tentativas das 06h e 07h, quando a das 05h deu certo, registram só `Já sincronizado hoje. Nada a fazer.`,
sem conectar no Databricks.

### Economia de consultas

A carga foi feita para gastar o mínimo do SQL Warehouse:

- **Sem novidade, sem cópia.** Se a origem não tem rodada nova desde a última carga, nada é copiado e a
  tentativa fica registrada como `AGUARDANDO` (não é erro). No site, os administradores veem só uma linha
  discreta: "a origem ainda não atualizou". Alerta no Teams só se isso durar mais de 72 horas.
- **Conferência pelo catálogo.** Antes de ligar o Warehouse, a carga pergunta à API do Unity Catalog quando a
  tabela de controle mudou (isso não usa o Warehouse). A plataforma só confia nessa resposta depois de ver,
  em pelo menos 3 conferências seguidas, que o catálogo muda sempre que a origem muda; enquanto isso, ou se a
  última carga falhou, ou se a última conferência pelo Warehouse tem mais de 48 horas, ela confere pelo
  Warehouse como antes. As observações ficam em `plataforma.observacao_catalogo`. Desligar:
  `conferir_pelo_catalogo = false`.
- **Estrutura guardada.** A estrutura das tabelas (antes um `DESCRIBE` por tabela, ~31 consultas) vem do
  dicionário da carga anterior. Tabela nova, dia de carga completa ou cópia que falhou com a estrutura guardada
  fazem a tabela ser lida de novo.
- **Carga incremental.** Tabelas listadas em `incremental` trazem do Databricks só os anos recentes
  (`anos_incremental`); os anos anteriores são reaproveitados da cópia atual. Uma vez por semana
  (`dia_carga_completa`, 0 = segunda … 6 = domingo) tudo é copiado por completo, o que corrige qualquer
  mudança em anos antigos.

O log diz o que aconteceu: `Sem novidade: ...`, `N tabelas encontradas (M estruturas lidas no Databricks)`, `incremental desde AAAA-01-01`
e, no fim, `carga rápida` ou `carga completa`. Para conferir que nenhuma carga ficou rodando: `sudo docker ps -a | grep sincronizacao`
(não deve aparecer nada).

### Botão "Buscar dados novos"

Os administradores podem pedir uma carga pela barra do topo. O pedido fica na tabela `acesso.pedidos_carga` e o
cron (a cada 5 minutos, `scripts/atender_pedidos.sh`) roda a carga. Regras: um pedido por vez e no máximo um a
cada 2 horas. O botão só copia se a origem tiver dado novo; se não tiver, o pedido termina com "Os dados já
estavam atualizados" (custa no máximo uma consulta). Pedidos cancelados ou terminados há mais de 24 horas não
aparecem no site. Pedidos recentes:

```bash
./scripts/psql.sh -c "SELECT * FROM acesso.pedidos_carga ORDER BY id DESC LIMIT 10"
```

## Alertas no Teams

1. No canal do Teams: **...** → **Workflows** → modelo "Postar em um canal quando uma solicitação de webhook for
   recebida". Copie o endereço gerado.
2. No `.env` do servidor: `TEAMS_WEBHOOK_URL=<endereço>` (e, se quiser, `CERTIFICADO_HTTPS=<caminho do .crt>`).
3. Teste: `sudo python3 scripts/alertas.py --teste`.
4. Cron: linhas de `alertas.py` em `instalacao/crontab.txt`.

## Cópia do banco

`scripts/backup_banco.sh` (cron às 04h) guarda 7 dias em `backups/`. Como restaurar está no cabeçalho do script.
Peça ao TI para copiar `backups/` para fora do servidor.

## Segurança

Veja `docs/seguranca.md` (o que protege os dados e o roteiro de incidente).

## Modo TV

Crie na tela **Usuários** um usuário de perfil **Tela (TV, só painéis)** e entre com ele na TV. O modo TV já
vem ligado: sem menu, letras maiores, recarrega sozinho quando chegam dados novos e pode alternar entre
Resumo do ano, Matrículas e Inadimplência (menu com as iniciais, no canto). Esse perfil não exporta nem pede
cargas. O login dura `sessao_tela_horas` (padrão 24 h, em `config/instituicao.toml`).

## Erros nas telas

Quando uma tela falha, aparece um código (ex.: `A1B2C3D4`). O detalhe fica em `registros/erros.log`:

```bash
grep -A30 A1B2C3D4 registros/erros.log
```

## Usuários

Cadastro, perfis, desbloqueio e senhas temporárias ficam na tela **Usuários** (só administradores).
Se nenhum administrador conseguir entrar, recrie um pelo servidor:

```bash
sudo docker compose exec plataforma python scripts/criar_admin.py --email nome@instituicao.edu.br --nome "Nome"
```

## Migrações de banco

Mudanças de estrutura ficam em `scripts/migracoes/`, numeradas. Ao atualizar para uma versão que traz
migrações novas, rode cada uma uma vez:

```bash
./scripts/psql.sh < scripts/migracoes/0002_renomear_coluna_log.sql
```

A 0006 (versão 0.15.0) permite a situação "cancelado" nos pedidos do botão:

```bash
./scripts/psql.sh < scripts/migracoes/0006_pedido_cancelado.sql
```

A 0005 (versão 0.14.1) cria o perfil "tela" (TV):

```bash
./scripts/psql.sh < scripts/migracoes/0005_perfil_tela.sql
```

A 0004 (versão 0.14.0) cria a fila do botão "Buscar dados novos":

```bash
./scripts/psql.sh < scripts/migracoes/0004_pedidos_de_carga.sql
```

A 0003 recebe a senha do usuário de acesso:

```bash
./scripts/psql.sh -v senha="$(grep '^SENHA_ACESSO_BANCO=' .env | cut -d= -f2-)" < scripts/migracoes/0003_controle_de_acesso.sql
```

O `CHANGELOG.md` informa quais migrações cada versão exige.

## Se algo der errado

- **Plataforma sem dados ou com data antiga**: veja `plataforma.log_copia`. Status `ERRO` traz o motivo.
- **"Atualização ... não concluída hoje"**: o pipeline de origem não terminou. O cron tenta de novo na hora seguinte.
- **"PULADA: tabela passou de N linhas"**: inclua a tabela em `ignorar` ou aumente `max_linhas_por_tabela`
  em `config/instituicao.toml`.
- **Assistente com erro 429/insufficient_quota**: falta crédito no provedor de IA.
- **Assistente com erro 404 de modelo**: `IA_MODELO` com nome errado (veja o comando de listar modelos em
  `docs/instalacao.md`).
