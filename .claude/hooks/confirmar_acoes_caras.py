#!/usr/bin/env python3
"""Limites: ações com custo ou que não têm volta pedem confirmação do usuário.

- evals de verdade (make evals, python -m evals.rodar): chamam a API do Claude e custam;
- docker compose down -v / --volumes: apaga o banco de trabalho;
- git push --force, git reset --hard, git clean -f: perdem trabalho;
- DROP DATABASE / dropdb.
"""

from pathlib import PurePosixPath

from _comum import analisar_git, diretorio_atual, ler_entrada, pedir_confirmacao, segmentos, separar_ambiente


def motivo(seg: list[str], cwd) -> str | None:
    _, resto = separar_ambiente(seg)
    if not resto:
        return None
    nome = PurePosixPath(resto[0]).name
    if nome == "make" and "evals" in resto[1:]:
        return "make evals chama a API do Claude e tem custo. Rodar só quando pedido."
    if "evals.rodar" in resto:
        return "evals.rodar chama a API do Claude e tem custo. Rodar só quando pedido."
    if nome == "docker" and "compose" in resto and "down" in resto and ({"-v", "--volumes"} & set(resto)):
        return "docker compose down -v apaga os volumes, incluindo o banco de trabalho."
    if nome == "dropdb" or "drop database" in " ".join(resto).lower():
        return "apagar um banco não tem volta."
    git = analisar_git(resto, cwd)
    if git:
        sub, args, _ = git
        if sub == "push" and any(a in ("-f", "--force", "--force-with-lease") or a.startswith("--force")
                                 or (a.startswith("+") and len(a) > 1) for a in args):
            return "git push forçado reescreve o histórico remoto."
        if sub == "reset" and "--hard" in args:
            return "git reset --hard descarta mudanças não commitadas."
        if sub == "clean" and any(a == "--force" or (a.startswith("-") and not a.startswith("--") and "f" in a) for a in args):
            return "git clean -f apaga arquivos não versionados (pode incluir dados em ./dados)."
    return None


def main() -> None:
    dados = ler_entrada()
    comando = (dados.get("tool_input") or {}).get("command", "")
    cwd = diretorio_atual(dados)
    for seg in segmentos(comando):
        if m := motivo(seg, cwd):
            pedir_confirmacao(m)


if __name__ == "__main__":
    main()
