"""Conversão de textos de planilha (formato brasileiro) para valores do banco."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from decimal import Decimal, InvalidOperation

FORMATOS_DATA = (
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)
VERDADEIRO = {"sim", "s", "true", "t", "1", "verdadeiro", "ativo", "x"}
FALSO = {"nao", "n", "false", "f", "0", "falso", "inativo"}
STATUS = {"concluida", "cancelada", "pendente"}


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def normalizar_nome(texto: str) -> str:
    """'Preço de Venda ' -> 'preco_de_venda' (para comparar nomes de colunas e arquivos)."""
    base = sem_acento(str(texto)).strip().lower()
    for ch in " -./":
        base = base.replace(ch, "_")
    while "__" in base:
        base = base.replace("__", "_")
    return base.strip("_")


class NumeroNativo(str):
    """Texto de uma célula numérica do Excel: o valor já é exato, sem milhar nem vírgula decimal."""


class FormatosConflitantes(ValueError):
    """A coluna mistura '1.234,00' e '1,234.56'. linha: a primeira que contradiz as anteriores."""

    def __init__(self, mensagem: str, linha: int):
        super().__init__(mensagem)
        self.linha = linha


BR, US = "BR", "US"
AMBIGUO = "ambiguo"
_SEPARADORES = {BR: (".", ","), US: (",", ".")}  # formato -> (milhar, decimal)
_INTEIRO = re.compile(r"[+-]?\d+")
_AMBIGUO = re.compile(r"[+-]?[1-9]\d{0,2}[.,]\d{3}")  # 1.234: milhar ou três casas decimais?


def _numero_valido(formato: str) -> re.Pattern:
    milhar, decimal = map(re.escape, _SEPARADORES[formato])
    inteiro = rf"([1-9]\d{{0,2}}({milhar}\d{{3}})+|\d+)"
    return re.compile(rf"[+-]?({inteiro}({decimal}\d*)?|{decimal}\d+)([eE][+-]?\d+)?")


_VALIDO = {formato: _numero_valido(formato) for formato in _SEPARADORES}


def _limpar_numero(texto: str) -> str:
    return "".join(texto.replace("R$", "").split())  # split() também tira o espaço não separável


def _indicio(texto: str) -> str | None:
    """BR, US ou AMBIGUO; None quando o valor não diz nada sobre o formato (inteiro ou inválido)."""
    if isinstance(texto, NumeroNativo):
        return None
    s = _limpar_numero(texto)
    if _INTEIRO.fullmatch(s):
        return None
    if _AMBIGUO.fullmatch(s):
        return AMBIGUO
    # Fora os ambíguos, um número com separador só é válido em um dos formatos.
    formatos = [f for f, valido in _VALIDO.items() if valido.fullmatch(s)]
    return formatos[0] if len(formatos) == 1 else None


def detectar_formato(coluna: str, valores: list[str], primeira_linha: int = 2) -> tuple[str, str | None]:
    """Decide se a coluna usa o formato brasileiro (1.234,56) ou o americano (1,234.56).

    Devolve (formato, aviso). O aviso existe quando só há valores ambíguos, como '1.234': assume o
    brasileiro. Levanta FormatosConflitantes se houver indícios dos dois formatos.
    """
    achados: dict[str, tuple[int, str]] = {}  # indício -> primeira (linha, texto)
    for linha, texto in enumerate(valores, start=primeira_linha):
        if indicio := _indicio(texto):
            achados.setdefault(indicio, (linha, texto))
    if BR in achados and US in achados:
        (linha1, texto1), (linha2, texto2) = sorted((achados[BR], achados[US]))
        raise FormatosConflitantes(
            f"coluna {coluna!r}: formatos numéricos conflitantes ({texto1!r} na linha {linha1} e "
            f"{texto2!r} na linha {linha2}); use um formato só. Nenhuma linha do arquivo foi importada",
            linha2,
        )
    if US in achados:
        return US, None
    if AMBIGUO in achados and BR not in achados:
        linha, texto = achados[AMBIGUO]
        lido = f"{para_decimal(texto, BR):f}".replace(".", ",")
        return BR, (f"coluna {coluna!r}: não dá para saber se o separador é de milhar ou decimal; assumi o "
                    f"formato brasileiro ({texto!r} lido como {lido}, linha {linha})")
    return BR, None


def para_decimal(texto: str, formato: str | None = None) -> Decimal:
    """Aceita '49,90', '1.234,56', 'R$ 10,00', '49.90' e números vindos do Excel.

    formato: BR ou US, decidido pela coluna inteira (detectar_formato). Sem ele, vale o indício do
    próprio valor; na dúvida ('1.234'), o brasileiro.
    """
    if isinstance(texto, NumeroNativo):
        s = str(texto)
    else:
        s = _limpar_numero(texto)
        formato = formato or (US if _indicio(texto) == US else BR)
        if not _VALIDO[formato].fullmatch(s):
            raise ValueError(f"número inválido: {texto!r}")
        milhar, decimal = _SEPARADORES[formato]
        s = s.replace(milhar, "").replace(decimal, ".")
    try:
        valor = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"número inválido: {texto!r}") from None
    if not valor.is_finite():
        raise ValueError(f"número inválido: {texto!r}")
    return valor


def para_data(texto: str) -> datetime:
    """Aceita dd/mm/aaaa (com ou sem hora) e o formato ISO que o Excel gera."""
    s = texto.strip()
    for formato in FORMATOS_DATA:
        try:
            return datetime.strptime(s, formato)
        except ValueError:
            continue
    raise ValueError(f"data inválida: {texto!r} (use dd/mm/aaaa)")


def para_booleano(texto: str) -> bool:
    s = sem_acento(texto).strip().lower()
    if s in VERDADEIRO:
        return True
    if s in FALSO:
        return False
    raise ValueError(f"valor sim/não inválido: {texto!r}")


def para_status(texto: str) -> str:
    s = sem_acento(texto).strip().lower()
    if s not in STATUS:
        raise ValueError(f"status inválido: {texto!r} (use concluída, cancelada ou pendente)")
    return s


def para_texto(texto: str) -> str:
    return texto.strip()
