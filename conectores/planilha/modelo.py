"""Descrição das tabelas do modelo padrão do ponto de vista do conector."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from conectores.planilha import conversao as cv
from conectores.planilha.itens import somar_itens


@dataclass(frozen=True)
class Referencia:
    """Campo da planilha que cita outra tabela por código (ex.: cliente 'C001' -> cliente_id)."""

    coluna_banco: str  # ex.: cliente_id
    tabela: str  # ex.: clientes
    chave: str  # ex.: codigo
    rotulo: str  # ex.: cliente (para mensagens)
    feminino: bool = False  # "venda ... não encontrada"


@dataclass(frozen=True)
class Entidade:
    tabela: str
    campos: dict[str, Callable[[str], object]]  # campo da planilha -> conversor
    obrigatorios: tuple[str, ...]
    conflito: tuple[str, ...]  # colunas do banco usadas no upsert
    referencias: dict[str, Referencia] = field(default_factory=dict)
    apelidos: dict[str, str] = field(default_factory=dict)  # nome de coluna alternativo -> campo
    carimbo: str | None = None  # coluna preenchida com now() quando não vier na planilha
    # Junta as linhas do arquivo com a mesma chave de conflito; sem ela, a última linha prevalece.
    juntar: Callable[[list[dict]], dict] | None = None


T, D, DATA, B = cv.para_texto, cv.para_decimal, cv.para_data, cv.para_booleano

# Ordem de importação: quem é citado vem antes de quem cita.
ENTIDADES: dict[str, Entidade] = {
    "vendedores": Entidade(
        tabela="vendedores",
        campos={"codigo": T, "nome": T},
        obrigatorios=("codigo", "nome"),
        conflito=("codigo",),
    ),
    "clientes": Entidade(
        tabela="clientes",
        campos={"codigo": T, "nome": T, "cidade": T},
        obrigatorios=("codigo", "nome"),
        conflito=("codigo",),
    ),
    "produtos": Entidade(
        tabela="produtos",
        campos={
            "codigo": T, "nome": T, "categoria": T, "unidade": T,
            "preco_venda": D, "custo": D, "ativo": B,
        },
        obrigatorios=("codigo", "nome"),
        conflito=("codigo",),
        apelidos={"preco": "preco_venda"},
    ),
    "vendas": Entidade(
        tabela="vendas",
        campos={
            "numero": T, "data_hora": DATA, "cliente_codigo": T, "vendedor_codigo": T,
            "canal": T, "valor_total": D, "desconto": D, "acrescimo": D, "status": cv.para_status,
        },
        obrigatorios=("numero", "data_hora", "valor_total"),
        conflito=("numero",),
        referencias={
            "cliente_codigo": Referencia("cliente_id", "clientes", "codigo", "cliente"),
            "vendedor_codigo": Referencia("vendedor_id", "vendedores", "codigo", "vendedor"),
        },
        apelidos={"cliente": "cliente_codigo", "vendedor": "vendedor_codigo", "data": "data_hora"},
    ),
    "itens_venda": Entidade(
        tabela="itens_venda",
        campos={
            "venda_numero": T, "produto_codigo": T, "quantidade": D,
            "preco_unitario": D, "desconto": D, "acrescimo": D,
        },
        obrigatorios=("venda_numero", "produto_codigo", "quantidade", "preco_unitario"),
        conflito=("venda_id", "produto_id"),
        referencias={
            "venda_numero": Referencia("venda_id", "vendas", "numero", "venda", feminino=True),
            "produto_codigo": Referencia("produto_id", "produtos", "codigo", "produto"),
        },
        apelidos={"venda": "venda_numero", "numero_venda": "venda_numero", "produto": "produto_codigo"},
        juntar=somar_itens,
    ),
    "estoque": Entidade(
        tabela="estoque",
        campos={"produto_codigo": T, "quantidade_atual": D, "estoque_minimo": D, "atualizado_em": DATA},
        obrigatorios=("produto_codigo", "quantidade_atual"),
        conflito=("produto_id",),
        referencias={"produto_codigo": Referencia("produto_id", "produtos", "codigo", "produto")},
        apelidos={"produto": "produto_codigo", "quantidade": "quantidade_atual"},
        carimbo="atualizado_em",
    ),
}

# Nomes de arquivo aceitos (sem extensão, normalizados) -> entidade.
ARQUIVOS_PADRAO = {nome: nome for nome in ENTIDADES} | {"itens": "itens_venda", "itens_vendas": "itens_venda"}
