# Agente SQL para People Analytics

**A rotatividade caiu. Isso quer dizer que houve menos pedidos de demissão?** Na Lume Circuitos, empresa fictícia deste laboratório, houve 109 saídas voluntárias em cada ano. A taxa passou de 12,65% para 12,44% porque o quadro médio cresceu. O agente permite auditar essa leitura em português e ver a consulta SQL por trás de cada número.

| Lume Circuitos | 2024 | 2025 |
|---|---:|---:|
| Quadro no fechamento | 859 | 903 |
| Quadro médio usado no cálculo | 861,96 | 876,42 |
| Saídas voluntárias | 109 | 109 |
| Rotatividade voluntária | 12,65% | 12,44% |
| Horas extras | 88.544 | 110.200 |

**Decisão de RH.** Antes de atribuir a melhora da taxa a uma política de retenção, vale examinar a mudança no quadro e a distribuição das saídas. A alta de 24,5% nas horas extras também merece investigação por unidade. Estes agregados permitem localizar a variação. Atribuir uma causa exigiria evidências adicionais, como demanda e escala de trabalho.

[20 perguntas respondidas](testes/casos.md) · [Código](agente.py) · [Testes](test_agente.py) · [Dados agregados](dados/lume.csv)

## Como experimentar

Use Python 3.10 ou superior com SQLite. A biblioteca padrão é suficiente. O agente funciona offline, sem credenciais, instalação de pacotes ou serviços pagos. Abra o terminal na pasta do projeto.

```powershell
python agente.py "Qual foi o turnover voluntário por unidade em 2025?"
python agente.py "Quantos pedidos de demissão tivemos em 2025?"
python agente.py "Qual foi o custo de pessoal da Logística em 2025?"
python agente.py "Quanto custaram as saídas voluntárias em 2025?"
python agente.py "Qual foi o turnover em 2025?"
python -m unittest -v
```

No Windows, se o inicializador estiver no PATH, também é possível usar `py -3` no lugar de `python`. Para o modo interativo, execute `python agente.py`. Uma linha vazia encerra a sessão.

Informe um indicador e um ano, 2024 ou 2025. O mês é opcional e deve vir por extenso. Escolha uma unidade, escreva “por unidade” ou omita esse filtro para ver o consolidado. Cada pergunta define seu próprio recorte.

## Da pergunta à consulta

**“Qual foi o turnover voluntário por unidade em 2025?”**

| Unidade | Taxa |
|---|---:|
| Corporativo | 7,49% |
| Engenharia | 7,86% |
| Logística | 14,22% |
| Montagem | 14,25% |
| Serviços | 14,94% |

O programa mostra a expressão, os parâmetros e a similaridade usada na seleção do indicador. Neste caso, os parâmetros são `inicio = 2025-01`, `fim = 2025-12` e `unidade = null`.

```sql
SELECT unit AS unidade, 200.0 * COUNT(DISTINCT month) * SUM(voluntary) / NULLIF(SUM(opening + headcount),0) AS valor
FROM mensal WHERE month BETWEEN :inicio AND :fim
  AND (:unidade IS NULL OR unit = :unidade)
GROUP BY unit ORDER BY unit
```

**“Qual foi o turnover em 2025?”** O agente pede que se especifique a modalidade voluntária ou involuntária antes de consultar o banco. O mesmo cuidado evita que “custo” sem qualificadores vire automaticamente “folha”.

## Como o agente escolhe uma ação

1. Identifica o período e o recorte organizacional. Verifica se a pergunta contém escopos incompatíveis ou pedidos individuais.
2. Aprende o peso das palavras em exemplos rotulados, com frequência binária e IDF suavizado. O classificador de vizinho mais próximo compara vetores normalizados por similaridade de cosseno. A melhor classe precisa alcançar 0,68 e superar a segunda em pelo menos 0,055. São limites heurísticos. A similaridade mede proximidade textual e não representa probabilidade de acerto.
3. Escolhe entre solicitar esclarecimento e compor uma consulta de leitura. As expressões vêm de um catálogo fechado. Os valores dos filtros entram como parâmetros vinculados.
4. Consulta o SQLite em memória e apresenta indicador, período, recorte, valor, SQL e parâmetros. O texto livre da pergunta nunca é executado como SQL.

