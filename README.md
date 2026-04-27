# VetGeno - Veterinary Genomic Analysis Assistant

A Python CLI tool for veterinary professionals and researchers to analyze tumor DNA sequences, search veterinary literature, and generate comprehensive evidence-based reports using AI-powered agentic workflows.

## ⚠️ IMPORTANT DISCLAIMER

**This is a research support tool, not a diagnostic device.**

- All outputs are for research and educational purposes only
- Not for direct clinical decision-making
- Requires veterinary professional oversight
- Results should be verified by qualified professionals
- Always consult with a board-certified veterinary oncologist

## Features

- **🧬 Genomic Analysis**: Parse VCF files, detect mutations, compare tumor vs normal samples
- **🎯 VEP Integration**: Accurate gene annotation using Ensembl VEP API (FREE, no API key required)
- **🔍 Knowledge Search**: Search PubMed for relevant veterinary literature
- **🤖 AI Agent**: LangChain-powered agent that automatically orchestrates analysis workflows
- **📊 Report Generation**: Create comprehensive markdown/HTML reports with citations
- **🔄 Multi-Provider LLM Support**: OpenRouter, GLM, Anthropic, OpenAI

## Installation

### Requirements

- Python 3.10 or higher
- OpenRouter API key (free tier available)

### Install from source

```bash
# Clone the repository
git clone https://github.com/vetgeno/vetgeno.git
cd vetgeno

# Install in editable mode
pip install -e .
```

### Dependencies

VetGeno depends on:
- **Genomics**: BioPython, pysam (VCF/FASTA parsing)
- **Annotation**: httpx (for Ensembl VEP API - free, no key required)
- **AI/ML**: langchain, langchain-openai
- **LLM Providers**: openai, anthropic (for multi-provider support)
- **CLI**: click, rich (terminal UI)
- **Configuration**: pydantic, pyyaml

**Note**: VEP API is completely free and doesn't require any API key.

## Quick Start

### 1. Set up your API key

```bash
# Get a free API key from https://openrouter.ai/
export OPENROUTER_API_KEY='your-openrouter-key'
```

### 2. Run the AI agent

```bash
# Analyze a VCF file with full workflow
vetgeno agent "Analyze tests/fixtures/sample_data.vcf"

# Interactive mode
vetgeno agent -i

# Simple Q&A (no tools)
vetgeno agent --no-tools "What is KIT mutation in dogs?"
```

### 3. Use traditional CLI commands

```bash
# Analyze VCF file
vetgeno analyze tumor.vcf --species dog --min-quality 20

# Search literature
vetgeno search "KIT mutation mast cell tumor dog" --max-results 20

# Generate report
vetgeno report sample_data --output report.html
```

## AI Agent Mode

VetGeno's AI agent uses **LangChain** with OpenRouter to automatically orchestrate genomic analysis workflows:

### How It Works

```
User Request → Agent → Tool Selection → Execution → Synthesis
                    ↓
         1. parse_vcf      (Extract variants)
         2. detect_mutations (Find driver mutations)
         3. search_literature (Find relevant papers)
         4. generate_report  (Create comprehensive report)
```

### Example Workflow

```bash
vetgeno agent "Analyze tumor.vcf, find driver mutations, and search literature"
```

The agent will:
1. **Understand** your goal
2. **Select** appropriate tools automatically
3. **Execute** tools in the correct sequence
4. **Synthesize** results into a coherent response

### Available Tools

| Tool | Purpose | Auto-provided Data |
|------|---------|-------------------|
| `parse_vcf` | Parse VCF files to extract variants | → variants |
| `detect_mutations` | Identify driver mutations | ← variants from parse_vcf |
| `search_literature` | Search PubMed for research | → articles |
| `generate_report` | Create analysis reports | ← mutations, articles |

**State Management**: The agent automatically passes data between tools (e.g., variants from `parse_vcf` are automatically used by `detect_mutations`).

## LLM Configuration

### Default Provider: OpenRouter

VetGeno defaults to **OpenRouter** with the free **Nvidia Nemotron** model:

- **Cost**: Free tier available
- **Speed**: Fast response times
- **Quality**: Good for genomic analysis
- **No rate limiting**: Unlike some free tiers

### Switching Providers

Create `~/.vetgeno/config.yaml`:

```yaml
llm:
  provider: openrouter  # openrouter, glm, anthropic, openai
  model: nvidia/nemotron-3-super-120b-a12b:free
  api_key_env: OPENROUTER_API_KEY

search:
  pubmed:
    email: "your@email.com"  # Required by PubMed
    max_results: 20
```

### Environment Variables

