# Histórico de versões

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e versionamento semântico.

## [0.15.0] - 2026-12-28

Economia de consultas no Databricks e avisos mais claros.

### Adicionado
- Conferência pela API do Unity Catalog antes de ligar o SQL Warehouse, com validação automática: só é usada
  depois de mostrar, em 3 conferências seguidas, que acompanha a origem (`plataforma.observacao_catalogo`).
- Estrutura das tabelas reaproveitada do dicionário (sem um `DESCRIBE` por tabela), relida em tabela nova, no
  dia da carga completa ou se a cópia falhar.
- Carga incremental por ano nas tabelas de `incremental`, com carga completa semanal (`dia_carga_completa`).
- Configuração nova em `[sincronizacao]`: `incremental`, `anos_incremental`, `dia_carga_completa`,
  `conferir_pelo_catalogo`.
- Migração 0006: situação "cancelado" nos pedidos do botão.

### Alterado
- Origem sem rodada nova não é mais erro: fica como `AGUARDANDO`. No site, só uma linha discreta para os
  administradores; aviso amarelo apenas para falha de verdade, com o motivo resumido.
- Botão "Buscar dados novos" só copia se houver dado novo; senão responde "Os dados já estavam atualizados".
- Pedidos cancelados ou terminados há mais de 24 horas não aparecem mais no topo.
- Alertas do Teams: falha de carga avisa na hora; origem parada só depois de 72 horas.
- Plataforma e sincronização usam a mesma imagem (`plataforma-contabil:local`): `up -d --build` atualiza as duas.
- Linha da meta de fé no gráfico de matrículas em âmbar.

### No servidor
- Rodar a migração 0006 e reconstruir com `sudo docker compose up -d --build`.

## [0.14.3] - 2026-12-23

Documentação como código (Docs-as-Code).

### Adicionado
- Site da documentação gerado de `docs/` com MkDocs (`mkdocs.yml`): menu, busca, diagramas Mermaid e a página
  "Documento completo (para PDF)", com capa trazendo a versão e a data. Funciona sem internet.
- O site é gerado em todo push (GitHub Actions e Azure Pipelines) e fica como artefato `documentacao-site`;
  link quebrado ou página fora do menu faz o pipeline falhar.
- Páginas novas: Início, Power BI e "Como manter esta documentação"; arquitetura e README atualizados.
- Testes: o `CHANGELOG.md` precisa ter a versão atual; toda página precisa estar no menu; nenhum dado da
  instituição nos textos.
- Modelo de PR (Azure DevOps e GitHub) com a conferência de documentação, versão e passos no servidor.

## [0.14.2] - 2026-12-23

### Alterado
- Assistente de consultas de volta ao menu (Visão geral), para administradores e usuários; nunca no perfil tela.
  Sem a chave da IA no servidor, só o administrador vê a página, que avisa que falta configurar.

### Adicionado
- Acesso opcional do Power BI ao banco: `instalacao/compose.banco-rede.yml` (porta na rede ligada pelo `.env`),
  `scripts/criar_leitura_bi.sh` (usuário `leitura_bi`, só leitura, sem o schema `acesso`) e
  `scripts/liberar_ip_banco.sh` (só os IPs informados entram, e só com `leitura_bi`).

## [0.14.1] - 2026-12-22

Segurança dos dados e telas de painel mais limpas.

### Segurança
- Sem login, nenhum menu aparece (antes, o menu da sessão anterior continuava visível depois de sair).
- Tela de entrada sem entidades nem nome do sistema de origem; mensagem de erro de login igual para e-mail
  inexistente, senha errada e conta bloqueada, com o mesmo tempo de resposta (não revela quem tem acesso).
- Consulta livre de tabelas, dicionário de dados e assistente saíram do menu (menos caminhos até os dados);
  o assistente volta, revisado, na 0.15.
- Perfil **tela** para a TV: só Resumo, Matrículas e Inadimplência, modo TV ligado, sem exportar e sem botões de
  carga; sessão de `sessao_tela_horas` (padrão 24 h). Migração **0005**.
- Exportações registradas (`acesso.registro`, evento `exportacao`) e marcadas com "Gerado por e-mail em data"
  (Excel, PDF e propriedades do arquivo).
- Alertas no Teams (`scripts/alertas.py`): resumo diário e alertas críticos (tentativas de login, administrador
  alterado, carga parada, login do Databricks vencido, serviço fora do ar, disco, certificado). Só contagens.
- Auditoria de segurança também diária nos pipelines; verificação da imagem Docker com Trivy; Dependabot.
- Cabeçalhos de segurança no exemplo do Nginx (HSTS, proteção contra abertura em outro site, sem versão).
- Cópia diária do banco (`scripts/backup_banco.sh`, 7 dias, só root).
- Roteiro de incidente: `docs/seguranca.md`.
- Ícone e logotipo da instituição em `assets/` (fora do Git): `scripts/gerar_icones.py`.

