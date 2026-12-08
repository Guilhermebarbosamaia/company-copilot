"""Mock da API do Claude para testes: devolve respostas roteirizadas e grava as chamadas."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace


def texto(conteudo: str, entrada: int = 100, saida: int = 20, **cache):
    return _msg([SimpleNamespace(type="text", text=conteudo)], "end_turn", entrada, saida, **cache)


def usar(*chamadas: tuple[str, dict], comentario: str = "", pensamento: str = "",
         entrada: int = 100, saida: int = 20, **cache):
    blocos = [SimpleNamespace(type="thinking", thinking=pensamento, signature="assinatura-falsa")] if pensamento else []
    if comentario:
        blocos.append(SimpleNamespace(type="text", text=comentario))
    for i, (nome, args) in enumerate(chamadas):
        blocos.append(SimpleNamespace(type="tool_use", id=f"toolu_{nome}_{i}", name=nome, input=args))
    return _msg(blocos, "tool_use", entrada, saida, **cache)


def _msg(blocos, stop, entrada, saida, cache_escrita=None, cache_leitura=None):
    uso = SimpleNamespace(input_tokens=entrada, output_tokens=saida,
                          cache_creation_input_tokens=cache_escrita, cache_read_input_tokens=cache_leitura)
    return SimpleNamespace(content=blocos, stop_reason=stop, usage=uso)


@dataclass
class ClienteFalso:
    roteiro: list
    chamadas: list[dict] = field(default_factory=list)
    repetir_ultimo: bool = False

    @property
    def messages(self):
        return self

    def create(self, **kwargs):
        # guarda uma cópia: o agente continua acrescentando mensagens na mesma lista
        self.chamadas.append({**kwargs, "messages": list(kwargs["messages"])})
        if not self.roteiro:
            raise AssertionError("o agente chamou a API mais vezes que o roteiro previa")
        passo = self.roteiro[0] if (self.repetir_ultimo and len(self.roteiro) == 1) else self.roteiro.pop(0)
        if isinstance(passo, Exception):
            raise passo
        return passo


class ClienteQueFalha:
    @property
    def messages(self):
        return self

    def create(self, **kwargs):
        raise ConnectionError("sem rede")