```bash
# LLM Provider
export OPENROUTER_API_KEY="your-key"  # Default (free)
export ZHIPU_API_KEY="your-key"        # For GLM models
export ANTHROPIC_API_KEY="your-key"    # For Claude
export OPENAI_API_KEY="your-key"       # For GPT models

# Override defaults
export LLM_PROVIDER="anthropic"
export LLM_MODEL="claude-sonnet-4-20250514"

# PubMed Search (required)
export PUBMED_EMAIL="your@email.com"
```

### Provider Comparison

| Provider | Model | Speed | Cost | Best For |
|----------|-------|-------|------|----------|
| OpenRouter | Nemotron (free) | Fast | Free | General use |
| GLM | 4.7-Flash | Very Fast | Low | High volume |
| Anthropic | Claude Sonnet 4 | Medium | Medium | Complex analysis |
| OpenAI | GPT-4o | Medium | High | Best quality |

## Genomic Annotation with VEP

VetGeno uses **Ensembl VEP (Variant Effect Predictor)** API for accurate gene annotation:

### What VEP Provides

- **Gene Mapping**: Accurate gene symbols and coordinates from Ensembl
- **Variant Consequences**: Standardized terms (missense, stop_gained, frameshift, etc.)
- **Impact Levels**: HIGH, MODERATE, LOW, MODIFIER classifications
- **Clinical Data**: ClinVar significance when available
- **Prediction Scores**: PolyPhen and SIFT scores for missense variants
- **Protein Domains**: Affected protein domains and functional regions

### VEP API Details

- **Provider**: Ensembl (European Bioinformatics Institute)
- **Cost**: **Completely FREE** - no API key required
- **Rate Limits**: No strict limits for reasonable use
- **Species Supported**: Dog, Cat, Horse, Cow, Human, and more
- **Caching**: 24-hour local cache for faster repeated analyses

### How VEP Works

```python
# VEP automatically annotates variants when using detect_mutations
from vetgeno.genomic.analyzer import MutationAnalyzer

analyzer = MutationAnalyzer(use_vep=True, species="dog")
annotated = analyzer.annotate_mutations(variants)

# Each mutation includes VEP annotations:
for mutation in annotated:
    print(f"Gene: {mutation.gene}")
    print(f"Consequence: {mutation.consequence}")
    print(f"Impact: {mutation.vep_impact}")
    print(f"PolyPhen: {mutation.polyphen_score}")
    print(f"Clinical: {mutation.clinical_significance}")
```

### VEP vs Simplified Annotation

| Feature | Simplified | VEP API |
|---------|-----------|----------|
| Gene Mapping | Hardcoded ranges | Real Ensembl data |
| Consequences | 3 types | 20+ standardized terms |
| Impact Prediction | Basic | VEP + PolyPhen/SIFT |
| Clinical Data | None | ClinVar significance |
| Accuracy | Low (prototype) | High (production) |

## Traditional CLI Commands

### Analyze VCF Files

```bash
# Basic analysis
vetgeno analyze tumor.vcf

# With normal sample comparison
vetgeno analyze tumor.vcf --normal normal.vcf --species dog

# With quality filtering
vetgeno analyze tumor.vcf --min-quality 30

# With annotation
vetgeno analyze tumor.vcf --annotate
```

### Search Literature

```bash
# Search PubMed
vetgeno search "KIT mutation canine mast cell tumor"

# Limit results
vetgeno search "mast cell tumor" --max-results 10

# Filter by species
vetgeno search "BRAF mutation" --species dog
```

### Generate Reports

```bash
# Markdown report (default)
vetgeno report sample_data

# HTML report
vetgeno report sample_data --format html --output report.html

# With species context
vetgeno report sample_data --species cat
```

### Configuration

```bash
# Set PubMed email
vetgeno config --email your@email.com

# View current config
cat ~/.vetgeno/config.yaml
```

## Project Structure

```
vetgeno/
├── src/vetgeno/
│   ├── __init__.py
│   ├── cli.py                 # Main CLI entry point
│   ├── config.py              # Configuration management
│   ├── agent/                 # AI Agent (LangChain-based)
│   │   ├── langchain_agent.py # Main agent implementation
│   │   ├── tools.py           # Tool registry
│   │   ├── tool_functions.py  # Tool implementations
│   │   └── agent.py           # Legacy agent (deprecated)
│   ├── genomic/               # Genomic analysis
│   │   ├── parser.py          # VCF/FASTA parsing
│   │   ├── analyzer.py        # Mutation detection with VEP
│   │   ├── vep_annotator.py   # Ensembl VEP API integration
│   │   └── interpreter.py     # LLM interpretation
│   ├── search/                # Knowledge search
│   │   ├── pubmed.py          # PubMed API integration
│   │   └── sitesearch.py      # Site-specific search
│   ├── llm/                   # LLM integration
│   │   └── client.py          # Multi-provider client
│   └── report/                # Report generation
│       └── generator.py       # Markdown/HTML reports
├── tests/
│   ├── test_agent.py
│   ├── test_genomic.py
│   ├── test_search.py
│   └── fixtures/
│       └── sample_data.vcf    # Sample VCF for testing
├── pyproject.toml             # Package configuration
└── README.md
```

