# Segurança

## Escopo da demonstração

O LoteFlow é um projeto de portfólio executado com dados mock. As contas e a senha documentadas são públicas e existem apenas para alternar entre perfis demonstrativos. Não hospede esta configuração como sistema de produção.

## Dados e segredos

- Não adicione `.env`, bancos SQLite, dumps, logs ou exports ao Git.
- Use um cofre de segredos e variáveis injetadas pelo ambiente em uma adaptação real.
- Nunca substitua o mock por dados operacionais em branches ou ambientes públicos.
- Revise commits e o pacote final; `.gitignore` não remove arquivos já rastreados.

## Sessões

O exemplo aplica hashing de senha, tokens aleatórios armazenados apenas por hash, cookie `HttpOnly` e `SameSite=Strict`. Um produto real ainda deve adicionar, conforme seu risco:

- HTTPS obrigatório e cookie `Secure`;
- proteção CSRF explícita;
- rate limiting distribuído;
- rotação, auditoria e recuperação de contas;
- política de senha e provedor de identidade corporativo;
- HSTS, `Permissions-Policy` e monitoramento conforme a hospedagem.

## Reportar vulnerabilidades

Para um fork público, configure um canal privado no próprio repositório antes de aceitar reports. Evite abrir issues com credenciais, dados pessoais ou evidências sensíveis.
