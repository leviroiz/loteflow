# Arquitetura

## Objetivos

O LoteFlow foi estruturado para demonstrar uma aplicação web pequena sem misturar regras de negócio, persistência de sessão e apresentação. A distribuição pública assume três restrições:

1. inicialização completamente offline;
2. dados exclusivamente sintéticos;
3. ausência de código ou configuração de integrações privadas.

## Fluxo de uma consulta

1. O navegador solicita a página renderizada pelo FastAPI.
2. O cookie de sessão é validado por `AuthService` e `AuthStore`.
3. A rota aplica a autorização correspondente ao perfil.
4. `ConsignmentService` solicita registros à fonte mock.
5. O domínio converte eventos sintéticos em saldos por cliente.
6. A API retorna um payload estável para a interface.
7. Os ES Modules validam o payload, aplicam filtros locais e constroem o DOM.

## Limites das camadas

### Domínio

`app/domain/consignments.py` concentra o cálculo e não conhece FastAPI, SQLite, templates ou variáveis de ambiente. Entradas e saídas simples permitem testes determinísticos.

### Dados

`app/data/` contém o catálogo de vendedores e as transações criadas especificamente para a demonstração. As duas personas públicas ficam junto da autenticação, em `app/auth.py`. Nenhum registro deriva de ambiente empresarial.

### Serviço

`app/services/consignments.py` orquestra atrasos e cenários mock, calcula carteiras e produz os resumos de vendedor e administrador.

### Web e acesso

`app/main.py` define somente HTTP e apresentação. `app/dependencies.py` resolve sessão e autorização. `app/auth.py` cuida do schema local, hashing de senha e tokens de sessão.

### Frontend

- `api.js`: transporte, timeout e erros normalizados;
- `formatters.js`: apresentação de moeda, quantidade, data e texto;
- `dashboard.js`: estado, filtros e renderização segura;
- `login.js`: fluxo de autenticação.

## Extensão deliberada

Uma integração real deve ser implementada fora desta distribuição, atrás da mesma fronteira de dados, com sua própria gestão de segredos, observabilidade, política de retry e testes de contrato. Não se recomenda adicionar URLs ou credenciais ao repositório.
