"""Junta as linhas de itens_venda que repetem o mesmo produto na mesma venda."""

from __future__ import annotations

from decimal import Decimal

from psycopg.types.json import Jsonb


def somar_itens(linhas: list[dict]) -> dict:
    """Soma quantidade, valor, desconto e acréscimo; o preço unitário vira a média ponderada.

    Mantém valor = quantidade × preço unitário − desconto + acréscimo igual à soma das linhas.
    Extras diferentes ficam juntos ('L1; L2').
    """
    if len(linhas) == 1:
        return linhas[0]
    quantidade = sum(item["quantidade"] for item in linhas)
    valor = sum(item["quantidade"] * item["preco_unitario"] for item in linhas)
    precos = {item["preco_unitario"] for item in linhas}
    if len(precos) == 1:
        preco = precos.pop()
    elif quantidade:
        preco = valor / quantidade
    elif valor == 0:
        preco = linhas[-1]["preco_unitario"]
    else:
        raise ValueError(f"linhas do mesmo produto na mesma venda: as quantidades se anulam, mas sobra o valor {valor}")

    somado = {**linhas[0], "quantidade": quantidade, "preco_unitario": preco}
    for campo in ("desconto", "acrescimo"):
        if any(campo in item for item in linhas):
            somado[campo] = sum(item.get(campo, Decimal(0)) for item in linhas)
    extras: dict[str, list[str]] = {}
    for item in linhas:
        for nome, texto in item["extras"].obj.items():
            if texto not in extras.setdefault(nome, []):
                extras[nome].append(texto)
    somado["extras"] = Jsonb({nome: "; ".join(textos) for nome, textos in extras.items()})
    return somado
