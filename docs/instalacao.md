# Instalação no servidor

Requisitos: Linux com Docker e Docker Compose, acesso de saída HTTPS ao Databricks (e ao provedor de IA),
cerca de 2 GB de memória livre e alguns GB de disco.

## 1. Código e configuração

```bash
git clone <URL-do-repositório> plataforma && cd plataforma
cp .env.example .env && chmod 600 .env
sed -i "s/^SENHA_ADMIN_BANCO=.*/SENHA_ADMIN_BANCO=$(openssl rand -hex 16)/" .env
sed -i "s/^SENHA_LEITURA_BANCO=.*/SENHA_LEITURA_BANCO=$(openssl rand -hex 16)/" .env
cp config/instituicao.exemplo.toml config/instituicao.toml
nano config/instituicao.toml     # nome, entidades, origens do Databricks, regras do assistente
```

O logotipo das exportações é opcional: `assets/logo.png`.

## 2. Credenciais do Databricks (`.env`)

| Variável | Onde pegar |
|---|---|
| `DATABRICKS_HOST` | SQL Warehouses → warehouse → Connection details → Server hostname |
| `DATABRICKS_HTTP_PATH` | Mesma tela → HTTP path |
| `DATABRICKS_CLIENT_ID` e `DATABRICKS_CLIENT_SECRET` | Usuário de serviço (*service principal*) criado pelo administrador, com OAuth secret |
| `DATABRICKS_TOKEN` | Alternativa ao usuário de serviço, se os tokens pessoais estiverem liberados |

O usuário de serviço precisa de `USE CATALOG`, `USE SCHEMA` e `SELECT` nas tabelas de origem e de
**Can use** no SQL Warehouse. Recomenda-se um warehouse pequeno, com *Auto stop* no mínimo.

## 3. Subir

```bash
sudo docker compose up -d --build
sudo docker compose ps            # banco e plataforma: running/healthy
```

## 4. Primeira sincronização

```bash
sudo docker compose run --rm sincronizacao python sincronizacao/sincronizar.py --forcar
```

Sem usuário de serviço, dá para sincronizar manualmente com o login pessoal (abre um endereço de login no
navegador; a porta 8020 precisa chegar ao servidor, por exemplo com túnel SSH):

```bash
sudo docker compose run --rm -p 127.0.0.1:8020:8020 -e DATABRICKS_LOGIN_NAVEGADOR=sim -e DATABRICKS_TOKEN= \
  sincronizacao python sincronizacao/sincronizar.py --forcar
```

## 5. Agendar

Veja `instalacao/crontab.txt` (05h, 06h e 07h; confira o fuso com `timedatectl`).

## 6. Assistente com IA (opcional)

No `.env`: `IA_PROVEDOR` (`anthropic`, `openai` ou `azure`), `IA_CHAVE`, `IA_MODELO` e, para Azure,
`IA_AZURE_ENDPOINT`. Para listar os modelos disponíveis numa chave da OpenAI:

```bash
sudo docker compose exec -T plataforma python -c "
import os; from openai import OpenAI
print('\n'.join(sorted(m.id for m in OpenAI(api_key=os.environ['IA_CHAVE']).models.list().data)))"
```

Teste da chave:

```bash
sudo docker compose up -d plataforma
sudo docker compose exec -T plataforma python -c "from core import ia; print(ia._chamar_ia('Responda só: OK', [{'role':'user','content':'teste'}], 20))"
```

`IA_ENVIAR_RESULTADOS=nao` impede que os números saiam do servidor (a resposta em texto fica mais simples).

## 7. Acesso

A plataforma escuta na porta `8501`. Para publicar com um nome, veja `instalacao/nginx-plataforma.conf`.
O banco só aceita conexões de dentro do servidor (`127.0.0.1:5433`).
