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

## Migrações de banco

Mudanças de estrutura ficam em `scripts/migracoes/`, numeradas. Ao atualizar para uma versão que traz
migrações novas, rode cada uma uma vez:

```bash
./scripts/psql.sh < scripts/migracoes/0002_renomear_coluna_log.sql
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