A base contém 120 linhas agregadas por mês e unidade. Na carga, o programa confere a grade de meses, o mínimo de 15 pessoas no quadro inicial e final de cada grupo e a conciliação do quadro. Após a carga, o SQLite opera com `query_only` e um autorizador restrito às leituras da tabela mensal e às funções previstas. O limite de tamanho é um critério didático. Qualquer aplicação com dados reais exigiria avaliação própria de acesso, privacidade e risco de reidentificação.

## Definições para auditoria

| Indicador | Regra |
|---|---|
| Quadro | Soma dos ativos no fechamento do último mês do período |
| Custo de pessoal | Soma da folha sintética com encargos e horas extras, em reais |
| Saídas voluntárias | Contagem acumulada de desligamentos a pedido |
| Turnover voluntário | Saídas voluntárias divididas pelo quadro médio do período, em percentual |
| Turnover involuntário | Mesma regra com as saídas involuntárias |
| Custo estimado das saídas voluntárias | Três vezes a soma dos salários mensais das saídas voluntárias, como hipótese bruta de reposição |
| Horas extras | Soma das horas adicionais no período |

O quadro médio é a soma dos quadros de abertura e fechamento dividida por duas vezes o número de meses distintos. No consolidado, a soma inclui todas as unidades antes da divisão. A taxa de um mês cobre apenas aquele mês. A estimativa de custo não equivale a economia realizada.

## Verificação e limites

| Verificação | Resultado de referência |
|---|---|
| Perguntas em português | 20 de 20 com indicador, período, unidade e valor corretos |
| Regressão numérica | 1.092 de 1.092 comparações dentro de 1 × 10⁻¹⁰ em valor absoluto |
| Agrupamento | 7 indicadores em 5 unidades, conferidos para 2025 |
| Perguntas ambíguas, fora do escopo ou restritas | 30 de 30 interrompidas antes da consulta |
| Restrições no banco | 5 operações vedadas pelo autorizador |

A grade numérica combina sete indicadores, 24 meses avulsos e dois anos completos, cinco unidades e o consolidado. A maior diferença observada foi de aproximadamente 1,78 × 10⁻¹⁵ ponto percentual. Os casos de linguagem foram elaborados para esta demonstração e podem compartilhar vocabulário com os exemplos. O teste de regressão mede equivalência de cálculo. A qualidade em linguagem livre exigiria uma amostra independente de perguntas reais.

A solução cobre um indicador por vez, em um vocabulário de RH delimitado. Nomes de unidades desconhecidas, projeções, explicações causais, consultas individuais e intervalos arbitrários estão fora do escopo. Uma formulação nova pode exigir reformulação ou sofrer classificação incorreta. Confira o indicador e o período exibidos antes de usar o resultado.

## Origem e reprodução da referência

O projeto usa uma seleção de dez campos do [painel sintético da Lume Circuitos](https://github.com/gsasr/people-analytics-ai-copilot/blob/3540ae8cf141856639b4decd3847a3a6b7d352c0/site/data.json). A referência numérica vem das funções `select` e `metrics` do [motor original em JavaScript](https://github.com/gsasr/people-analytics-ai-copilot/blob/3540ae8cf141856639b4decd3847a3a6b7d352c0/site/engine.mjs). As duas taxas são convertidas de fração para percentual. O arquivo [referencia.csv](testes/referencia.csv) já acompanha o projeto e os testes em Python funcionam sem Node.js. Veja a [licença do projeto de origem](dados/LICENCA-ORIGINAL.txt).

Para uma verificação opcional, com Node.js e uma cópia local do projeto de origem na revisão indicada, execute o comando abaixo. Ele imprime o CSV no terminal e preserva o arquivo de referência.

```powershell
node testes/referencia.mjs ../people-analytics-ai-copilot/site
```
