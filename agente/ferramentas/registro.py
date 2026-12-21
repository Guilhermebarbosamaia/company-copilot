"""Registro das ferramentas: função + descrição no formato de tools da API do Claude.

definicoes() vai no parâmetro `tools` da chamada à API (agente/chat.py).
O registro é aberto: a configuração do cliente (tarefa 4) pode registrar ferramentas próprias.
executar() roda a ferramenta que o Claude escolheu com os argumentos que ele mandou.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from agente.ferramentas import sql_livre, vendas
from agente.ferramentas.base import Resultado

DATA = {"type": "string", "format": "date", "description": "Data no formato AAAA-MM-DD."}
PENDENTES = {
    "type": "boolean",
    "description": "Somar também vendas pendentes. Padrão: falso (só concluídas).",
}

LISTA_CORTADA = (
    " total é a quantidade real; truncado=true significa que a lista em dados foi cortada pelo limite: "
    "responda quantidades com total, nunca contando a lista, e diga quantos mostrou (ex.: 'mostrando 50 de 200')."
)


@dataclass(frozen=True)
class Ferramenta:
    funcao: Callable[..., Resultado]
    descricao: str
    parametros: dict
    obrigatorios: tuple[str, ...] = ()
    usa_hoje: bool = False  # recebe `hoje` de executar(); não é argumento do modelo

    def definicao(self, nome: str) -> dict:
        return {
            "name": nome,
            "description": self.descricao,
            "input_schema": {
                "type": "object",
                "properties": self.parametros,
                "required": list(self.obrigatorios),
                "additionalProperties": False,
            },
        }


FERRAMENTAS: dict[str, Ferramenta] = {
    "top_produtos": Ferramenta(
        vendas.top_produtos,
        "Ranking de produtos num período, por quantidade ou por faturamento. ordem='maiores' (padrão): "
        "os que mais venderam; use para 'o que mais vendeu', 'produtos campeões', 'top 10 do mês'. "
        "ordem='menores': os que menos venderam, incluindo produtos ativos sem nenhuma venda; use para "
        "'o que menos vendeu', 'piores produtos', 'o que está parado'. Ignora vendas canceladas." + LISTA_CORTADA,
        {
            "ordem": {"type": "string", "enum": ["maiores", "menores"],
                      "description": "maiores (padrão) ou menores. Em menores entram produtos ativos sem venda."},
            "inicio": {**DATA, "description": "Primeiro dia do período (AAAA-MM-DD)."},
            "fim": {**DATA, "description": "Último dia do período, inclusive (AAAA-MM-DD)."},
            "limite": {"type": "integer", "minimum": 1, "maximum": 100, "description": "Quantos produtos. Padrão 10."},
            "por": {"type": "string", "enum": ["quantidade", "faturamento"], "description": "Critério. Padrão quantidade."},
            "incluir_pendentes": PENDENTES,
        },
        ("inicio", "fim"),
    ),
    "faturamento": Ferramenta(
        vendas.faturamento,
        "Faturamento total, número de vendas e ticket médio de um período, dia a dia, comparado ao "
        "período anterior (mês até hoje → mesmos dias do mês anterior; mês já fechado → mês anterior "
        "inteiro; outros períodos → mesmo número de dias logo antes). Use para 'quanto vendi', 'faturamento da semana vs. semana passada'. "
        "Ignora vendas canceladas.",
        {
            "inicio": {**DATA, "description": "Primeiro dia do período (AAAA-MM-DD)."},
            "fim": {**DATA, "description": "Último dia do período, inclusive (AAAA-MM-DD)."},
            "comparar": {"type": "boolean", "description": "Comparar com o período anterior. Padrão verdadeiro."},
            "incluir_pendentes": PENDENTES,
        },
        ("inicio", "fim"),
        usa_hoje=True,
    ),
    "estoque_baixo": Ferramenta(
        vendas.estoque_baixo,
        "Produtos ativos com estoque atual igual ou abaixo do estoque mínimo, zerados primeiro. "
        "Use para 'o que está acabando', 'o que preciso repor', 'quantos estão com estoque baixo'." + LISTA_CORTADA,
        {"limite": {"type": "integer", "minimum": 1, "maximum": 500, "description": "Máximo de produtos. Padrão 50."}},
    ),
    "vendas_canceladas": Ferramenta(
        vendas.vendas_canceladas,
        "Vendas canceladas num período: lista, quantidade, valor perdido, taxa de cancelamento e motivo "
        "(quando o cliente registra). Pode agrupar por cliente, vendedor, canal ou produto para ver quem "
        "mais cancela. Use para perguntas sobre cancelamentos." + LISTA_CORTADA,
        {
            "inicio": {**DATA, "description": "Primeiro dia do período (AAAA-MM-DD)."},
            "fim": {**DATA, "description": "Último dia do período, inclusive (AAAA-MM-DD)."},
            "agrupar_por": {"type": "string", "enum": ["cliente", "vendedor", "canal", "produto"],
                            "description": "Agrupamento opcional para ranking de cancelamentos."},
            "limite": {"type": "integer", "minimum": 1, "maximum": 500, "description": "Máximo de linhas. Padrão 50."},
        },
        ("inicio", "fim"),
    ),
    "consultar_sql": Ferramenta(
        sql_livre.consultar_sql,
        "RESERVA: executa um único SELECT nas tabelas do modelo quando nenhuma outra ferramenta responde "
        "(ex.: melhor cliente, vendas por cidade). Só leitura, resultado limitado. Considere só vendas com "
        "status 'concluida' para faturamento. Prefira sempre as ferramentas prontas." + LISTA_CORTADA,
        {
            "consulta": {"type": "string", "description": "Um único SELECT (ou WITH ... SELECT), sem ponto e vírgula."},
            "motivo": {"type": "string", "description": "Em poucas palavras, que pergunta esta consulta responde."},
            "limite": {"type": "integer", "minimum": 1, "maximum": 1000, "description": "Máximo de linhas. Padrão 200."},
        },
        ("consulta", "motivo"),
    ),
}


def registrar(nome: str, ferramenta: Ferramenta) -> None:
    """Encaixe para ferramentas específicas de um cliente (clientes/<nome>/)."""
    if nome in FERRAMENTAS:
        raise ValueError(f"já existe uma ferramenta chamada {nome!r}")
    FERRAMENTAS[nome] = ferramenta


def definicoes() -> list[dict]:
    return [f.definicao(nome) for nome, f in FERRAMENTAS.items()]


def executar(conn, nome: str, argumentos: dict | None = None, hoje: date | None = None) -> Resultado:
    """Executa uma ferramenta pelo nome. Argumentos desconhecidos são recusados.

    hoje: a data da conversa, no fuso do cliente; vai só para as ferramentas com usa_hoje.
    """
    if nome not in FERRAMENTAS:
        raise ValueError(f"ferramenta desconhecida: {nome!r}")
    ferramenta = FERRAMENTAS[nome]
    argumentos = dict(argumentos or {})
    desconhecidos = set(argumentos) - set(ferramenta.parametros)
    if desconhecidos:
        raise ValueError(f"{nome}: argumentos desconhecidos: {', '.join(sorted(desconhecidos))}")
    faltando = [p for p in ferramenta.obrigatorios if p not in argumentos]
    if faltando:
        raise ValueError(f"{nome}: faltam argumentos: {', '.join(faltando)}")
    if ferramenta.usa_hoje:
        argumentos["hoje"] = hoje
    return ferramenta.funcao(conn, **argumentos)
