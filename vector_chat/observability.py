"""Logging, tracing, and Prometheus metrics configuration for the Flask service."""
import json
import logging
import os
import sys
import threading
import time
from datetime import datetime, timezone

from flask import Flask, Response, g, request
from opentelemetry import trace
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest


class JsonLogFormatter(logging.Formatter):
    """Format application logs as JSON with OpenTelemetry trace correlation."""

    def format(self, record: logging.LogRecord) -> str:
        span_context = trace.get_current_span().get_span_context()
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "severity_text": record.levelname,
            "logger": record.name,
            "body": record.getMessage(),
            "service_name": os.getenv("OTEL_SERVICE_NAME", "vector-chat"),
            "trace_id": f"{span_context.trace_id:032x}" if span_context.is_valid else None,
            "span_id": f"{span_context.span_id:016x}" if span_context.is_valid else None,
        }
        for field in (
            "event", "error_type", "record_type", "prompt_length", "prompt_tokens",
            "completion_tokens", "total_tokens", "tool_turn", "record_count", "result_count",
            "document_count", "user_count", "doctor_count", "request_validation_rule_count",
            "process_rule_count", "response_formatting_rule_count", "section", "key_count", "namespace",
            "request_sha256", "response_sha256", "issue_types", "issue_count",
            "grounding_conflict_count", "retry_attempted", "request", "response", "grounding_conflicts",
        ):
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        if record.exc_info:
            payload["exception_type"] = record.exc_info[0].__name__
        return json.dumps(payload, ensure_ascii=False, default=str)


_logging_lock = threading.Lock()
_otel_lock = threading.Lock()
_otel_configured = False


def configure_logging(log_level: str = "INFO") -> None:
    """Configure JSON stdout logging without discarding host-provided handlers."""
    root_logger = logging.getLogger()
    level = getattr(logging, str(log_level).upper(), logging.INFO)
    with _logging_lock:
        root_logger.setLevel(level)
        if not any(getattr(handler, "_vector_chat_json", False) for handler in root_logger.handlers):
            handler = logging.StreamHandler(sys.stdout)
            handler.setFormatter(JsonLogFormatter())
            handler._vector_chat_json = True
            root_logger.addHandler(handler)


def _configure_otel() -> None:
    global _otel_configured
    with _otel_lock:
        if _otel_configured or os.getenv("OTEL_SDK_DISABLED", "false").lower() == "true":
            return

        from opentelemetry import _logs
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider

        resource = Resource.create({
            "service.name": os.getenv("OTEL_SERVICE_NAME", "vector-chat"),
        })
        tracer_provider = TracerProvider(resource=resource)
        endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").rstrip("/")
        traces_endpoint = os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
        logs_endpoint = os.getenv("OTEL_EXPORTER_OTLP_LOGS_ENDPOINT")
        if endpoint:
            traces_endpoint = traces_endpoint or f"{endpoint}/v1/traces"
            logs_endpoint = logs_endpoint or f"{endpoint}/v1/logs"

        if traces_endpoint or logs_endpoint:
            from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
            from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

        if traces_endpoint:
            tracer_provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=traces_endpoint))
            )

        if logs_endpoint:
            logger_provider = LoggerProvider(resource=resource)
            logger_provider.add_log_record_processor(
                BatchLogRecordProcessor(OTLPLogExporter(endpoint=logs_endpoint))
            )
            _logs.set_logger_provider(logger_provider)
            logging.getLogger().addHandler(
                LoggingHandler(level=logging.NOTSET, logger_provider=logger_provider)
            )

        trace.set_tracer_provider(tracer_provider)
        _otel_configured = True


def configure_observability(app: Flask) -> None:
    """Instrument Flask traces and expose low-cardinality request metrics."""
    metrics_path = os.getenv("PROMETHEUS_METRICS_PATH", "/metrics")
    if not metrics_path.startswith("/"):
        metrics_path = f"/{metrics_path}"

    _configure_otel()
    if os.getenv("OTEL_SDK_DISABLED", "false").lower() != "true":
        from opentelemetry.instrumentation.flask import FlaskInstrumentor

        FlaskInstrumentor().instrument_app(app, excluded_urls=metrics_path)

    registry = CollectorRegistry()
    requests_total = Counter(
        "vector_chat_http_requests_total",
        "Number of HTTP requests handled by vector_chat.",
        ("method", "route", "status"),
        registry=registry,
    )
    request_duration = Histogram(
        "vector_chat_http_request_duration_seconds",
        "HTTP request duration in seconds.",
        ("method", "route"),
        registry=registry,
    )
    app.extensions["prometheus_registry"] = registry

    @app.before_request
    def start_request_timer() -> None:
        g.prometheus_request_start = time.perf_counter()

    @app.after_request
    def record_request_metrics(response: Response) -> Response:
        if request.path != metrics_path:
            route = request.url_rule.rule if request.url_rule else "unmatched"
            labels = {"method": request.method, "route": route}
            duration = time.perf_counter() - getattr(g, "prometheus_request_start", time.perf_counter())
            requests_total.labels(status=str(response.status_code), **labels).inc()
            request_duration.labels(**labels).observe(duration)
        return response

    @app.get(metrics_path)
    def prometheus_metrics() -> Response:
        return Response(generate_latest(registry), content_type=CONTENT_TYPE_LATEST)