---
name: briefing
description: Traz um briefing atualizado do Company Copilot (o que é, estado atual, branch e commits, tarefas feitas, requisitos pendentes, mudanças não commitadas e próximos passos). Use sempre que o usuário escrever "briefing do projeto", "briefing", "me atualiza do projeto", "onde paramos" ou /briefing.
---

# Briefing do projeto

Monte um briefing curto e atual do Company Copilot a partir do repositório. Só leitura: não edite arquivos, não suba containers, não rode `make verify` nem `make evals`, não chame a API do Claude.

## 1. Colete (em paralelo, sem pedir confirmação)

Git:
```bash
git branch --show-current
git status --short
git log --oneline -15
git log --oneline main..HEAD
git diff --stat main...HEAD
```

Documentos (leia os que existirem):
- `CLAUDE.md` — regras e estrutura
- `docs/requisitos.md` — RF01–RF07 e fora do escopo
- `docs/arquitetura.md` e `docs/modelo-dados.md` — só se precisar de contexto
- `evals/dataset.json` — quantidade de casos
- `clientes/` — quais clientes já têm personalização

Inventário rápido:
- Ferramentas do agente: arquivos em `agente/ferramentas/` e o que `registro.py` registra
- Migrations: `ls db/migrations/`
- Conectores: `ls conectores/`
- Painel: rotas em `painel/routes/` e componentes Livewire em `painel/app/Livewire/` (se existirem)
- TODO/FIXME: `grep -rn "TODO\|FIXME" agente conectores db painel/app --include=*.py --include=*.php`

## 2. Cruze

- As "Tarefas N" vêm das mensagens de commit. Liste as concluídas e note a da branch atual (ex.: `tarefa-5-chat`).
- Para cada RF de `docs/requisitos.md`, diga se já há código que o atende (feito / parcial / não iniciado), com o arquivo que comprova. Não chute: se não achar evidência, marque "não verificado".
- Aponte riscos visíveis: mudanças não commitadas, branch à frente de `main` sem PR, TODOs, regras do CLAUDE.md que pareçam violadas.

## 3. Responda neste formato (em português, direto)

```
## Briefing — Company Copilot (<data de hoje>)

**O que é:** <1 frase>

**Onde estamos:** branch `<branch>`, <N> commits à frente de main, <limpo | X arquivos alterados>
Última tarefa: <Tarefa N: título>

**Feito**
- Tarefa 1: ...
- ...

**Requisitos**
| RF | Situação | Evidência |
|----|----------|-----------|

**Em aberto / riscos**
- ...

**Próximos passos sugeridos**
1. ...
2. ...

**Lembretes:** pronto só com `make verify` passando; `make evals` custa (meta ≥ 90%).
```

Mantenha em no máximo ~40 linhas. Próximos passos devem sair dos requisitos não atendidos e do estado da branch, não de invenção.
