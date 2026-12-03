# Git MCP Server

Python implementation of a Git Model Context Protocol Server.

## Installation

```bash
pip install -r requirements.txt
```

## Run

```bash
python app/main.py
```

## Run Tests

```bash
pytest
```

## Format

```bash
black .
```

```Structure
Project Structure
```
git-mcp/
│
├── app/
│   ├── main.py
│   ├── tools/
│   ├── services/
│   ├── repository/
│   ├── models/
│   ├── validators/
│   ├── config/
│   │     settings.py
│   └── exceptions/
│
├── tests/
│
├── .env
├── .env.example
├── .gitignore
├── pyproject.toml
├── requirements.txt
├── pytest.ini
├── .pre-commit-config.yaml
├── Dockerfile
├── docker-compose.yml
├── Makefile
├── README.md
└── logging.yaml