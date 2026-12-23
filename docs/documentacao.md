# Como manter esta documentação

A documentação segue a abordagem **Docs-as-Code**: os textos ficam em `docs/`, em Markdown, no mesmo
repositório do código. Mudou o sistema, muda a documentação no **mesmo PR**. O pipeline gera o site e a
versão para PDF a cada push, então a documentação publicada sempre corresponde ao código daquela versão.

## Regras

1. **Toda mudança que altera o que alguém faz ou vê atualiza a documentação no mesmo PR**: uma tela nova,
   um comando novo, uma variável nova no `.env`, um script, uma regra de segurança.
2. **Toda versão tem sua entrada no `CHANGELOG.md`**, com a mesma versão de `core/__init__.py`. Os testes
   conferem isso: sem a entrada, o pipeline falha.
3. **Nada da instituição nos textos**: nem nomes de servidores, IPs, entidades, senhas ou nomes de pessoas.
   Use exemplos (`<IP do servidor>`, `1001`). Os testes procuram esses dados e falham se encontrarem.
4. **Cada página nova entra no menu** (`nav` em `mkdocs.yml`). O site é gerado em modo estrito: link
   quebrado ou página fora do menu faz o pipeline falhar.
5. **Diagramas em Mermaid** (blocos ` ```mermaid `), que ficam no texto e mudam junto com ele.

## Onde fica cada assunto

| Mudança | Arquivo |
|---|---|
| Visão geral, telas, perfis | `docs/index.md` |
| Componentes, banco, carga, assistente | `docs/arquitetura.md` |
| Instalação, `.env`, cron, Nginx | `docs/instalacao.md` |
| Rotina: atualizar, conferir carga, usuários, migrações | `docs/operacao.md` |
| Proteções e roteiro de incidente | `docs/seguranca.md` |
| Acesso do Power BI | `docs/power-bi.md` |
| O que mudou em cada versão | `CHANGELOG.md` (aparece em "Histórico de versões") |

## Ver antes de enviar

```bash
pip install -r requirements-docs.txt
mkdocs serve      # prévia em http://127.0.0.1:8000, atualiza a cada salvamento
mkdocs build      # o mesmo que o pipeline faz (falha em link quebrado)
```

## Exportar e enviar para o TI

1. No pipeline (GitHub Actions ou Azure Pipelines), abra a execução da versão e baixe o artefato
   **documentacao-site** (o site completo, abre no navegador, sem internet).
2. Para PDF: abra a página **Documento completo (para PDF)**, que reúne todas as páginas com capa e
   sumário, e use **Imprimir → Salvar como PDF**.
3. O arquivo leva a versão da plataforma na capa e no histórico; envie junto o número da versão.

Os dados específicos da instalação (endereços, servidores, contatos) ficam na documentação interna do TI,
fora do repositório, porque a cópia pública do código não pode conter dados da instituição.
