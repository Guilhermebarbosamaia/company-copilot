"""Peças comuns às ferramentas: período, resultado padronizado e formatação."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

STATUS_VALIDOS = ("concluida",)
STATUS_COM_PENDENTES = ("concluida", "pendente")


@dataclass(frozen=True)
class Periodo:
    """Intervalo de datas inclusivo (inicio e fim entram), no fuso do cliente."""

    inicio: date
    fim: date

    def __post_init__(self):
        if self.inicio > self.fim:
            raise ValueError(f"período inválido: início {self.inicio} depois do fim {self.fim}")

    @classmethod
    def de(cls, inicio: date | str, fim: date | str) -> "Periodo":
        return cls(_data(inicio), _data(fim))

    @property
    def dias(self) -> int:
        return (self.fim - self.inicio).days + 1

    @property
    def meses_inteiros(self) -> int:
        """Quantos meses o período cobre se começa no dia 1 e termina no último dia de um mês; senão 0."""
        if self.inicio.day != 1 or (self.fim + timedelta(days=1)).day != 1:
            return 0
        return (self.fim.year - self.inicio.year) * 12 + self.fim.month - self.inicio.month + 1

    def anterior(self, hoje: date | None = None) -> "Periodo":
        """Período de comparação. A mesma regra do painel (painel/app/Servicos/Dashboard/Periodo.php),
        testada nos dois lados com fixtures/periodos.json:

        - mês em andamento (do dia 1 até hoje, mesmo que hoje seja o último dia do mês): os mesmos dias
          do mês anterior, até o último dia dele se for mais curto (01 a 31/03 → 01 a 28/02);
        - meses inteiros já fechados: os mesmos N meses antes (dezembro → novembro);
        - outro intervalo que começa no dia 1 e fica no mesmo mês: os mesmos dias do mês anterior;
        - qualquer outro: o mesmo número de dias imediatamente antes.

        Sem `hoje`, um período de meses inteiros é tratado como fechado.
        """
        fim = self.inicio - timedelta(days=1)
        no_mesmo_mes = self.inicio.day == 1 and _primeiro_dia(self.fim) == self.inicio
        em_andamento = no_mesmo_mes and self.fim == hoje
        if (meses := self.meses_inteiros) and not em_andamento:
            return Periodo(_primeiro_dia(fim, meses_atras=meses - 1), fim)
        if no_mesmo_mes:
            return Periodo(_primeiro_dia(fim), fim.replace(day=min(self.fim.day, fim.day)))
        return Periodo(fim - timedelta(days=self.dias - 1), fim)

    @property
    def limites(self) -> tuple[date, date]:
        """(início, fim exclusivo) para usar em data_hora >= %s AND data_hora < %s."""
        return self.inicio, self.fim + timedelta(days=1)

    def texto(self) -> str:
        return f"{self.inicio:%d/%m/%Y} a {self.fim:%d/%m/%Y}"


def _primeiro_dia(dia: date, meses_atras: int = 0) -> date:
    """Dia 1 do mês de `dia`, recuado `meses_atras` meses."""
    total = dia.year * 12 + dia.month - 1 - meses_atras
    return date(total // 12, total % 12 + 1, 1)


def _data(valor: date | str) -> date:
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = str(valor).strip()
    for formato in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    raise ValueError(f"data inválida: {valor!r} (use AAAA-MM-DD)")


def status_considerados(incluir_pendentes: bool) -> tuple[str, ...]:
    return STATUS_COM_PENDENTES if incluir_pendentes else STATUS_VALIDOS


@dataclass
class Resultado:
    """Formato único de resposta de toda ferramenta.

    dados: linhas do resultado; resumo: números principais; fonte: de onde veio;
    grafico: spec para o painel desenhar (tipo, eixos, dados); avisos: o que faltou.
    total: quantos itens existem de verdade, contados no SQL antes do LIMIT, quando dados é uma lista
    com limite (None nas outras ferramentas); truncado: dados traz só parte deles.
    """

    ferramenta: str
    dados: list[dict]
    fonte: dict
    resumo: dict = field(default_factory=dict)
    grafico: dict | None = None
    avisos: list[str] = field(default_factory=list)
    total: int | None = None

    @property
    def truncado(self) -> bool:
        return self.total is not None and self.total > len(self.dados)

    def para_json(self) -> dict:
        lista = {} if self.total is None else {"total": self.total, "truncado": self.truncado}
        return _json(
            {
                "ferramenta": self.ferramenta,
                "resumo": self.resumo,
                **lista,
                "dados": self.dados,
                "fonte": self.fonte,
                "grafico": self.grafico,
                "avisos": self.avisos,
            }
        )


def _json(valor):
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, dict):
        return {k: _json(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_json(v) for v in valor]
    return valor


def grafico(tipo: str, x: str, y: str, pontos: list[tuple], series: list[str] | None = None) -> dict:
    """Spec de gráfico. pontos: [(rótulo, valor)] ou [(rótulo, valor1, valor2...)] com séries."""
    series = series or [y]
    return {
        "tipo": tipo,
        "eixos": {"x": x, "y": y},
        "series": series,
        "dados": [
            {"rotulo": p[0], **{s: v for s, v in zip(series, p[1:])}} for p in pontos
        ],
    }


def variacao_percentual(atual: Decimal, anterior: Decimal) -> Decimal | None:
    if not anterior:
        return None
    return ((atual - anterior) / anterior * 100).quantize(Decimal("0.1"))
