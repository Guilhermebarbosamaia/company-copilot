---
name: explicar-pr
description: Explica uma pull request do Company Copilot em português simples — o que ela vai fazer, onde mexe (pastas, arquivos, banco, testes) e quais princípios do projeto estão em jogo (item da meta, requisito RF, regras do CLAUDE.md), com riscos e como conferir. Use quando o usuário escrever "explica o PR", "explica a PR #N", "o que esse PR faz", "explicar pr" ou /explicar-pr. Aceita número da PR, link ou nada (usa a PR da branch atual).
---

# Explicar uma PR

Explique uma PR para o dono do projeto entender e decidir o merge. Só leitura: não edite arquivos, não comente nem aprove a PR, não faça merge, não suba containers, não rode `make verify` nem `make evals`.

## 1. Descubra qual PR

- Argumento com número ou link → essa PR.
- Sem argumento → a PR da branch atual: `gh pr view --json number`. Se não houver, use o diff da branch contra `origin/main` e avise que ainda não existe PR.

## 2. Colete (em paralelo)

```bash
gh pr view <N> --json number,title,body,state,headRefName,baseRefName,author,commits,files,additions,deletions,mergeable,statusCheckRollup,closingIssuesReferences
gh pr diff <N>
```

Se a PR citar issues (`#N` no título, corpo, commits ou nome da branch), leia o título e o critério de pronto de cada uma: `gh issue view <N> --json title,body`.

Para cruzar com os princípios, leia:
- `docs/meta.md`: itens M1…, com a situação de cada um
- `docs/requisitos.md`: RF01–RF07, o que fica fora do escopo e os não funcionais
- `CLAUDE.md`: Regras 1–7 e o fluxo de desenvolvimento
- `docs/arquitetura.md`: só a seção da área tocada, se precisar

## 3. Analise

**O que faz:** o comportamento antes e depois, do ponto de vista de quem usa o produto (dono, equipe ou operador). Se a PR só muda teste, documento ou ferramenta de desenvolvimento, diga isso.

**Onde mexe:** agrupe os arquivos por área do projeto:
| Área | Pastas |
|------|--------|
| Painel | `painel/` (Livewire, rotas, views, testes PHP) |
| Agente | `agente/` (ferramentas, prompt, loop, API) |
| Conectores | `conectores/` (planilha, sincronizador) |
| Banco | `db/migrations/`, `db/migrar.py` |
| Evals | `evals/`, `fixtures/semente_agente.sql` |
| Fluxo/infra | `.claude/`, `Makefile`, `docker-compose.yml`, `tests/hooks`, `tests/estrutura` |
| Documentos | `docs/`, `CLAUDE.md` |
| Cliente | `clientes/<nome>/` |

Para cada área: uma linha com o que mudou e os arquivos principais. Diga também quais testes foram criados ou alterados.

**Princípios associados:** só cite o que o diff comprova.
- Item da meta (M1…) que a PR avança, e se ela muda a situação na `docs/meta.md`.
- RF que ela atende.
- Regras do CLAUDE.md tocadas. Para cada uma, diga se a PR **respeita** ou **arrisca**, com o trecho que mostra isso. Pontos para checar:
  - Regra 1: o agente nunca escreve. SQL de escrita ou conexão fora de `agente/banco.py` arrisca a regra.
  - Regra 2: código de um cliente só fica em `clientes/<nome>/`.
  - Regra 3: só o `agente/` chama a Claude API.
  - Regra 4: nenhum teste chama a API ou depende de `ANTHROPIC_API_KEY`.
  - Regra 5: gráfico é spec em JSON, e o dashboard não usa IA.
  - Regra 6: campo de cliente vai em `extras`, nunca em coluna nova.
  - Regra 7: tabela de negócio nova tem migration com os GRANTs.
  - Fluxo: caso novo de eval tem `"meta"`, e nenhum caso apagado ou critério afrouxado (não se baixa a régua).

**Riscos e pontos de atenção:** mudança sem teste, regra arriscada, migration que exige `make migrar`, mudança na meta ou nos hooks (pedem confirmação), conflito, CI falhando. Se não houver, diga "nenhum visível".

## 4. Responda neste formato (em português, direto)

```
## PR #<N> — <título>
`<head>` → `<base>` · <+adições/−remoções> em <N> arquivos · CI: <passou | falhou: nome | rodando> · <mergeável | conflito>

**O que vai fazer**
<2–4 frases, sem jargão desnecessário>

**Onde mexe**
- **<Área>:** <o que muda> (`arquivo`, `arquivo`)
- **Testes:** <quais cobrem a mudança | nenhum>

**Princípios associados**
| Princípio | Como a PR se relaciona |
|-----------|------------------------|
| M<x> — <nome> | <avança / conclui / não muda> |
| RF0<x> — <nome> | ... |
| Regra <n> — <resumo> | respeita: <evidência> / arrisca: <evidência> |

**Riscos / atenção**
- ...

**Para conferir antes do merge**
1. <comando ou verificação concreta, ex.: `make verify`, `make migrar`, testar tal tela>
```

Máximo de ~40 linhas. Sem evidência no diff, escreva "não verificado", sem chute. Não termine com recomendação de merge: a decisão é do usuário.
