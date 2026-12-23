# Segurança e roteiro de incidente

O cuidado principal é com os **dados copiados do Databricks**: nada deve sair da rede da instituição
sem que se saiba por quem e quando.

## O que protege os dados hoje

| Camada | Como |
|---|---|
| Rede | Só rede interna (DNS interno). HTTPS com cabeçalhos de segurança (`instalacao/nginx/contabil.conf.exemplo`). |
| Login | Usuários cadastrados; senha com scrypt; 5 erros bloqueiam por 15 min; mensagem de erro igual para todos os casos (não revela quem tem acesso). |
| Antes do login | Nenhum menu, entidade, sistema de origem ou dado aparece. |
| Perfis | `admin`, `usuario` e `tela` (TV: só os painéis, sem consultas e sem exportar). |
| Caminhos até os dados | Consulta livre de tabelas, dicionário e assistente fora do menu (0.14.1). |
| Exportações | Cada Excel/PDF fica registrado (`acesso.registro`, evento `exportacao`) e leva "Gerado por e-mail em data". |
| Banco | A plataforma lê com um usuário só de leitura; dados de alunos só agregados ou com pseudônimo. |
| Databricks | Só leitura; uma conexão por carga, sempre fechada; o log mostra quantas consultas cada carga fez. |
| Segredos | Só no `.env` e em `credenciais/` do servidor, fora do Git e da imagem. |
| Bibliotecas | Versões fixadas; `pip-audit` e Trivy em todo push **e todo dia**; Dependabot no GitHub. |
| Alertas | `scripts/alertas.py` manda resumo diário e alertas críticos para o Teams. |
| Cópias | `scripts/backup_banco.sh` todo dia, 7 dias guardados em `backups/` (só root). |

## Roteiro de incidente

Use quando houver suspeita de acesso indevido, vazamento ou falha grave. Todos os comandos rodam
**no servidor, na pasta da plataforma**. Anote a hora de cada passo.

### 1. Tirar o site do ar (segundos)

```bash
sudo mv /opt/nginx-extra/contabil.conf /opt/nginx-extra/contabil.conf.desligado   # pasta do exemplo da instalação
sudo docker exec NOME_DO_CONTAINER_NGINX nginx -s reload
```

Os outros sistemas do Nginx continuam no ar. Para parar também a plataforma e a carga:

```bash
sudo docker compose stop plataforma
sudo crontab -l > /root/crontab-antes-do-incidente.txt   # guarda o cron
sudo crontab -e                                          # comente as linhas da plataforma
```

### 2. Guardar as evidências (antes de mexer em mais nada)

```bash
EVID=~/incidente-$(date +%Y%m%d) && mkdir -p "$EVID"
sudo docker compose logs --no-color plataforma > "$EVID/plataforma.log"
cp registros/*.log "$EVID/" 2>/dev/null
./scripts/psql.sh -c "COPY (SELECT * FROM acesso.registro WHERE quando > now() - interval '30 days' ORDER BY quando) TO STDOUT WITH CSV HEADER" > "$EVID/registro_acessos.csv"
sudo docker logs NOME_DO_CONTAINER_NGINX --since 720h > "$EVID/nginx.log" 2>&1
```

No `registro_acessos.csv`, olhe principalmente: `login` de quem não deveria, `exportacao`,
`usuario_salvo` (mudança de perfil) e muitas `falha_login`.

### 3. Fechar as portas

| O quê | Como |
|---|---|
| Usuário suspeito | Tela **Usuários** → desativar (ou `./scripts/psql.sh -c "UPDATE acesso.usuarios SET ativo = false WHERE email = '...'"`) |
| Todas as sessões abertas | Trocar `COOKIE_SECRET` no `.env` e `sudo docker compose up -d plataforma` |
| Senha do banco da plataforma | Trocar `SENHA_ACESSO_BANCO` no `.env`, rodar `ALTER ROLE acesso_plataforma PASSWORD '...'` pelo `psql.sh` e reiniciar |
| Login do Databricks | `rm credenciais/databricks_login.json` e, se preciso, pedir à equipe responsável pelo Databricks para revogar as sessões do usuário; depois `sh scripts/entrar_databricks.sh` |
| Endereço do Teams | Apagar o workflow no Teams, criar outro e trocar `TEAMS_WEBHOOK_URL` |
| Certificado e chaves do servidor | Pedir ao TI a reemissão/troca |

### 4. Voltar para uma versão conhecida

```bash
git log --oneline -5           # ver as versões
git checkout v0.14.0           # ou a última tag confiável
sudo docker compose up -d --build
```

Se o banco foi alterado, restaure a última cópia boa (veja o cabeçalho de `scripts/backup_banco.sh`).

### 5. Avisar

1. Gerente de TI (e o encarregado de dados/LGPD da instituição, se houver dado de aluno ou pessoal envolvido).
2. A equipe responsável pelo Databricks, se houver suspeita sobre o acesso ao Databricks.
3. Registrar o que aconteceu, o que foi feito e quando (pode ser no próprio repositório, fora do código).

### 6. Religar

Só depois de entender a causa e fechar as portas:

```bash
sudo mv /opt/nginx-extra/contabil.conf.desligado /opt/nginx-extra/contabil.conf
sudo docker exec NOME_DO_CONTAINER_NGINX nginx -t && sudo docker exec NOME_DO_CONTAINER_NGINX nginx -s reload
sudo docker compose up -d
```

Confira o resumo do Teams no dia seguinte.
