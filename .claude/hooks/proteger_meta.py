#!/usr/bin/env python3
"""Limites: a régua não muda sem o dono do projeto.

Editar docs/meta.md (a meta), os hooks ou .claude/settings.json pede confirmação do usuário.
"""

from _comum import dentro_de, diretorio_atual, ler_entrada, pedir_confirmacao, raiz_projeto, resolver

MOTIVO = "{} define a meta ou os limites do projeto; mudar é decisão do dono do projeto."


def main() -> None:
    dados = ler_entrada()
    caminho = (dados.get("tool_input") or {}).get("file_path") or ""
    if not caminho:
        return
    alvo = resolver(caminho, diretorio_atual(dados))
    raiz = raiz_projeto()
    protegidos = [raiz / "docs" / "meta.md", raiz / ".claude" / "settings.json"]
    if alvo in protegidos or dentro_de(alvo, raiz / ".claude" / "hooks"):
        pedir_confirmacao(MOTIVO.format(alvo.relative_to(raiz).as_posix()))


if __name__ == "__main__":
    main()
