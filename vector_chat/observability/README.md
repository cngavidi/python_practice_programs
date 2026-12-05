# Vector Chat observability (local development)

This stack collects application traces and logs with OpenTelemetry, scrapes HTTP metrics with Prometheus, and provisions Prometheus, Loki, and Tempo in Grafana. It is intended for local development; it is not a production-hardened deployment.

## Start the stack

From this directory, run `docker compose up -d`. Start the Flask service separately from `vector_chat` with `OTEL_SERVICE_NAME=vector-chat OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318 python app.py`. The application still requires its normal OpenAI and Pinecone configuration. Prometheus scrapes `host.docker.internal:5001/metrics`, matching the Flask app's default port.

Open Grafana at `http://localhost:3000` (default local credentials are `admin` / `admin`); set `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD` before starting the stack to change them. Prometheus is available at `http://localhost:9090`, Loki at `http://localhost:3100`, and Tempo at `http://localhost:3200`.

Set `OTEL_EXPORTER_OTLP_ENDPOINT` to the Collector's OTLP/HTTP base URL. Traces and standard-library logs are exported to `http://localhost:4318/v1/traces` and `/v1/logs`; request metrics are exposed directly at `/metrics`. `PROMETHEUS_METRICS_PATH` can change the scrape path.

## Data and privacy

- Application logs are JSON on stdout and include trace/span IDs when a request span is active. The OTLP log handler forwards them to Loki through the Collector.
- Metric labels are restricted to HTTP method, route template, and status code; request paths, user identities, and prompt content are not labels.
- Chat logs avoid usernames, prompt/response bodies, and exception messages. Do not add personal or request content to log fields, metric labels, or span attributes.
- The Compose ports bind to loopback and Loki authentication is disabled. Change credentials, network exposure, retention, storage, and access controls before using this beyond a local workstation.
- The default Grafana credentials are for local evaluation only. Persistent backend data is stored in named Docker volumes.

On Linux, if Docker cannot resolve `host.docker.internal`, replace the Prometheus scrape target with the host address reachable from the Compose network.