## Use Cases

1. **Cancer Research**: Identify therapeutic targets in canine/feline tumors
2. **Literature Review**: Find relevant veterinary oncology papers
3. **Mutation Analysis**: Compare tumor vs normal tissue samples
4. **Evidence Synthesis**: Combine genomic findings with literature
5. **Education**: Teach veterinary genomics concepts

## Example Output

```
VetGeno Agent - Session: session_20260427_184257
User Goal: Analyze tests/fixtures/sample_data.vcf

============================================================

--- Iteration 1 ---
THOUGHT: I will parse the VCF file to extract genetic variants
ACTION: parse_vcf
ACTION_INPUT: {'file_path': 'tests/fixtures/sample_data.vcf'}
Observation: Successfully parsed VCF file. Found 10 variants.

--- Iteration 2 ---
THOUGHT: I will analyze the variants to find driver mutations
ACTION: detect_mutations
Observation: Detected 8 driver mutations. Genes: KIT, TP53, BRAF.

--- Iteration 3 ---
THOUGHT: I will search for literature about KIT mutations
ACTION: search_literature
Observation: Found 5 relevant articles.

--- Iteration 4 ---
THOUGHT: I will generate a comprehensive report
ACTION: generate_report
Observation: Report generated: sample_data_report.markdown

✓ Final Answer generated

## Variant Analysis Summary
- **Total variants**: 10 SNVs
- **Driver mutations**: 8 (KIT, TP53, BRAF)
- **Literature**: 5 relevant articles found
- **Report**: sample_data_report.markdown

⚠️ DISCLAIMER: Research purposes only. Requires veterinary verification.
```

## Data Sources

- **PubMed**: National Library of Medicine biomedical literature
- ** Veterinary oncology databases**: Specialized cancer registries
- **Reference genomes**: CanFam3 (dog), FelCat9 (cat)

## Performance Considerations

### API Rate Limits

- **OpenRouter Free Tier**: No strict rate limits
- **GLM Free Tier**: ~1 request/4 second (auto-handled with retries)
- **Anthropic/OpenAI**: Standard rate limits apply

### Optimization Tips

1. **Use OpenRouter** for best free tier experience
2. **Batch analyses** when processing multiple samples
3. **Cache literature searches** for repeated queries
4. **Use local mode** for development testing

## Troubleshooting

### Common Issues

**Issue**: `Illegal header value b'Bearer '`
**Fix**: Set `OPENROUTER_API_KEY` environment variable

**Issue**: Rate limit errors with GLM
**Fix**: Switch to OpenRouter or wait 1-2 minutes

**Issue**: PubMed errors
**Fix**: Set `PUBMED_EMAIL` environment variable

### Debug Mode

```bash
# Enable verbose output
vetgeno agent "Analyze tumor.vcf" --verbose

# Check configuration
vetgeno config
```

## Contributing

Contributions welcome! Please see CONTRIBUTING.md for guidelines.

Areas of contribution:
- Additional species support (cat, horse, etc.)
- More literature sources
- Enhanced mutation annotation
- Report template improvements
- Performance optimizations

## License

MIT License - see LICENSE file for details.

## Citation

If you use VetGeno in your research, please cite:

```bibtex
@software{vetgeno2024,
  title={VetGeno: Veterinary Genomic Analysis Assistant},
  author={VetGeno Contributors},
  year={2024},
  url={https://github.com/vetgeno/vetgeno}
}
```

## Acknowledgments

Inspired by the case of Paul Conyngham and Rosie, demonstrating the power of AI-assisted genomic analysis in veterinary oncology.

Built with:
- **LangChain** for agentic AI workflows
- **BioPython** for genomic data processing
- **OpenRouter** for accessible LLM inference

## Support

- **GitHub Issues**: https://github.com/vetgeno/vetgeno/issues
- **Documentation**: https://github.com/vetgeno/vetgeno/wiki
- **Discussions**: https://github.com/vetgeno/vetgeno/discussions

---

**Note**: This project is under active development. Features and APIs may change.
