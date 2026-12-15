"""Gera planilhas de uma loja fictícia para demonstração (vídeo, apresentação a clientes).

Uso:
    python -m conectores.demo --saida <pasta> [--ate AAAA-MM-DD] [--meses 6] [--semente 7]

Dados inventados, no formato que o conector de planilha importa sem rejeições. A mesma semente
e a mesma data final geram exatamente as mesmas planilhas. A data final padrão é hoje, para que
"este mês" e "mês passado" tenham dados no dia da gravação.

Padrões de propósito, para os gráficos e o dashboard terem o que mostrar: fim de semana mais forte,
crescimento ao longo dos meses, datas comerciais (Dia das Mães, Namorados, Black Friday, Natal),
produtos campeões e produtos parados, estoque zerado e abaixo do mínimo, cancelamentos com motivo,
pedidos pendentes nos últimos dias e três canais (loja, online, WhatsApp).
"""

from __future__ import annotations

import argparse
import random
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd

LOJA = "Loja Demonstração (dados fictícios)"

# codigo, nome, categoria, preço, popularidade (0 = produto parado), meses de alta (sazonal)
PRODUTOS = [
    ("CAM001", "Camiseta básica branca", "Camisetas", "49,90", 10, ()),
    ("CAM002", "Camiseta básica preta", "Camisetas", "49,90", 9, ()),
    ("CAM003", "Camiseta estampada", "Camisetas", "69,90", 6, ()),
    ("CAM004", "Camisa polo", "Camisetas", "99,90", 4, (5, 6, 12)),
    ("CAM005", "Regata", "Camisetas", "39,90", 3, (1, 2, 12)),
    ("CAL001", "Calça jeans reta", "Calças", "149,90", 7, ()),
    ("CAL002", "Calça jeans skinny", "Calças", "159,90", 5, ()),
    ("CAL003", "Calça de moletom", "Calças", "119,90", 3, (5, 6, 7, 8)),
    ("CAL004", "Calça social", "Calças", "189,90", 1, ()),
    ("BER001", "Bermuda jeans", "Bermudas", "89,90", 5, (1, 2, 10, 11, 12)),
    ("BER002", "Bermuda de sarja", "Bermudas", "99,90", 3, (1, 2, 11, 12)),
    ("VES001", "Vestido midi", "Vestidos", "179,90", 4, (5, 12)),
    ("VES002", "Vestido curto estampado", "Vestidos", "139,90", 4, (1, 2, 12)),
    ("VES003", "Vestido de festa", "Vestidos", "289,90", 1, (12,)),
    ("JAQ001", "Jaqueta jeans", "Agasalhos", "229,90", 2, (5, 6, 7)),
    ("JAQ002", "Moletom com capuz", "Agasalhos", "169,90", 3, (5, 6, 7, 8)),
    ("JAQ003", "Jaqueta corta-vento", "Agasalhos", "199,90", 0, ()),
    ("ACE001", "Boné aba curva", "Acessórios", "59,90", 5, ()),
    ("ACE002", "Cinto de couro", "Acessórios", "79,90", 3, (5, 8, 12)),
    ("ACE003", "Meia cano médio (3 pares)", "Acessórios", "29,90", 6, ()),
    ("ACE004", "Bolsa transversal", "Acessórios", "139,90", 2, (5, 12)),
    ("ACE005", "Óculos de sol", "Acessórios", "119,90", 2, (1, 2, 12)),
    ("ACE006", "Carteira masculina", "Acessórios", "89,90", 0, ()),
    ("CAL005", "Tênis casual", "Calçados", "249,90", 4, (5, 12)),
    ("CAL006", "Chinelo", "Calçados", "39,90", 4, (1, 2, 12)),
    ("CAL007", "Sandália feminina", "Calçados", "129,90", 2, (12,)),
    ("CAL008", "Bota de couro", "Calçados", "349,90", 0, ()),
    ("PIJ001", "Pijama longo", "Pijamas", "119,90", 1, (5, 6, 7)),
    ("PIJ002", "Pijama curto", "Pijamas", "89,90", 0, ()),
    ("INF001", "Conjunto infantil", "Infantil", "99,90", 2, (10, 12)),
]
# Produtos com estoque pensado para a demonstração (o resto fica folgado).
ESTOQUE_ZERADO = {"CAM002", "CAL001"}
ESTOQUE_BAIXO = {"CAM001", "ACE003", "BER001", "CAL005"}
INATIVOS = {"PIJ002"}

PRIMEIROS = ["Ana", "Bruno", "Carla", "Daniel", "Eduarda", "Felipe", "Gabriela", "Henrique", "Isabela",
             "João", "Larissa", "Marcos", "Natália", "Otávio", "Paula", "Rafael", "Sabrina", "Tiago",
             "Vanessa", "Wesley"]
SOBRENOMES = ["Almeida", "Barros", "Cardoso", "Dias", "Esteves", "Freitas", "Gomes", "Lopes", "Moraes",
              "Nogueira", "Pires", "Queiroz", "Rocha", "Teixeira", "Vieira"]
