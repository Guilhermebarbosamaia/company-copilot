#!/usr/bin/env python3
"""Regra 5: pytest nunca roda com ANTHROPIC_API_KEY preenchida (os testes usam mock).

Considera a chave vinda de: atribuição na linha (VAR=x pytest), export/unset anteriores,
o ambiente da sessão e, para `docker compose exec/run`, o .env da raiz (que o compose usa).
"""

import os
from pathlib import PurePosixPath

from _comum import bloquear, ler_dotenv, ler_entrada, raiz_projeto, segmentos, separar_ambiente

CHAVE = "ANTHROPIC_API_KEY"
MOTIVO = (
    "pytest com ANTHROPIC_API_KEY preenchida ({}). Os testes devem usar mock da Claude API. "
    "Rode com a chave vazia: `ANTHROPIC_API_KEY= pytest ...` ou "
    "`docker compose exec -e ANTHROPIC_API_KEY= agente pytest` (ou `make verify`)."
)


def roda_pytest(resto: list[str]) -> bool:
    nomes = [PurePosixPath(t).name for t in resto]
    if any(n in ("pytest", "py.test") for n in nomes):
        return True
    return any(a == "-m" and b == "pytest" for a, b in zip(resto, resto[1:]))


def via_docker(resto: list[str]) -> bool:
    return bool(resto) and PurePosixPath(resto[0]).name in ("docker", "docker-compose") and (
        "exec" in resto or "run" in resto
    )


def chave_passada_ao_container(resto: list[str], chave_sessao: str | None) -> str | None:
    """Valor de -e/--env ANTHROPIC_API_KEY no docker exec/run; None se não foi passado."""
    for i, t in enumerate(resto):
        valor = None
        if t in ("-e", "--env") and i + 1 < len(resto):
            valor = resto[i + 1]
        elif t.startswith("--env="):
            valor = t.split("=", 1)[1]
        elif t.startswith("-e") and len(t) > 2:
            valor = t[2:]
        if valor is None:
            continue
        if valor == CHAVE:
            return chave_sessao or ""
        if valor.startswith(CHAVE + "="):
            return valor.split("=", 1)[1]
    return None


def main() -> None:
    dados = ler_entrada()
    if dados.get("tool_name") != "Bash":
        return
    chave_sessao = os.environ.get(CHAVE) or None

    for seg in segmentos(dados.get("tool_input", {}).get("command", "")):
        env_linha, resto = separar_ambiente(seg)

        # export/unset alteram a chave para os comandos seguintes.
        if resto and resto[0] == "export":
            for t in resto[1:]:
                if t.startswith(CHAVE + "="):
                    chave_sessao = t.split("=", 1)[1] or None
            continue
        if resto and resto[0] == "unset" and CHAVE in resto[1:]:
            chave_sessao = None
            continue
        if not resto and CHAVE in env_linha:  # atribuição sozinha: VAR=x ; pytest
            chave_sessao = env_linha[CHAVE] or None
            continue

        if not roda_pytest(resto):
            continue

        chave_local = env_linha[CHAVE] if CHAVE in env_linha else chave_sessao
        if via_docker(resto):
            passada = chave_passada_ao_container(resto, chave_local)
            if passada is None:
                # Sem -e, o container recebe o valor do compose: ambiente do shell ou .env da raiz.
                passada = chave_local or ler_dotenv(raiz_projeto() / ".env").get(CHAVE, "")
                origem = "vinda do .env/ambiente para o container"
            else:
                origem = "passada com -e ao container"
            if passada:
                bloquear(MOTIVO.format(origem))
        elif chave_local:
            bloquear(MOTIVO.format("no ambiente do comando"))


if __name__ == "__main__":
    main()
