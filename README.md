# LoteFlow

Painel demonstrativo para acompanhar lotes consignados, acertos de venda, devoluções e saldos pendentes. O projeto foi preparado para portfólio: funciona offline, usa apenas dados sintéticos e não possui qualquer conector, URL ou credencial de sistemas reais.

> **Projeto de demonstração.** As pessoas, empresas, códigos, datas, transações e valores deste repositório são fictícios. As credenciais abaixo são públicas e não devem ser reutilizadas em produção.

**[Abrir a demonstração no navegador](https://leviroiz.github.io/gestao-lotes-consignados-demo/).** É uma versão estática, com outro visual e os mesmos dados sintéticos. O login, as permissões e o cálculo do saldo ficam no servidor deste repositório: veja [Executar localmente](#executar-localmente).

![Painel do administrador: 5 clientes pendentes, 26 itens e R$ 3.160,00 em aberto, com o resumo por vendedor e a tabela de lotes](docs/images/painel-administrador.png)

## O problema

Operações de consignação distribuem produtos antes do acerto financeiro. Quando envio, venda e devolução vivem em eventos separados, a equipe precisa responder rapidamente:

- quais clientes ainda têm itens em aberto;
- qual vendedor concentra cada carteira;
- quanto do lote já foi vendido ou devolvido;
- qual quantidade e valor ainda precisam de acerto.

Planilhas e consultas isoladas tornam essa leitura lenta, sujeita a divergências e difícil de priorizar.

## A solução

O LoteFlow consolida eventos de lote em saldos por cliente e apresenta duas perspectivas:

- **Vendedor:** acesso restrito à própria carteira.
- **Administrador:** visão consolidada, comparação entre vendedores e filtros locais.

O domínio calcula o saldo pendente com precisão decimal e preserva a regra de ciclo atual. Uma fonte de dados mock reproduz cenários realistas sem depender de rede, ERP ou banco previamente preenchido.

## Funcionalidades

- autenticação com senha derivada por PBKDF2 e sessão armazenada apenas por hash;
- autorização server-side por perfil e carteira;
- visão individual e administrativa;
- métricas de clientes, itens e valor pendente;
- busca, filtros, ordenação e comparação por vendedor;
- cache no navegador e cancelamento de requisições anteriores;
- estados distintos de loading, erro, base vazia e filtro sem resultado;
- cenários interativos de demonstração: `data`, `empty` e `error`;
- layout responsivo e navegação acessível por teclado;
- banco SQLite criado localmente em runtime e ignorado pelo Git;
- suíte de testes e pipeline de integração contínua.

## Tecnologias

| Camada | Tecnologias |
| --- | --- |
| Backend | Python 3.11+, FastAPI, Jinja2 |
| Persistência local | SQLite |
| Frontend | HTML semântico, CSS responsivo, JavaScript ES Modules |
| Qualidade | Pytest, pytest-cov, Ruff, GitHub Actions |
| Execução | Uvicorn, Docker opcional |

## Arquitetura

```mermaid
flowchart LR
    B["Navegador"] -->|"HTML + ES Modules"| W["FastAPI"]
    B -->|"JSON same-origin"| R["Rotas /api"]
    W --> T["Templates Jinja2"]
    R --> A["AuthService"]
    R --> S["ConsignmentService"]
    A --> D[("SQLite local")]
    S --> M["MockDataSource"]
    M --> C["Cálculo de saldo"]
```

O serviço consome somente o módulo público de dados sintéticos, isolado das regras de domínio e da camada web. Não existe código capaz de acessar uma integração privada. Veja [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Executar localmente

### 1. Criar o ambiente

```bash
python -m venv .venv
```

No Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

No macOS ou Linux:

```bash
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

### 2. Iniciar

```bash
uvicorn app.main:app --reload
```

Acesse [http://127.0.0.1:8000](http://127.0.0.1:8000).

### 3. Entrar na demonstração

| Perfil | Usuário | Senha |
| --- | --- | --- |
| Administrador | `demo.admin` | `demo-access-2026` |
| Vendedor | `demo.seller` | `demo-access-2026` |

A tela de login também oferece atalhos para as duas personas.

## Executar com Docker

```bash
docker build -t loteflow .
docker run --rm -p 8000:8000 loteflow
```

## Cenários mock

O seletor **Cenário** no topo da aplicação exercita o comportamento completo da interface:

- `data`: carteiras e saldos sintéticos;
- `empty`: resposta válida sem pendências;
- `error`: falha controlada para validar a recuperação da UI.

O atraso artificial pode ser ajustado por `MOCK_DELAY_MS` (padrão: `650`) para tornar o loading observável. Detalhes em [docs/MOCK_SCENARIOS.md](docs/MOCK_SCENARIOS.md).

## Regra principal

Para cada cliente:

```text
quantidade pendente = quantidade enviada - quantidade vendida - quantidade devolvida
valor pendente      = valor enviado - valor vendido - valor devolvido
```

Eventos monetários usam `Decimal`, evitando resíduos de ponto flutuante. Na família de operação padrão, o ciclo fecha quando não resta peça com o cliente, mesmo que o acerto tenha saído por outro valor, e a diferença não passa para o ciclo seguinte. A família de contrato contínuo preserva todo o histórico relevante.

## Testes e qualidade

```bash
ruff check .
python -m pytest --cov=app --cov-report=term-missing
```

O pipeline em `.github/workflows/ci.yml` executa as mesmas verificações em Python 3.11 e 3.12, tanto em pushes quanto em pull requests, e exige cobertura mínima de 70%.

## Estrutura do projeto

```text
app/
├── data/            # dataset sintético e catálogo de vendedores
├── domain/          # regras puras de saldo
├── services/        # orquestração dos casos de uso
├── static/          # CSS, ES Modules e marca fictícia
├── templates/       # páginas Jinja2
├── auth.py          # hashing, personas demo, usuários e sessões
├── config.py        # configuração segura por ambiente
├── dependencies.py  # dependências e autorização FastAPI
└── main.py          # aplicação e rotas HTTP
docs/                # decisões de arquitetura e cenários mock
tests/               # domínio, serviços, autenticação e web
```

## Decisões de segurança e privacidade

- nenhum arquivo `.env` ou banco é versionado;
- o banco demo nasce do zero em runtime;
- não há cliente HTTP para sistemas empresariais;
- respostas de erro não retornam detalhes internos;
- cookies de sessão são `HttpOnly` e `SameSite=Strict`;
- Swagger/ReDoc padrão ficam desativados para preservar uma CSP somente local;
- todos os dados exibidos são declaradamente sintéticos;
- a interface insere conteúdo recebido com APIs seguras do DOM, sem interpolar dados em HTML.

Leia [SECURITY.md](SECURITY.md) antes de adaptar o projeto para um ambiente real.

## Aprendizados

- isolar regras de negócio puras reduz o custo de substituir uma integração por mocks confiáveis;
- anonimização segura exige remover também comentários, testes, bancos, assets e documentação — não apenas o `.env`;
- estados vazios e de erro precisam ser parte do contrato do produto, não exceções visuais;
- autorização deve ser aplicada no backend mesmo quando a interface oculta controles;
- fixtures úteis descrevem comportamentos do domínio, sem copiar registros operacionais.

## Licença

Distribuído sob a licença MIT. Consulte [LICENSE](LICENSE).
