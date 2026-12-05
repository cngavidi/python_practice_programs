import json
import logging

from flask import Flask

from observability import JsonLogFormatter, configure_observability


def test_json_log_formatter_emits_trace_fields_and_only_safe_extras():
    record = logging.LogRecord(
        name="vector_chat.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Chat request processed",
        args=(),
        exc_info=None,
    )
    record.prompt_length = 12
    record.patient_name = "should-not-be-serialized"

    payload = json.loads(JsonLogFormatter().format(record))

    assert payload["body"] == "Chat request processed"
    assert payload["severity_text"] == "INFO"
    assert payload["prompt_length"] == 12
    assert payload["trace_id"] is None
    assert "patient_name" not in payload
    assert "should-not-be-serialized" not in json.dumps(payload)


def test_json_log_formatter_emits_redacted_response_review_metadata():
    record = logging.LogRecord(
        name="vector_chat.test",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="Response requires human review",
        args=(),
        exc_info=None,
    )
    record.event = "response_guardrail_review"
    record.request_sha256 = "request-hash"
    record.response_sha256 = "response-hash"
    record.issue_types = ["grounding_conflicts"]
    record.issue_count = 1
    record.grounding_conflict_count = 1
    record.retry_attempted = True

    payload = json.loads(JsonLogFormatter().format(record))

    assert payload["request_sha256"] == "request-hash"
    assert payload["response_sha256"] == "response-hash"
    assert payload["issue_types"] == ["grounding_conflicts"]
    assert "request" not in payload
    assert "response" not in payload


def test_prometheus_metrics_use_route_templates_not_path_parameters():
    app = Flask(__name__)
    configure_observability(app)

    @app.get("/patients/<patient_id>")
    def get_patient(patient_id):
        return {"status": "ok"}

    client = app.test_client()
    assert client.get("/patients/phi-user-123").status_code == 200

    metrics = client.get("/metrics").get_data(as_text=True)

    assert 'route="/patients/<patient_id>"' in metrics
    assert 'status="200"' in metrics
    assert "phi-user-123" not in metrics
    assert 'route="/metrics"' not in metrics