"""Traces OpenTelemetry do agente, com atributos OpenInference (formato que o Arize Phoenix entende).

O código sempre emite spans; para onde vão é configuração (OTEL_EXPORTER):
  none (padrão) -> não exporta nada; console -> imprime no terminal;
  otlp          -> envia para OTEL_EXPORTER_OTLP_ENDPOINT (ex.: Phoenix em http://phoenix:6006/v1/traces).
"""

from __future__ import annotations

import json
import os

from opentelemetry import trace

NOME = "company-copilot.agente"
_configurado = False

# Atributos OpenInference
TIPO = "openinference.span.kind"
ENTRADA = "input.value"
SAIDA = "output.value"


def configurar() -> None:
    """Liga a exportação conforme OTEL_EXPORTER. Chamar uma vez, na subida do serviço."""
    global _configurado
    destino = (os.environ.get("OTEL_EXPORTER") or "none").strip().lower()
    if _configurado or destino == "none":
        return
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter, SimpleSpanProcessor

    provedor = TracerProvider(resource=Resource.create({"service.name": "company-copilot-agente"}))
    if destino == "console":
        provedor.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    elif destino == "otlp":
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        provedor.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
            endpoint=os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "http://phoenix:6006/v1/traces")
        )))
    else:
        raise RuntimeError(f"OTEL_EXPORTER inválido: {destino!r} (use none, console ou otlp)")
    trace.set_tracer_provider(provedor)
    _configurado = True


def tracer() -> trace.Tracer:
    return trace.get_tracer(NOME)


def json_curto(valor, limite: int = 4000) -> str:
    texto = json.dumps(valor, ensure_ascii=False, default=str)
    return texto if len(texto) <= limite else texto[:limite] + "…"