### Alterado
- Visual: azul institucional, página atual marcada em âmbar, título de página sem faixa, cartões com destaque,
  comparação com o ano anterior e mini gráficos; Resultado, Matrículas e Inadimplência ganharam cartão principal.
- Resumo do ano: linha do resultado mensal no gráfico e ranking de despesas por departamento.
- Menos texto nas telas: sem descrições, legendas e explicações (a explicação dos cálculos fica no "ⓘ" dos
  cartões e na aba Notas das exportações).

## [0.14.0] - 2026-12-22

Visual novo, pronto para ficar na TV do escritório, e carga mais controlada.

### Adicionado
- Visual "azul tecnológico" em todas as telas: menu no topo, faixa azul com o título, cartões de totais,
  fontes Inter e Space Grotesk (servidas pela própria plataforma, sem buscar nada na internet), gráficos e
  tabelas com a nova paleta.
- Ícone próprio na aba do navegador e logotipo com a sigla; o nome "Streamlit" saiu do título e do menu.
- Barra de status em todas as telas: quando o sistema contábil fechou e quando os dados foram copiados
  (dia e hora), com ponto verde/amarelo, e botão **Atualizar tela**.
- Botão **Buscar dados novos** (só administradores): pede uma carga ao servidor, que atende em até 5 minutos
  (`scripts/atender_pedidos.sh`, cron a cada 5 min). Um pedido por vez e no máximo um a cada 2 horas.
  Tabela `acesso.pedidos_carga` (migração 0004).
- **Modo TV** (menu da conta): esconde o menu, aumenta as letras, recarrega sozinho quando chegam dados novos e
  pode alternar entre Resumo do ano, Matrículas e Inadimplência a cada 1 a 10 minutos.
- "Como estes números são calculados" nas telas de Resumo, Balancete, Razão, Orçado x realizado, Matrículas e
  Inadimplência, e "como é calculado" nos cartões de totais.
- Excel e PDF: aba/seção **Notas** com a explicação dos cálculos, "Página X de Y", números inteiros com separador
  de milhar, data dos dados igual à da tela e ícone da plataforma quando não há logotipo da instituição.
- Erro numa tela não derruba a plataforma: mostra um código (registrado em `registros/erros.log`) e, para
  administradores, os detalhes técnicos.
- Auditoria automática de vulnerabilidades das bibliotecas (`scripts/auditar_dependencias.sh`, pip-audit) nos
  pipelines do Azure e do GitHub: falha conhecida quebra o build.
- Log de cada carga mostra quando a conexão com o Databricks abriu, quando fechou e quantas consultas fez.

### Alterado
- Conexão com o Databricks: uma por carga, sempre fechada no fim (também os cursores), mesmo com erro.
- Trava no banco impede duas cargas ao mesmo tempo (madrugada, botão ou manual).
- Versões mínimas das bibliotecas fixadas nas versões testadas e auditadas, com teto na próxima versão principal.
- Streamlit não consulta mais um site externo para descobrir o IP público ao iniciar (`browser.serverAddress`).
- Tela de entrada no novo formato (painel azul-marinho e cartão de login).
- Logs das bibliotecas do Databricks só mostram erros (o log da carga ficou legível).

## [0.13.0] - 2026-12-22

Educação básica: matrículas, metas, inadimplência e recebimentos.

### Adicionado
- Cópia diária das tabelas do sistema acadêmico (seção `[educacao]` em `config/instituicao.toml`), com
  **lista fechada** de tabelas e colunas em `core/educacao.py`: sem nome, documento, contato, responsáveis,
  saúde, deficiência, notas ou boletos. Só as escolas das entidades permitidas (pelo código contábil da escola).
- O código do aluno é trocado, na cópia, por um pseudônimo irreversível: dá para contar alunos sem identificar ninguém.
- Histórico da inadimplência (`historico_inadimplencia`): a origem guarda só a posição do dia; a plataforma
  guarda uma posição por sincronização.
- Tela **Matrículas e metas**: matriculados (alunos distintos, situação Matriculado ou Finalizado), meta, meta de
  fé, reservas de vaga, saídas, ano a ano, por série (vagas e ocupação), situação e motivos de saída.
- Tela **Inadimplência e recebimentos**: a receber, recebido, em aberto e % por ano e tipo de conta, evolução,
  recebimentos por mês e pontualidade dos pagamentos.
- Assistente: conhece as tabelas da educação e as regras de contagem; consultas só da educação dispensam o
  filtro de entidade (os dados já vêm restritos às escolas permitidas).
- Dados de exemplo e testes da educação (inclusive provando que colunas pessoais e outras escolas não são copiadas).

### Alterado
- Falha na cópia da educação não impede a da contabilidade: fica registrada como aviso.

## [0.12.0] - 2026-12-22

Publicação com nome e HTTPS.

### Adicionado
- `instalacao/nginx/contabil.conf.exemplo`: site da plataforma para um Nginx que já existe no servidor
  (HTTPS, WebSocket, e o Nginx continua subindo mesmo com a plataforma desligada).