CIDADES = ["Palmas", "Palmas", "Palmas", "Araguaína", "Gurupi", "Porto Nacional", "Paraíso do Tocantins"]
VENDEDORES = [("VEN01", "Juliana Prado", 4), ("VEN02", "Roberto Lima", 3), ("VEN03", "Camila Rezende", 3),
              ("VEN04", "Diego Martins", 1)]
CANAIS = [("loja", 60), ("online", 25), ("whatsapp", 15)]
MOTIVOS = ["desistência", "desistência", "produto em falta", "pagamento recusado", "erro no pedido",
           "troca de tamanho", ""]
PESO_DIA_SEMANA = [0.7, 0.8, 0.9, 1.0, 1.3, 1.7, 0.5]  # segunda a domingo
VENDAS_POR_DIA = 6


@dataclass
class Planilhas:
    produtos: list[dict]
    clientes: list[dict]
    vendedores: list[dict]
    vendas: list[dict]
    itens_venda: list[dict]
    estoque: list[dict]


def _dinheiro(valor: Decimal) -> str:
    return f"{valor.quantize(Decimal('0.01'), ROUND_HALF_UP):.2f}".replace(".", ",")


def _decimal(texto: str) -> Decimal:
    return Decimal(texto.replace(",", "."))


def _primeiro_do_mes(dia: date, meses_atras: int) -> date:
    total = dia.year * 12 + dia.month - 1 - meses_atras
    return date(total // 12, total % 12 + 1, 1)


def _n_esimo_dia_da_semana(ano: int, mes: int, dia_semana: int, n: int) -> date:
    dia = date(ano, mes, 1)
    dia += timedelta(days=(dia_semana - dia.weekday()) % 7)
    return dia + timedelta(weeks=n - 1)


def fator_data_comercial(dia: date) -> float:
    if dia == _n_esimo_dia_da_semana(dia.year, 11, 4, 4):  # Black Friday: 4ª sexta de novembro
        return 3.5
    if _n_esimo_dia_da_semana(dia.year, 5, 6, 2) - timedelta(days=6) <= dia <= _n_esimo_dia_da_semana(dia.year, 5, 6, 2):
        return 2.0  # semana do Dia das Mães (2º domingo de maio)
    if dia.month == 6 and 8 <= dia.day <= 12:
        return 1.6  # Dia dos Namorados
    if dia.month == 12 and 15 <= dia.day <= 24:
        return 2.2  # Natal
    if dia.month == 12 and dia.day in (25, 31) or (dia.month == 1 and dia.day == 1):
        return 0.2  # feriados com a loja fechada ou quase
    return 1.0


def gerar(ate: date, meses: int = 6, semente: int = 7) -> Planilhas:
    if meses < 1:
        raise ValueError("meses precisa ser pelo menos 1")
    rnd = random.Random(semente)
    inicio = _primeiro_do_mes(ate, meses - 1)

    produtos = []
    for codigo, nome, categoria, preco, _, _ in PRODUTOS:
        custo = _decimal(preco) * Decimal(str(rnd.uniform(0.42, 0.58)))
        produtos.append({"codigo": codigo, "nome": nome, "categoria": categoria, "unidade": "UN",
                         "preco_venda": preco, "custo": _dinheiro(custo),
                         "ativo": "não" if codigo in INATIVOS else "sim"})

    nomes = rnd.sample([f"{p} {s}" for p in PRIMEIROS for s in SOBRENOMES], 60)  # sem nomes repetidos
    clientes = [{"codigo": f"CLI{i:03d}", "nome": nome, "cidade": rnd.choice(CIDADES)}
                for i, nome in enumerate(nomes, 1)]
    # poucos clientes fiéis compram muito; a maioria compra pouco
    peso_cliente = [1 / (i + 1) ** 0.8 for i in range(len(clientes))]

    vendedores = [{"codigo": c, "nome": n} for c, n, _ in VENDEDORES]
    precos = {p[0]: _decimal(p[3]) for p in PRODUTOS}

    vendas, itens = [], []
    numero = 50001
    total_dias = (ate - inicio).days + 1
    for d in range(total_dias):
        dia = inicio + timedelta(days=d)
        crescimento = 1.0 + 0.4 * d / max(total_dias - 1, 1)
        media = VENDAS_POR_DIA * PESO_DIA_SEMANA[dia.weekday()] * crescimento * fator_data_comercial(dia)
        quantidade_vendas = max(0, round(rnd.gauss(media, media ** 0.5)))
        pesos = [pop * (2.5 if dia.month in alta else 1) for _, _, _, _, pop, alta in PRODUTOS]
        for _ in range(quantidade_vendas):
            canal = rnd.choices([c for c, _ in CANAIS], [p for _, p in CANAIS])[0]
            hora = rnd.randint(9, 19) if canal == "loja" else rnd.randint(8, 22)
            data_hora = datetime(dia.year, dia.month, dia.day, hora, rnd.randint(0, 59))
            if canal == "online":
                vendedor = ""
            else:
                vendedor = rnd.choices([c for c, _, _ in VENDEDORES], [p for _, _, p in VENDEDORES])[0]
            # na loja, muita venda é de cliente sem cadastro
            com_cadastro = canal != "loja" or rnd.random() < 0.55
            cliente = rnd.choices(clientes, peso_cliente)[0]["codigo"] if com_cadastro else ""

            n_itens = rnd.choices([1, 2, 3, 4], [50, 30, 15, 5])[0]
            escolhidos = set()
            while len(escolhidos) < n_itens:
                escolhidos.add(rnd.choices([p[0] for p in PRODUTOS], pesos)[0])
            total = desconto_total = Decimal(0)
            for codigo in sorted(escolhidos):
                qtd = rnd.choices([1, 2, 3], [80, 15, 5])[0]
                bruto = precos[codigo] * qtd
                desconto = (bruto * Decimal("0.10")).quantize(Decimal("0.01")) if rnd.random() < 0.12 else Decimal(0)
                itens.append({"venda_numero": str(numero), "produto_codigo": codigo, "quantidade": str(qtd),
                              "preco_unitario": _dinheiro(precos[codigo]), "desconto": _dinheiro(desconto)})
                total += bruto - desconto
                desconto_total += desconto

            dias_para_o_fim = (ate - dia).days
            sorteio = rnd.random()
            if dias_para_o_fim <= 2 and canal != "loja" and sorteio < 0.35:
                status, motivo = "pendente", ""
            elif sorteio > 0.955:
                status, motivo = "cancelada", rnd.choice(MOTIVOS)
            else:
                status, motivo = "concluida", ""
            vendas.append({"numero": str(numero), "data_hora": data_hora.strftime("%d/%m/%Y %H:%M"),
                           "cliente": cliente, "vendedor": vendedor, "canal": canal,
                           "valor_total": _dinheiro(total), "desconto": _dinheiro(desconto_total),
                           "status": status, "motivo": motivo})
            numero += 1

    estoque = []
    for codigo, _, _, _, popularidade, _ in PRODUTOS:
        minimo = 4 + popularidade
        if codigo in ESTOQUE_ZERADO:
            atual = 0
        elif codigo in ESTOQUE_BAIXO:
            atual = rnd.randint(1, minimo - 1)
        elif popularidade == 0:
            atual = rnd.randint(18, 30)  # parado: dinheiro empatado no estoque
        else:
            atual = rnd.randint(minimo + 3, minimo * 3)
        estoque.append({"produto": codigo, "quantidade_atual": str(atual), "estoque_minimo": str(minimo),
                        "atualizado_em": ate.strftime("%d/%m/%Y")})

    return Planilhas(produtos, clientes, vendedores, vendas, itens, estoque)


def salvar(planilhas: Planilhas, pasta: Path) -> list[Path]:
    """Grava uma planilha por tipo de dado. Produtos em .xlsx, para mostrar que Excel também entra."""
    pasta.mkdir(parents=True, exist_ok=True)
    gravados = []
    for nome in ("vendedores", "clientes", "produtos", "vendas", "itens_venda", "estoque"):
        df = pd.DataFrame(getattr(planilhas, nome), dtype=str)
        if nome == "produtos":
            caminho = pasta / f"{nome}.xlsx"
            df.to_excel(caminho, index=False)
        else:
            caminho = pasta / f"{nome}.csv"
            df.to_csv(caminho, sep=";", index=False, encoding="utf-8-sig")
        gravados.append(caminho)
    return gravados


def resumo(planilhas: Planilhas) -> str:
    por_mes: dict[str, Decimal] = {}
    for v in planilhas.vendas:
        if v["status"] == "concluida":
            mes = v["data_hora"][3:10]
            por_mes[mes] = por_mes.get(mes, Decimal(0)) + _decimal(v["valor_total"])
    linhas = [f"{LOJA}: {len(planilhas.produtos)} produtos, {len(planilhas.clientes)} clientes, "
              f"{len(planilhas.vendas)} vendas, {len(planilhas.itens_venda)} itens"]
    linhas += [f"  {mes}: R$ {_dinheiro(valor)}" for mes, valor in por_mes.items()]
    return "\n".join(linhas)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m conectores.demo", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--saida", type=Path, required=True, help="pasta onde gravar as planilhas")
    parser.add_argument("--ate", type=date.fromisoformat, default=date.today(), help="último dia (AAAA-MM-DD)")
    parser.add_argument("--meses", type=int, default=6)
    parser.add_argument("--semente", type=int, default=7)
    args = parser.parse_args(argv)
    planilhas = gerar(args.ate, args.meses, args.semente)
    salvar(planilhas, args.saida)
    print(resumo(planilhas))
    print(f"Planilhas gravadas em {args.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
