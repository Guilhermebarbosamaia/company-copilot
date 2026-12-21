"""Roda as evals contra a API do Claude de verdade (tem custo). Uso:

    make evals                                   # no Docker
    python -m evals.rodar [--modelo M] [--juiz M] [--casos id1,id2] [--meta M2,M3] [--minimo 0.9]

Cria um banco temporário com fixtures/semente_agente.sql, responde cada pergunta do
dataset com o agente real e avalia. Salva o resultado em evals/resultados/.
Sai com código 1 se o acerto ficar abaixo do mínimo.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict, replace
from datetime import date, datetime
from functools import partial
from pathlib import Path

import psycopg

from agente.banco import conectar_leitura
from agente.chat import Agente
from agente.config import Config
from db.testes import banco_temporario
from evals.avaliadores import ResultadoCaso, checar, criar_juiz

PASTA = Path(__file__).resolve().parent
RAIZ = PASTA.parent
DATASET = PASTA / "dataset.json"
SEMENTE = RAIZ / "fixtures" / "semente_agente.sql"


def carregar_casos(caminho: Path = DATASET, ids: list[str] | None = None, metas: list[str] | None = None) -> list[dict]:
    casos = json.loads(caminho.read_text(encoding="utf-8"))["casos"]
    if ids:
        desconhecidos = set(ids) - {c["id"] for c in casos}
        if desconhecidos:
            raise SystemExit(f"casos inexistentes: {', '.join(sorted(desconhecidos))}")
        casos = [c for c in casos if c["id"] in ids]
    if metas:
        casos = [c for c in casos if c.get("meta") in metas]
        if not casos:
            raise SystemExit(f"nenhum caso para {', '.join(metas)} (veja docs/meta.md)")
    return casos


def agrupar_por_semente(casos: list[dict]) -> list[tuple[str | None, list[dict]]]:
    """Casos com `semente_extra` rodam em banco próprio: os dados a mais mudariam a resposta dos outros."""
    grupos: dict[str | None, list[dict]] = {}
    for caso in casos:
        grupos.setdefault(caso.get("semente_extra"), []).append(caso)
    return list(grupos.items())


def semear_extra(url_banco: str, caso: dict) -> None:
    if caso.get("semente_extra"):
        with psycopg.connect(url_banco, autocommit=True) as conn:
            conn.execute((RAIZ / caso["semente_extra"]).read_text(encoding="utf-8"))


# Juiz fixo, independente do modelo do agente: comparar modelos exige o mesmo avaliador,
# e um modelo não deve corrigir as próprias respostas.
JUIZ_PADRAO = "claude-sonnet-5-5"


def rodar_casos(agente, casos: list[dict], juiz=None, ao_terminar=None) -> list[ResultadoCaso]:
    resultados = []
    for caso in casos:
        r = ResultadoCaso(id=caso["id"], pergunta=caso["pergunta"])
        try:
            resposta = agente.responder(
                caso["pergunta"],
                historico=caso.get("historico", []),
                usuario="evals",
                hoje=date.fromisoformat(caso["hoje"]) if caso.get("hoje") else None,
            )
            r.resposta = resposta.texto
            r.ferramentas = [asdict(f) for f in resposta.ferramentas]
            r.uso = resposta.uso
            r.verificacoes = checar(caso, resposta, juiz)
        except Exception as e:  # uma falha não interrompe as outras
            r.erro = f"{type(e).__name__}: {e}"
        resultados.append(r)
        if ao_terminar:
            ao_terminar(r)
    return resultados


def resumo(resultados: list[ResultadoCaso]) -> dict:
    total = len(resultados)
    aprovados = sum(r.aprovado for r in resultados)
    return {
        "aprovados": aprovados,
        "total": total,
        "acerto": round(aprovados / total, 3) if total else 0.0,
        "tokens_entrada": sum(r.uso.get("tokens_entrada", 0) for r in resultados),
        "tokens_saida": sum(r.uso.get("tokens_saida", 0) for r in resultados),
        "tokens_cache_escrita": sum(r.uso.get("tokens_cache_escrita", 0) for r in resultados),
        "tokens_cache_leitura": sum(r.uso.get("tokens_cache_leitura", 0) for r in resultados),
    }


def por_meta(casos: list[dict], resultados: list[ResultadoCaso]) -> dict[str, tuple[int, int]]:
    """Placar (aprovados, total) por item de docs/meta.md."""
    meta_do_caso = {c["id"]: c.get("meta", "?") for c in casos}
    placar: dict[str, tuple[int, int]] = {}
    for r in resultados:
        ok, total = placar.get(meta_do_caso[r.id], (0, 0))
        placar[meta_do_caso[r.id]] = (ok + r.aprovado, total + 1)
    return dict(sorted(placar.items(), key=lambda kv: int(kv[0][1:]) if kv[0][1:].isdigit() else 999))


def imprimir(r: ResultadoCaso) -> None:
    marca = "OK  " if r.aprovado else "FALHOU"
    print(f"[{marca}] {r.id}")
    for falha in r.falhas():
        print(f"         {falha}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.rodar")
    parser.add_argument("--modelo", help="modelo do agente (padrão: AGENTE_MODELO)")
    parser.add_argument("--juiz", help=f"modelo do juiz (padrão: EVALS_MODELO_JUIZ ou {JUIZ_PADRAO})")
    parser.add_argument("--casos", help="ids separados por vírgula")
    parser.add_argument("--meta", help="itens de docs/meta.md separados por vírgula (ex.: M2,M4)")
    parser.add_argument("--minimo", type=float, default=0.9, help="acerto mínimo (0 a 1). Padrão 0.9")
    args = parser.parse_args(argv)

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Defina ANTHROPIC_API_KEY: as evals chamam a API do Claude de verdade.", file=sys.stderr)
        return 2
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("Defina DATABASE_URL (usuário que cria bancos): as evals usam um banco temporário.", file=sys.stderr)
        return 2

    import anthropic

    cliente = anthropic.Anthropic()
    config = Config()
    if args.modelo:
        config = replace(config, modelo=args.modelo)
    modelo_juiz = args.juiz or os.environ.get("EVALS_MODELO_JUIZ") or JUIZ_PADRAO
    casos = carregar_casos(ids=args.casos.split(",") if args.casos else None,
                           metas=args.meta.split(",") if args.meta else None)
    print(f"Evals: {len(casos)} casos | agente: {config.modelo} | juiz: {modelo_juiz}\n")

    resultados = []
    for _, grupo in agrupar_por_semente(casos):
        with banco_temporario(url) as url_banco:
            with psycopg.connect(url_banco, autocommit=True) as conn:
                conn.execute(SEMENTE.read_text(encoding="utf-8"))
            semear_extra(url_banco, grupo[0])
            agente = Agente(cliente, partial(conectar_leitura, url_banco), config=config)
            resultados += rodar_casos(agente, grupo, criar_juiz(cliente, modelo_juiz), ao_terminar=imprimir)

    placar = resumo(resultados)
    placar["por_meta"] = por_meta(casos, resultados)
    print("\nPor item da meta (docs/meta.md): " + " | ".join(
        f"{m} {ok}/{total}{'' if ok / total >= args.minimo else ' ABAIXO'}"
        for m, (ok, total) in placar["por_meta"].items()))
    print(f"\nAcerto: {placar['aprovados']}/{placar['total']} ({placar['acerto']:.0%}) | "
          f"tokens: {placar['tokens_entrada']} entrada, {placar['tokens_saida']} saída, "
          f"cache {placar['tokens_cache_escrita']} gravados / {placar['tokens_cache_leitura']} lidos | "
          f"mínimo: {args.minimo:.0%}")

    pasta = PASTA / "resultados"
    pasta.mkdir(exist_ok=True)
    arquivo = pasta / f"{datetime.now():%Y-%m-%d_%H%M}_{config.modelo}.json"
    arquivo.write_text(json.dumps(
        {"modelo": config.modelo, "juiz": modelo_juiz, "resumo": placar,
         "casos": [{**asdict(r), "aprovado": r.aprovado} for r in resultados]},
        ensure_ascii=False, indent=2, default=str,
    ), encoding="utf-8")
    print(f"Resultado salvo em {arquivo.relative_to(RAIZ)}")
    return 0 if placar["acerto"] >= args.minimo else 1


if __name__ == "__main__":
    sys.exit(main())
