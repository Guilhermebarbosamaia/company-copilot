"""Relatório de uma importação: o que entrou, o que mudou e o que foi rejeitado."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Rejeicao:
    arquivo: str
    linha: int  # linha da planilha (1 = cabeçalho)
    motivo: str


@dataclass
class ResultadoArquivo:
    arquivo: str
    entidade: str
    inseridas: int = 0
    atualizadas: int = 0
    somadas: int = 0  # linhas que repetiam um item e foram somadas a ele
    rejeicoes: list[Rejeicao] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


@dataclass
class Relatorio:
    arquivos: list[ResultadoArquivo] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def inseridas(self) -> int:
        return sum(a.inseridas for a in self.arquivos)

    @property
    def atualizadas(self) -> int:
        return sum(a.atualizadas for a in self.arquivos)

    @property
    def rejeicoes(self) -> list[Rejeicao]:
        return [r for a in self.arquivos for r in a.rejeicoes]

    def da_entidade(self, entidade: str) -> ResultadoArquivo:
        return next(a for a in self.arquivos if a.entidade == entidade)

    def texto(self) -> str:
        # Avisos primeiro: o relatório é cortado ao ser gravado em sincronizacoes.
        linhas = [f"aviso: {aviso}" for aviso in self.avisos]
        for a in self.arquivos:
            linhas.append(
                f"{a.arquivo} ({a.entidade}): {a.inseridas} inseridas, "
                f"{a.atualizadas} atualizadas, {len(a.rejeicoes)} rejeitadas"
                + (f", {a.somadas} {'linha repetida somada' if a.somadas == 1 else 'linhas repetidas somadas'}"
                   if a.somadas else "")
            )
            for r in a.rejeicoes:
                linhas.append(f"  linha {r.linha}: {r.motivo}")
        linhas.append(
            f"Total: {self.inseridas} inseridas, {self.atualizadas} atualizadas, "
            f"{len(self.rejeicoes)} rejeitadas"
        )
        return "\n".join(linhas)
