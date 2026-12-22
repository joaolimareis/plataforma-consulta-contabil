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

Sem usuário de serviço, use o login de uma pessoa. A porta 8020 precisa chegar ao servidor
(por exemplo, túnel SSH `8020 -> localhost:8020`):

```bash
sh scripts/entrar_databricks.sh
```

Abra no navegador o endereço `Opening https://...` que aparece na tela. O login fica salvo em
`credenciais/` (só a sincronização enxerga; fora do Git e da imagem) e as cargas agendadas o renovam
sozinhas. Quando o Databricks não aceitar mais a renovação, a carga para, os administradores veem um
aviso na plataforma e basta rodar o script de novo.

> O login salvo dá acesso a tudo o que aquela pessoa enxerga no Databricks. Prefira um usuário de
> serviço (`DATABRICKS_CLIENT_ID`/`SECRET`) assim que houver um: ele tem preferência sobre o login salvo,
> e depois disso a pasta `credenciais/` pode ser apagada.

### Educação básica (opcional)

Para copiar matrículas, metas e inadimplência do sistema acadêmico, informe o catálogo e o schema em
`config/instituicao.toml`:

```toml
[educacao]
origem = "catalogo.schema"
```

Só as tabelas e colunas listadas em `core/educacao.py` são copiadas, e só das escolas cujo código contábil
é de uma entidade permitida. Quem faz a carga precisa de leitura nesse schema no Databricks.

## 5. Agendar

Veja `instalacao/crontab.txt` (05h, 06h e 07h; confira o fuso com `timedatectl`). O registro de cada
carga fica em `/var/log/plataforma-sync.log`. A linha `*/5` atende o botão "Buscar dados novos": só consulta o
banco local e roda a carga quando há pedido pendente.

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

## 7. Primeiro administrador

Ninguém entra sem estar cadastrado. Crie o primeiro administrador; os demais usuários são
cadastrados por ele na tela **Usuários**:

```bash
sudo docker compose exec plataforma python scripts/criar_admin.py --email nome@instituicao.edu.br --nome "Nome Completo"
```

A senha temporária aparece uma única vez e precisa ser trocada no primeiro acesso.

## 8. Login com conta Microsoft (opcional)

1. No Microsoft Entra ID, registre um aplicativo (contas só deste diretório) com URI de
   redirecionamento do tipo **Web**: `https://ENDERECO-DA-PLATAFORMA/oauth2callback`
   (para testes pelo túnel: `http://localhost:8501/oauth2callback`).
2. Crie um segredo do cliente e preencha no `.env`: `MS_TENANT_ID`, `MS_CLIENT_ID`,
   `MS_CLIENT_SECRET`, `MS_REDIRECT_URI` e `COOKIE_SECRET` (`openssl rand -hex 32`).
3. Em `config/instituicao.toml`, `[acesso] dominios_microsoft` limita os domínios aceitos.
4. `docker compose up -d`. O botão "Entrar com conta Microsoft" aparece sozinho.

Mesmo com a conta Microsoft válida, a pessoa só entra se estiver cadastrada e ativa na tela Usuários.

## 9. Acesso à rede

A plataforma escuta na porta `8501`.

### Publicar com nome e HTTPS num Nginx que já existe

Quando o servidor já tem um Nginx em Docker atendendo as portas 80/443 (de outro sistema):

1. Esse Nginx precisa carregar uma pasta de sites extras: `include /etc/nginx/sites-extra/*.conf;`
   na configuração dele e a pasta do servidor ligada a ela (ex.: `/opt/nginx-extra:/etc/nginx/sites-extra:ro`).
2. Copie `instalacao/nginx/contabil.conf.exemplo` para essa pasta, trocando o nome e o certificado.
3. No `.env` da plataforma: `COMPOSE_FILE`, `REDE_PROXY` e `PORTA_PLATAFORMA` (veja
   `instalacao/compose.proxy.yml`) e `sudo docker compose up -d`.
4. `sudo docker exec NOME_DO_NGINX nginx -t` e, se passar, `sudo docker exec NOME_DO_NGINX nginx -s reload`
   (recarrega sem derrubar os outros sites).
5. Login Microsoft: `MS_REDIRECT_URI=https://NOME/oauth2callback`.

O site da plataforma usa o DNS interno do Docker a cada pedido: com a plataforma desligada, o Nginx
continua subindo e os outros sites não são afetados. 
O banco só aceita conexões de dentro do servidor (`127.0.0.1:5433`).
