"""Gera planilhas de um supermercado de bairro fictício para demonstração.

Uso:
    python -m conectores.demo_supermercado --saida <pasta> [--ate AAAA-MM-DD] [--meses 14]
        [--cupons-por-dia 60] [--semente 11] [--banco supermercado_demo]

Com --banco, também cria esse banco (se não existir) no mesmo Postgres de DATABASE_URL, aplica as
migrations e importa as planilhas nele: um banco por cliente, sem misturar com outra demonstração.

Dados inventados, no formato que o conector de planilha importa sem rejeições; mesma semente e mesma
data final geram as mesmas planilhas. O padrão são 14 meses até hoje, para comparar com a mesma
semana do ano passado. Campos que o modelo padrão não tem vão em colunas extras, que o conector
grava em `extras` (o vocabulário para o agente está em clientes/supermercado-demo/prompt.md):

- produtos: fornecedor; custo_anterior e reajuste_em nos produtos cujo fornecedor reajustou o custo
  sem o preço de venda acompanhar (a margem caiu)
- vendas: caixa (01 a 06, ou "delivery"); o operador de caixa é o vendedor; motivo do cancelamento
- estoque: validade e lote do lote mais antigo na prateleira (só perecíveis)

Padrões de propósito, para a demonstração ter o que mostrar: produtos que acabam nesta semana e
zerados (ruptura), produtos parados há mais de 60 dias, perecíveis vencendo nos próximos dias,
campeões de venda com margem baixa, custos reajustados, setores (açougue, padaria, hortifruti...),
caixas e operadores por turno, sábado forte, picos de almoço e fim de tarde, cerveja e carne em alta
no verão e nos fins de semana, panetone e chester no Natal, e crescimento de um ano para o outro.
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

from conectores.demo import _primeiro_do_mes

LOJA = "Supermercado Bom Preço (dados fictícios)"

VERAO = {12: 1.5, 1: 1.6, 2: 1.5, 11: 1.2, 6: 0.75, 7: 0.75}
NATAL = {11: 1.5, 12: 8.0}
NATAL_SO = {12: 1.0}  # só se vende em dezembro
FRIO = {5: 1.4, 6: 1.8, 7: 1.8, 8: 1.3, 12: 0.6, 1: 0.6}


@dataclass(frozen=True)
class Produto:
    codigo: str
    nome: str
    setor: str
    unidade: str  # UN ou KG
    preco: str
    margem: float  # margem bruta sobre o preço (0,08 = 8%)
    popularidade: float  # chance relativa de aparecer num cupom
    quantidade: tuple[float, float]  # faixa por compra (KG: quilos)
    fornecedor: str
    sazonal: dict | None = None  # mês -> fator (NATAL_SO: zero fora dos meses listados)
    fim_de_semana: float = 1.0  # fator em sábado e domingo
    validade_dias: int = 0  # perecível: dias de prateleira


P = Produto
PRODUTOS = [
    # Açougue
    P("ACG001", "Picanha bovina", "Açougue", "KG", "79,90", 0.24, 2.0, (0.8, 1.6), "Frigorífico Boi Bom", VERAO, 2.2, 5),
    P("ACG002", "Alcatra bovina", "Açougue", "KG", "49,90", 0.18, 3.0, (0.6, 1.5), "Frigorífico Boi Bom", None, 1.6, 5),
    P("ACG003", "Carne moída patinho", "Açougue", "KG", "42,90", 0.20, 5.0, (0.5, 1.2), "Frigorífico Boi Bom", None, 1.2, 3),
    P("ACG004", "Coxa e sobrecoxa de frango", "Açougue", "KG", "16,90", 0.22, 6.0, (0.8, 2.0), "Avícola Serrana", None, 1.3, 4),
    P("ACG005", "Linguiça toscana", "Açougue", "KG", "24,90", 0.30, 3.5, (0.5, 1.2), "Frigorífico Boi Bom", VERAO, 2.4, 8),
    P("ACG006", "Costela bovina", "Açougue", "KG", "32,90", 0.26, 1.5, (1.0, 2.5), "Frigorífico Boi Bom", FRIO, 2.0, 5),
    # Padaria
    P("PAD001", "Pão francês", "Padaria", "KG", "15,90", 0.48, 14.0, (0.3, 1.0), "Produção própria", None, 1.2),  # do dia
    P("PAD002", "Pão de forma tradicional", "Padaria", "UN", "8,49", 0.27, 4.0, (1, 1), "Panificadora Trigo Bom", None, 1.0, 8),
    P("PAD003", "Bolo de fubá (fatia)", "Padaria", "UN", "6,90", 0.55, 2.0, (1, 3), "Produção própria", None, 1.3),
    P("PAD004", "Panetone 400g", "Padaria", "UN", "24,90", 0.34, 0.6, (1, 2), "Doces Natalinos", NATAL, 1.0, 90),
    P("PAD005", "Pão de queijo congelado 1kg", "Padaria", "UN", "21,90", 0.32, 1.5, (1, 1), "Mineirinho Alimentos", FRIO, 1.3, 120),
    # Hortifruti
    P("HRT001", "Banana prata", "Hortifruti", "KG", "6,99", 0.38, 8.0, (0.8, 2.0), "Ceasa Regional", None, 1.0, 5),
    P("HRT002", "Tomate", "Hortifruti", "KG", "8,99", 0.40, 7.0, (0.5, 1.5), "Ceasa Regional", None, 1.0, 5),
    P("HRT003", "Batata", "Hortifruti", "KG", "6,49", 0.36, 6.0, (1.0, 2.5), "Ceasa Regional", None, 1.0, 14),
    P("HRT004", "Cebola", "Hortifruti", "KG", "5,99", 0.37, 6.0, (0.5, 1.5), "Ceasa Regional", None, 1.0, 20),
    P("HRT005", "Alface crespa", "Hortifruti", "UN", "3,49", 0.45, 3.0, (1, 2), "Horta Vale Verde", None, 1.0, 3),
    P("HRT006", "Maçã gala", "Hortifruti", "KG", "11,90", 0.35, 3.0, (0.5, 1.5), "Ceasa Regional", None, 1.0, 15),
    P("HRT007", "Melancia", "Hortifruti", "KG", "3,49", 0.40, 1.5, (4.0, 9.0), "Ceasa Regional", VERAO, 1.4, 10),
    # Bebidas
    P("BEB001", "Cerveja Pilsen lata 350ml", "Bebidas", "UN", "3,99", 0.12, 9.0, (6, 15), "Distribuidora Gelada", VERAO, 2.0),
    P("BEB002", "Cerveja Pilsen pack 12 latas", "Bebidas", "UN", "45,90", 0.10, 2.5, (1, 2), "Distribuidora Gelada", VERAO, 2.3),
    P("BEB003", "Cerveja puro malte long neck", "Bebidas", "UN", "6,49", 0.18, 3.0, (4, 8), "Distribuidora Gelada", VERAO, 2.0),
    P("BEB004", "Refrigerante cola 2L", "Bebidas", "UN", "10,49", 0.16, 7.0, (1, 2), "Refrescos do Vale", VERAO, 1.6),
    P("BEB005", "Água mineral 1,5L", "Bebidas", "UN", "2,99", 0.35, 5.0, (1, 4), "Fonte Cristalina", VERAO, 1.0),
    P("BEB006", "Suco de uva integral 1L", "Bebidas", "UN", "14,90", 0.28, 1.5, (1, 2), "Vinícola Serra Alta", None, 1.0),
    P("BEB007", "Vinho tinto chileno 750ml", "Bebidas", "UN", "54,90", 0.38, 0.8, (1, 2), "Importadora Andes", NATAL, 1.2),
    # Mercearia
    P("MER001", "Arroz tipo 1 5kg", "Mercearia", "UN", "27,90", 0.10, 6.0, (1, 1), "Cerealista Grão de Ouro"),
    P("MER002", "Feijão carioca 1kg", "Mercearia", "UN", "8,79", 0.14, 6.0, (1, 2), "Cerealista Grão de Ouro"),
    P("MER003", "Óleo de soja 900ml", "Mercearia", "UN", "7,49", 0.07, 5.0, (1, 2), "Óleos Cerrado"),
    P("MER004", "Açúcar cristal 5kg", "Mercearia", "UN", "21,90", 0.09, 3.0, (1, 1), "Usina Doce Vida"),
    P("MER005", "Café torrado e moído 500g", "Mercearia", "UN", "19,90", 0.16, 6.0, (1, 2), "Café Serra Azul"),
    P("MER006", "Macarrão espaguete 500g", "Mercearia", "UN", "4,99", 0.22, 5.0, (1, 3), "Massas Bella"),
    P("MER007", "Molho de tomate 300g", "Mercearia", "UN", "2,99", 0.28, 4.0, (1, 4), "Conservas Rubi"),
    P("MER008", "Farinha de trigo 1kg", "Mercearia", "UN", "5,49", 0.18, 2.0, (1, 2), "Moinho Sul"),
    P("MER009", "Azeite extra virgem 500ml", "Mercearia", "UN", "39,90", 0.30, 1.0, (1, 1), "Importadora Andes"),
    P("MER010", "Chocolate ao leite 90g", "Mercearia", "UN", "6,49", 0.33, 3.0, (1, 3), "Doces Natalinos"),
    P("MER011", "Chester congelado (kg)", "Mercearia", "KG", "34,90", 0.25, 1.0, (2.5, 4.0), "Avícola Serrana", NATAL_SO, 1.0),
    P("MER012", "Carvão vegetal 5kg", "Mercearia", "UN", "24,90", 0.30, 1.5, (1, 1), "Carvoaria Brasa Viva", VERAO, 3.0),
    # Laticínios e frios
    P("LAT001", "Leite UHT integral 1L", "Laticínios", "UN", "4,79", 0.08, 12.0, (2, 12), "Laticínios Vale Verde", None, 1.0, 120),
    P("LAT002", "Iogurte natural 170g", "Laticínios", "UN", "3,29", 0.32, 4.0, (1, 4), "Laticínios Vale Verde", None, 1.0, 25),
    P("LAT003", "Queijo muçarela fatiado", "Laticínios", "KG", "49,90", 0.28, 4.0, (0.2, 0.6), "Laticínios Vale Verde", None, 1.2, 20),
    P("LAT004", "Manteiga com sal 200g", "Laticínios", "UN", "12,90", 0.22, 3.0, (1, 1), "Laticínios Vale Verde", None, 1.0, 60),
    P("LAT005", "Queijo minas frescal", "Laticínios", "KG", "39,90", 0.30, 2.0, (0.3, 0.7), "Laticínios Vale Verde", None, 1.0, 12),
    P("LAT006", "Presunto cozido fatiado", "Laticínios", "KG", "36,90", 0.30, 3.5, (0.2, 0.5), "Frios Bom Sabor", None, 1.1, 10),
    P("LAT007", "Ovos brancos (30 unidades)", "Laticínios", "UN", "21,90", 0.15, 4.0, (1, 1), "Granja São Bento", None, 1.0, 25),
    # Congelados
    P("CON001", "Pizza congelada muçarela", "Congelados", "UN", "18,90", 0.30, 2.0, (1, 2), "Mineirinho Alimentos", None, 1.8, 180),
    P("CON002", "Sorvete pote 2L", "Congelados", "UN", "26,90", 0.34, 1.5, (1, 1), "Gelato Tropical", {**VERAO, 12: 2.2, 1: 2.4}, 1.8, 300),
    P("CON003", "Lasanha congelada 600g", "Congelados", "UN", "19,90", 0.29, 1.5, (1, 2), "Massas Bella", None, 1.3, 180),
    # Limpeza
    P("LIM001", "Detergente líquido 500ml", "Limpeza", "UN", "2,79", 0.26, 5.0, (1, 3), "Química Brilho"),
    P("LIM002", "Sabão em pó 1,6kg", "Limpeza", "UN", "22,90", 0.24, 2.5, (1, 1), "Química Brilho"),
    P("LIM003", "Água sanitária 2L", "Limpeza", "UN", "6,49", 0.30, 3.0, (1, 2), "Química Brilho"),
    P("LIM004", "Desinfetante lavanda 2L", "Limpeza", "UN", "11,90", 0.36, 1.0, (1, 1), "Química Brilho"),
    P("LIM005", "Esponja multiuso (4 un.)", "Limpeza", "UN", "5,99", 0.40, 2.0, (1, 2), "Química Brilho"),
    # Higiene
    P("HIG001", "Papel higiênico folha dupla 12 rolos", "Higiene", "UN", "21,90", 0.18, 4.0, (1, 1), "Papéis Maciez"),
    P("HIG002", "Creme dental 90g", "Higiene", "UN", "4,99", 0.32, 3.0, (1, 3), "Higiene Total"),
    P("HIG003", "Sabonete em barra 85g", "Higiene", "UN", "2,49", 0.35, 3.5, (1, 6), "Higiene Total"),
    P("HIG004", "Shampoo 350ml", "Higiene", "UN", "16,90", 0.38, 1.5, (1, 1), "Higiene Total"),
    P("HIG005", "Fralda descartável G (pacote)", "Higiene", "UN", "54,90", 0.20, 0.8, (1, 1), "Higiene Total"),
    # Pet
    P("PET001", "Ração cão adulto 10kg", "Pet", "UN", "119,90", 0.22, 0.6, (1, 1), "Pet Nutri"),
    P("PET002", "Ração gato premium 3kg", "Pet", "UN", "89,90", 0.30, 0.3, (1, 1), "Pet Nutri"),
]

# Ruptura: dias de estoque que sobram no ritmo das últimas 4 semanas (o resto fica com 12 a 35 dias).
ACABANDO = {"LAT001": 2.5, "MER001": 4.0, "BEB001": 3.0, "MER005": 5.0, "HIG001": 6.0}
ZERADOS = {"MER003", "LAT007"}
# Pararam de vender (mudança de gosto, preço alto): última venda há tantos dias; estoque alto parado.
PARADOS = {"MER009": 75, "BEB007": 40, "PET002": 95, "LIM004": 110}
# Perecíveis com o lote mais antigo vencendo (dias a partir da data final; negativo = já venceu).
VENCENDO = {"LAT002": 2, "LAT006": 1, "PAD002": 3, "LAT005": 4, "ACG003": 1, "HRT005": 0, "LAT003": -1}
# Reajuste do fornecedor sem reajustar o preço: (custo antigo, dias atrás).
REAJUSTES = {"LAT001": ("3,99", 35), "MER005": ("13,90", 28), "ACG002": ("35,50", 50), "MER003": ("6,29", 20),
             "BEB001": ("3,15", 42)}
INATIVOS = {"PET002"}

# Operadores de caixa: (código, nome, turno, caixa habitual)
OPERADORES = [("OP01", "Marta Souza", "manhã", "01"), ("OP02", "Ricardo Alves", "manhã", "02"),
              ("OP03", "Fernanda Lima", "manhã", "03"), ("OP04", "Paulo Henrique", "manhã", "04"),
              ("OP05", "Juliana Costa", "tarde", "01"), ("OP06", "Anderson Silva", "tarde", "02"),
              ("OP07", "Bianca Rocha", "tarde", "03"), ("OP08", "Leandro Matos", "tarde", "05"),
              ("OP09", "Sônia Ribeiro", "delivery", "delivery")]
PRIMEIROS = ["Ana", "Antônio", "Beatriz", "Carlos", "Cláudia", "Eduardo", "Elaine", "Francisco", "Gabriel",
             "Helena", "Igor", "Joana", "José", "Kátia", "Luís", "Márcia", "Mateus", "Neide", "Pedro", "Rita",
             "Sérgio", "Tânia", "Vitor", "Zilda"]
SOBRENOMES = ["Andrade", "Batista", "Campos", "Duarte", "Fonseca", "Guimarães", "Macedo", "Medeiros",
              "Oliveira", "Pacheco", "Rezende", "Santana", "Siqueira", "Tavares"]
BAIRROS = ["Centro", "Centro", "Jardim América", "Vila Nova", "Santa Cruz", "Parque das Flores"]
MOTIVOS = ["cliente desistiu no caixa", "erro de registro", "cartão recusado", "item sem preço"]
PESO_DIA_SEMANA = [0.85, 0.8, 0.9, 0.95, 1.2, 1.5, 0.75]  # segunda a domingo
# Horários: pico no almoço e no fim da tarde (domingo só de manhã).
HORAS = list(range(7, 22))
PESO_HORA = [3, 5, 6, 7, 9, 8, 5, 4, 4, 5, 8, 10, 9, 6, 3]
INFLACAO_ANO = Decimal("0.06")  # preços sobem ao longo do período; o cadastro tem o preço de hoje
CRESCIMENTO_ANO = 0.07  # e o número de cupons também cresce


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


def _quantidade(valor: Decimal) -> str:
    return f"{valor.normalize():f}".replace(".", ",")


def fator_dia(dia: date) -> float:
    """Movimento do dia comparado a um dia comum (datas de festa e feriados)."""
    if (dia.month, dia.day) in ((12, 23), (12, 30)):
        return 1.7
    if (dia.month, dia.day) in ((12, 24), (12, 31)):
        return 2.0
    if (dia.month, dia.day) in ((12, 25), (1, 1)):
        return 0.25  # abre só de manhã
    if dia.month == 12 and dia.day >= 15:
        return 1.35
    return 1.0


def _fator_produto(p: Produto, dia: date) -> float:
    if p.sazonal is NATAL_SO:
        fator = 1.0 if dia.month == 12 and dia.day >= 10 else 0.0
    elif p.sazonal:
        fator = p.sazonal.get(dia.month, 1.0)
    else:
        fator = 1.0
    if p.codigo == "PAD004" and dia.month not in (11, 12):
        fator = 0.03  # panetone fora de época: quase nada
    if dia.weekday() >= 5:
        fator *= p.fim_de_semana
    return fator


def _preco_no_dia(p: Produto, dias_para_o_fim: int) -> Decimal:
    """Preço de tabela de hoje descontada a inflação (~6% ao ano): um ano atrás, tudo era mais barato."""
    fator = Decimal(1) - INFLACAO_ANO * Decimal(dias_para_o_fim) / 365
    return (_decimal(p.preco) * fator).quantize(Decimal("0.01"), ROUND_HALF_UP)


def gerar(ate: date, meses: int = 14, cupons_por_dia: int = 60, semente: int = 11) -> Planilhas:
    if meses < 1:
        raise ValueError("meses precisa ser pelo menos 1")
    if cupons_por_dia < 1:
        raise ValueError("cupons_por_dia precisa ser pelo menos 1")
    rnd = random.Random(semente)
    inicio = _primeiro_do_mes(ate, meses - 1)
    por_codigo = {p.codigo: p for p in PRODUTOS}

    produtos = []
    for p in PRODUTOS:
        preco = _decimal(p.preco)
        custo = preco * Decimal(str(1 - p.margem))
        linha = {"codigo": p.codigo, "nome": p.nome, "categoria": p.setor, "unidade": p.unidade,
                 "preco_venda": p.preco, "custo": _dinheiro(custo),
                 "ativo": "não" if p.codigo in INATIVOS else "sim", "fornecedor": p.fornecedor,
                 "custo_anterior": "", "reajuste_em": ""}
        if p.codigo in REAJUSTES:
            antigo, dias = REAJUSTES[p.codigo]
            # o custo atual já é o reajustado; o anterior dava a margem de antes
            linha["custo_anterior"] = f"{_decimal(antigo):.2f}"
            linha["reajuste_em"] = (ate - timedelta(days=dias)).isoformat()
        produtos.append(linha)

    nomes = rnd.sample([f"{a} {b}" for a in PRIMEIROS for b in SOBRENOMES], 150)
    clientes = [{"codigo": f"CLB{i:04d}", "nome": nome, "cidade": "Palmas", "bairro": rnd.choice(BAIRROS)}
                for i, nome in enumerate(nomes, 1)]
    peso_cliente = [1 / (i + 1) ** 0.7 for i in range(len(clientes))]
    vendedores = [{"codigo": c, "nome": n, "turno": t} for c, n, t, _ in OPERADORES]
    por_turno = {t: [o for o in OPERADORES if o[2] == t] for t in ("manhã", "tarde", "delivery")}

    vendas, itens = [], []
    vendido: dict[str, list[Decimal]] = {p.codigo: [] for p in PRODUTOS}  # quantidade nos últimos 28 dias
    numero = 1_000_001
    total_dias = (ate - inicio).days + 1
    for d in range(total_dias):
        dia = inicio + timedelta(days=d)
        dias_para_o_fim = (ate - dia).days
        crescimento = 1.0 + CRESCIMENTO_ANO * d / 365
        media = cupons_por_dia * PESO_DIA_SEMANA[dia.weekday()] * crescimento * fator_dia(dia)
        quantidade_cupons = max(0, round(rnd.gauss(media, media ** 0.5)))
        pesos = []
        for p in PRODUTOS:
            parado_ha = PARADOS.get(p.codigo)
            ativo = parado_ha is None or dias_para_o_fim > parado_ha
            pesos.append(p.popularidade * _fator_produto(p, dia) if ativo else 0.0)
        codigos = [p.codigo for p in PRODUTOS]
        horas = HORAS[:7] if dia.weekday() == 6 or fator_dia(dia) < 0.5 else HORAS

        for _ in range(quantidade_cupons):
            delivery = rnd.random() < 0.06
            hora = rnd.choices(horas, PESO_HORA[:len(horas)])[0]
            data_hora = datetime(dia.year, dia.month, dia.day, hora, rnd.randint(0, 59))
            if delivery:
                operador = por_turno["delivery"][0]
                caixa = "delivery"
            else:
                turno = "manhã" if hora < 14 else "tarde"
                operador = rnd.choice(por_turno[turno])
                caixa = operador[3] if rnd.random() < 0.85 else rnd.choice(["01", "02", "03", "04", "05", "06"])
            identificado = delivery or rnd.random() < 0.22  # clube de vantagens
            cliente = rnd.choices(clientes, peso_cliente)[0]["codigo"] if identificado else ""

            n_itens = min(len(codigos), max(1, round(rnd.lognormvariate(1.6, 0.6))))
            escolhidos: set[str] = set()
            tentativas = 0
            while len(escolhidos) < n_itens and tentativas < 60:
                escolhidos.add(rnd.choices(codigos, pesos)[0])
                tentativas += 1
            total = desconto_total = Decimal(0)
            linhas = []
            for codigo in sorted(escolhidos):
                p = por_codigo[codigo]
                minimo, maximo = p.quantidade
                if p.unidade == "KG":
                    qtd = Decimal(str(round(rnd.uniform(minimo, maximo), 3)))
                else:
                    qtd = Decimal(rnd.randint(int(minimo), int(maximo)))
                preco = _preco_no_dia(p, dias_para_o_fim)
                bruto = (preco * qtd).quantize(Decimal("0.01"), ROUND_HALF_UP)
                promocao = cliente and rnd.random() < 0.05
                desconto = (bruto * Decimal("0.10")).quantize(Decimal("0.01"), ROUND_HALF_UP) if promocao else Decimal(0)
                linhas.append({"venda_numero": str(numero), "produto_codigo": codigo, "quantidade": _quantidade(qtd),
                               "preco_unitario": _dinheiro(preco), "desconto": _dinheiro(desconto)})
                total += bruto - desconto
                desconto_total += desconto
                if dias_para_o_fim < 28:
                    vendido[codigo].append(qtd)

            sorteio = rnd.random()
            if delivery and dias_para_o_fim == 0 and sorteio < 0.4:
                status, motivo = "pendente", ""
            elif sorteio > 0.985:
                status, motivo = "cancelada", rnd.choice(MOTIVOS)
            else:
                status, motivo = "concluida", ""
            if status == "cancelada" and dias_para_o_fim < 28:
                for linha in linhas:
                    vendido[linha["produto_codigo"]].pop()  # não saiu da loja
            itens.extend(linhas)
            vendas.append({"numero": str(numero), "data_hora": data_hora.strftime("%d/%m/%Y %H:%M"),
                           "cliente": cliente, "vendedor": operador[0], "canal": "delivery" if delivery else "loja",
                           "valor_total": _dinheiro(total), "desconto": _dinheiro(desconto_total),
                           "status": status, "caixa": caixa, "motivo": motivo})
            numero += 1

    estoque = []
    for p in PRODUTOS:
        por_dia = sum(vendido[p.codigo], Decimal(0)) / 28
        minimo = max(Decimal(3), (por_dia * 7).quantize(Decimal(1), ROUND_HALF_UP))  # uma semana de venda
        if p.codigo in ZERADOS:
            atual = Decimal(0)
        elif p.codigo in ACABANDO:
            atual = por_dia * Decimal(str(ACABANDO[p.codigo]))
        elif p.codigo in PARADOS:
            atual = Decimal(rnd.randint(14, 40))
            minimo = Decimal(4)
        elif p.codigo in VENCENDO:
            atual = por_dia * Decimal(str(rnd.uniform(9, 14)))  # mais do que vende até vencer
        else:
            atual = por_dia * Decimal(str(rnd.uniform(12, 35)))
        # duas casas: uma coluna só com valores como "7,077" é ambígua para o conector
        atual = atual.quantize(Decimal("0.01") if p.unidade == "KG" else Decimal(1), ROUND_HALF_UP)
        validade = lote = ""
        if p.validade_dias:
            # fora os escolhidos para vencer, o lote mais antigo ainda tem pelo menos 5 dias
            dias = VENCENDO.get(p.codigo, rnd.randint(max(5, p.validade_dias // 2), max(7, p.validade_dias)))
            validade = (ate + timedelta(days=dias)).isoformat()
            lote = f"L{rnd.randint(10000, 99999)}"
        estoque.append({"produto": p.codigo, "quantidade_atual": _quantidade(atual), "estoque_minimo": _quantidade(minimo),
                        "atualizado_em": ate.strftime("%d/%m/%Y"), "validade": validade, "lote": lote})

    return Planilhas(produtos, clientes, vendedores, vendas, itens, estoque)


def salvar(planilhas: Planilhas, pasta: Path) -> list[Path]:
    """Grava uma planilha por tipo de dado, em CSV com ponto e vírgula (como sai de muitos sistemas de PDV)."""
    pasta.mkdir(parents=True, exist_ok=True)
    gravados = []
    for nome in ("vendedores", "clientes", "produtos", "vendas", "itens_venda", "estoque"):
        caminho = pasta / f"{nome}.csv"
        pd.DataFrame(getattr(planilhas, nome), dtype=str).to_csv(caminho, sep=";", index=False, encoding="utf-8-sig")
        gravados.append(caminho)
    return gravados


def resumo(planilhas: Planilhas) -> str:
    por_mes: dict[str, Decimal] = {}
    for v in planilhas.vendas:
        if v["status"] == "concluida":
            mes = v["data_hora"][3:10]
            por_mes[mes] = por_mes.get(mes, Decimal(0)) + _decimal(v["valor_total"])
    linhas = [f"{LOJA}: {len(planilhas.produtos)} produtos, {len(planilhas.clientes)} clientes do clube, "
              f"{len(planilhas.vendas)} cupons, {len(planilhas.itens_venda)} itens"]
    linhas += [f"  {mes}: R$ {_dinheiro(valor)}" for mes, valor in por_mes.items()]
    return "\n".join(linhas)


def importar_em_banco(pasta: Path, banco: str, url_admin: str, fuso: str) -> str:
    """Cria o banco (se não existir) no Postgres de url_admin, aplica as migrations e importa a pasta."""
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    from conectores.planilha import importar
    from db.migrar import migrar

    with psycopg.connect(url_admin, autocommit=True) as conn:
        existe = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (banco,)).fetchone()
        if not existe:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(banco)))
    url_banco = make_conninfo(url_admin, dbname=banco)
    migrar(url_banco)
    with psycopg.connect(url_banco) as conn:
        conn.execute("SET ROLE copilot_conector")  # grava como o conector: insere e atualiza, nunca apaga
        relatorio = importar(conn, pasta, fuso=fuso)
    return relatorio.texto()


def main(argv: list[str] | None = None) -> int:
    import os

    parser = argparse.ArgumentParser(prog="python -m conectores.demo_supermercado", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--saida", type=Path, required=True, help="pasta onde gravar as planilhas")
    parser.add_argument("--ate", type=date.fromisoformat, default=date.today(), help="último dia (AAAA-MM-DD)")
    parser.add_argument("--meses", type=int, default=14)
    parser.add_argument("--cupons-por-dia", type=int, default=60, help="média de cupons num dia comum")
    parser.add_argument("--semente", type=int, default=11)
    parser.add_argument("--banco", help="cria este banco, aplica as migrations e importa (usa DATABASE_URL)")
    args = parser.parse_args(argv)

    planilhas = gerar(args.ate, args.meses, args.cupons_por_dia, args.semente)
    salvar(planilhas, args.saida)
    print(resumo(planilhas))
    print(f"Planilhas gravadas em {args.saida}")
    if args.banco:
        url = os.environ.get("DATABASE_URL")
        if not url:
            print("Defina DATABASE_URL (usuário que cria bancos) para usar --banco.", file=sys.stderr)
            return 1
        print(f"Importando no banco {args.banco}...")
        print(importar_em_banco(args.saida, args.banco, url, os.environ.get("FUSO_CLIENTE") or "America/Sao_Paulo"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
