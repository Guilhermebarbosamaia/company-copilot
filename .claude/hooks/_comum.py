"""Utilitários compartilhados pelos hooks PreToolUse do Company Copilot.

Cada hook lê o JSON da ferramenta no stdin e, para bloquear, escreve o motivo
no stderr e sai com código 2. Só usa a biblioteca padrão.
"""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path, PurePosixPath

# Claude Code lê a saída dos hooks em UTF-8; no Windows o padrão seria cp1252 (acentos quebrados).
for _fluxo in (sys.stdout, sys.stderr):
    _fluxo.reconfigure(encoding="utf-8")

SEPARADORES = {";", "&&", "||", "|", "&", "(", ")", "|&", ";;"}
EMBRULHOS = {"sudo", "time", "nohup", "command", "exec", "nice"}


def ler_entrada() -> dict:
    try:
        return json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return {}


def bloquear(motivo: str) -> None:
    print(f"BLOQUEADO pelo hook do projeto: {motivo}", file=sys.stderr)
    sys.exit(2)


def raiz_projeto() -> Path:
    raiz = os.environ.get("CLAUDE_PROJECT_DIR")
    return Path(raiz) if raiz else Path(__file__).resolve().parents[2]


def diretorio_atual(dados: dict) -> Path:
    return Path(dados.get("cwd") or os.getcwd())


def resolver(caminho: str, base: Path) -> Path:
    p = Path(caminho).expanduser()
    if not p.is_absolute():
        p = base / p
    return Path(os.path.normpath(p))


def dentro_de(caminho: Path, pasta: Path) -> bool:
    try:
        caminho.relative_to(Path(os.path.normpath(pasta)))
        return True
    except ValueError:
        return False


def segmentos(comando: str) -> list[list[str]]:
    """Divide um comando shell em comandos simples (separados por ; && || | etc.)."""
    texto = comando.replace("\n", " ; ")
    lex = shlex.shlex(texto, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        tokens = list(lex)
    except ValueError:
        tokens = texto.split()
    resultado, atual = [], []
    for t in tokens:
        if t in SEPARADORES:
            if atual:
                resultado.append(atual)
            atual = []
        else:
            atual.append(t)
    if atual:
        resultado.append(atual)
    return resultado


def separar_ambiente(seg: list[str]) -> tuple[dict[str, str | None], list[str]]:
    """Separa `VAR=x`, `env -u VAR` e embrulhos (sudo, time...) do comando em si.

    Valor None significa variável removida (env -u).
    """
    env: dict[str, str | None] = {}
    i = 0
    while i < len(seg):
        t = seg[i]
        if t in EMBRULHOS:
            i += 1
        elif t == "env":
            i += 1
            while i < len(seg) and seg[i].startswith("-"):
                if seg[i] in ("-u", "--unset") and i + 1 < len(seg):
                    env[seg[i + 1]] = None
                    i += 2
                elif seg[i].startswith("--unset="):
                    env[seg[i].split("=", 1)[1]] = None
                    i += 1
                else:
                    i += 1
        elif "=" in t and not t.startswith("=") and t.split("=", 1)[0].isidentifier():
            nome, valor = t.split("=", 1)
            env[nome] = valor
            i += 1
        else:
            break
    return env, seg[i:]


GIT_OPCOES_COM_VALOR = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}


def analisar_git(resto: list[str], cwd: Path):
    """Retorna (subcomando, argumentos, diretório) se o comando for git; senão None."""
    if not resto or PurePosixPath(resto[0]).name != "git":
        return None
    i, diretorio = 1, cwd
    while i < len(resto) and resto[i].startswith("-"):
        op = resto[i]
        if op == "-C" and i + 1 < len(resto):
            diretorio = resolver(resto[i + 1], diretorio)
        if op in GIT_OPCOES_COM_VALOR:
            i += 2
        else:
            i += 1
    if i >= len(resto):
        return None
    return resto[i], resto[i + 1 :], diretorio


def git(diretorio: Path, *args: str) -> str:
    try:
        r = subprocess.run(
            ["git", *args], cwd=diretorio, capture_output=True, text=True, timeout=5
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def ler_dotenv(caminho: Path) -> dict[str, str]:
    valores: dict[str, str] = {}
    try:
        linhas = caminho.read_text(encoding="utf-8").splitlines()
    except OSError:
        return valores
    for linha in linhas:
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        nome, valor = linha.split("=", 1)
        valores[nome.strip().removeprefix("export ").strip()] = valor.strip().strip("'\"")
    return valores


def pedir_confirmacao(motivo: str) -> None:
    """Não bloqueia: faz o Claude Code perguntar ao usuário antes de seguir."""
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
        "permissionDecisionReason": f"Hook do projeto: {motivo}",
    }}, ensure_ascii=False))
    sys.exit(0)