- `instalacao/compose.proxy.yml`: coloca a plataforma na rede Docker desse Nginx (ligado pelo `.env`).

### Removido
- `instalacao/nginx-plataforma.conf` (substituído pelos arquivos acima).

## [0.11.0] - 2026-12-22

Atualização automática sem usuário de serviço.

### Adicionado
- Login salvo do Databricks: `scripts/entrar_databricks.sh` faz o login pelo navegador uma vez e a
  sincronização agendada renova o acesso sozinha. Fica em `credenciais/` (arquivo só do dono, fora do
  Git e da imagem; só o container da sincronização enxerga).
- A carga agendada nunca fica esperando login: sem login válido, ela para com status `LOGIN_VENCIDO`.
- Aviso para administradores na plataforma quando a última atualização falhou ou o login venceu.

### Alterado
- Ordem das credenciais: usuário de serviço > token > login salvo.

## [0.10.0] - 2026-12-21

Controle de acesso: só quem está cadastrado entra.

### Adicionado
- Login com **conta Microsoft** (Entra ID, opcional) e com **e-mail e senha**, na mesma tela.
- Tela **Usuários** (só administradores): cadastrar, editar perfil e forma de login, desativar,
  excluir, desbloquear, gerar senha temporária e ver o registro de acessos (com exportação).
- Tela **Minha conta**: dados do usuário e troca de senha.
- Senhas com hash scrypt; bloqueio de 15 min após 5 tentativas erradas; senha temporária com
  troca obrigatória no primeiro acesso; sessão de no máximo 10 h; mensagens de erro que não revelam
  quais e-mails existem.
- Registro de acessos em `acesso.registro` (o usuário de banco da plataforma não consegue apagar).
- Usuário de banco próprio para o controle de acesso (`acesso_plataforma`), separado do usuário
  de leitura dos relatórios; o assistente de IA não enxerga o schema `acesso`.
- `scripts/criar_admin.py` (primeiro administrador) e `scripts/gerar_segredos.py`
  (monta o `.streamlit/secrets.toml` do login Microsoft a partir do `.env`).
- Seção `[acesso]` em `config/instituicao.toml` (domínios aceitos no login Microsoft e login por senha).

### Corrigido
- `exportar_razao.py`: textos com caracteres de controle vindos do sistema de origem quebravam o Excel.

### Removido
- Variável `USUARIOS_PERMITIDOS` (substituída pela tela Usuários).

### Migrações
- `0003_controle_de_acesso.sql` (precisa de `SENHA_ACESSO_BANCO` no `.env`; instalações novas rodam sozinhas)

### Atualizando a partir da 0.9.0
1. Acrescente `SENHA_ACESSO_BANCO` ao `.env` e a seção `[acesso]` ao `config/instituicao.toml`.
2. `docker compose up -d --build`
3. Rode a migração 0003 e crie o primeiro administrador (veja `docs/operacao.md`).

## [0.9.0] - 2026-12-21

Primeira versão organizada para versionamento.

### Adicionado
- Configuração da instituição em `config/instituicao.toml` (fora do Git), com modelo fictício versionado.
- Variáveis `BANCO_NOME` e `BANCO_ADMIN` no `.env`.
- `scripts/exportar_razao.py` (razão completo para Excel, por período, entidades e departamentos).
- `scripts/psql.sh` (atalho para o banco) e `scripts/migracoes/`.
- Testes de unidade e de integração (Databricks simulado), ruff, GitHub Actions e Azure Pipelines.
- Documentação em `docs/`.

### Alterado
- Nomes da instituição, entidades, origens e regras do assistente saíram do código para a configuração.
- Coluna de data da origem em `plataforma.log_copia` renomeada para `origem_atualizado_em`
  (a sincronização migra sozinha; ou rode a migração 0002).
- Logotipo das exportações: `assets/logo.png`.

### Migrações
- `0001_corrigir_ordem_dicionario.sql` (só para instalações anteriores a 21/12/2026 que já rodaram a correção: não repetir)
- `0002_renomear_coluna_log.sql`

### Atualizando uma instalação anterior
Antes de `docker compose up`, acrescente ao `.env` os nomes que o banco já usa
(instalações antigas: mantenha os nomes que já estão no `.env`) e coloque o
`config/instituicao.toml` da instituição.

## [0.8.0] - 2026-12-21

- Filtros avançados em todas as telas; exportação Excel e PDF no modelo institucional.
- Restrição de entidades; orçado x realizado com sinais alinhados; correção do dicionário de dados.

## [0.7.0] - 2026-12-21

- Primeira carga real (21 tabelas, ~5,5 milhões de linhas); sincronização com listagem rápida,
  progresso e proteção contra tabelas grandes demais.

## [0.5.0] - 2026-12-16

- Plataforma Streamlit, sincronização pull a partir do servidor interno, Docker Compose,
  assistente de consultas com IA.
