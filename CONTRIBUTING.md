# Contributing to VetGeno

Thank you for your interest in contributing to VetGeno!

## Development Setup

```bash
# Clone the repository
git clone https://github.com/vetgeno/vetgeno.git
cd vetgeno

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install in development mode
pip install -e ".[dev]"

# Install pre-commit hooks (optional)
pre-commit install
```

## Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=vetgeno --cov-report=html

# Run specific test file
pytest tests/test_genomic.py
```

## Code Style

VetGeno uses:
- **Black** for code formatting (line length: 100)
- **Ruff** for linting
- **mypy** for type checking

```bash
# Format code
black src/ tests/

# Lint
ruff check src/ tests/

# Type check
mypy src/
```

## Project Structure

```
vetgeno/
├── src/vetgeno/
│   ├── cli.py           # Main CLI entry point
│   ├── config.py        # Configuration management
│   ├── genomic/         # Genomic analysis
│   ├── search/          # Literature search
│   ├── llm/             # LLM integration
│   └── report/          # Report generation
└── tests/
```

## Submitting Changes

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes
4. Add tests for new functionality
5. Run tests and ensure they pass
6. Commit with clear messages
7. Push to your fork
8. Create a pull request

## Important Notes

- All genomic analysis features must include disclaimers
- LLM-generated content must be marked as such
- Clinical claims must be backed by references
- API keys should never be hardcoded

## License

By contributing, you agree that your contributions will be licensed under the MIT License.
