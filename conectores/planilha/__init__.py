"""Conector de planilha: importa CSV e Excel (.xlsx) para o modelo padrão."""

from conectores.planilha.importador import importar
from conectores.planilha.relatorio import Relatorio

__all__ = ["importar", "Relatorio"]
