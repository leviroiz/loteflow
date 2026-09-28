# Cenários mock

Os cenários existem para demonstrar estados do produto e permitir testes sem rede.

## `data`

Retorna carteiras fictícias distribuídas entre vendedores. O conjunto inclui:

- lote com venda parcial;
- lote com devolução parcial;
- novo ciclo após quitação completa do anterior;
- contrato contínuo que mantém o histórico relevante;
- cliente integralmente quitado, que não aparece entre os saldos em aberto;
- valores financeiros para validar totalização. O arredondamento de frações de
  centavo é exercitado isoladamente nos testes de domínio.

## `empty`

Retorna o mesmo contrato de API com `items` vazio e resumos zerados. A interface mostra um estado de base vazia, diferente de uma busca sem correspondência.

## `error`

Produz uma falha controlada com código estável e mensagem pública. A interface limpa os resultados, preserva consistência das métricas e oferece retry.

## Atraso artificial

`MOCK_DELAY_MS` controla a latência simulada. O valor deve permanecer pequeno em desenvolvimento e pode ser zerado nos testes.

```env
MOCK_DELAY_MS=650
```

O atraso serve somente para tornar o estado de loading observável. Não representa desempenho de nenhum sistema real.
