"""
VetGeno CLI - Veterinary Genomic Analysis Assistant

Main command-line interface for genomic analysis and literature search.
"""

import sys
import json
from pathlib import Path
from typing import Optional, List

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from vetgeno.config import get_settings, VetgenoConfig
from vetgeno.genomic.parser import GenomicParser, Variant
from vetgeno.genomic.analyzer import MutationAnalyzer, GenomicFindings
from vetgeno.genomic.interpreter import GenomicInterpreter
from vetgeno.search.pubmed import PubMedSearcher, create_pubmed_searcher
from vetgeno.search.sitesearch import SiteSearcher, create_site_searcher
from vetgeno.llm.client import create_llm_client
from vetgeno.report.generator import ReportGenerator


# Rich console for pretty output
console = Console()


def print_disclaimer():
    """Print disclaimer banner"""
    console.print(Panel.fit(
        "[bold yellow]⚠️  DISCLAIMER[/bold yellow]\n\n"
        "This tool is for [bold]research and educational purposes only[/bold].\n"
        "Not for clinical decision-making.\n"
        "Requires veterinary professional verification.",
        title="VetGeno",
        border_style="yellow"
    ))


@click.group()
@click.version_option(version="0.1.0", prog_name="vetgeno")
def main():
    """VetGeno - Veterinary Genomic Analysis Assistant

    A CLI tool for analyzing tumor DNA sequences and searching veterinary literature.

    Modes:
      - Traditional: Use specific commands (analyze, search, report)
      - Agentic: Use AI agent that intelligently decides what to do (vetgeno agent)
    """
    print_disclaimer()


@main.command()
@click.argument("vcf_file", type=click.Path(exists=True))
@click.option("--normal", type=click.Path(exists=True), help="Normal/tissue VCF for comparison")
@click.option("--species", default="dog", help="Species (dog, cat, etc.)")
@click.option("--reference", help="Reference genome build")
@click.option("--output", "-o", type=click.Path(), help="Output JSON file")
@click.option("--min-quality", type=float, default=20.0, help="Minimum quality score")
@click.option("--annotate", is_flag=True, help="Annotate variants")
def analyze(
    vcf_file: str,
    normal: Optional[str],
    species: str,
    reference: Optional[str],
    output: Optional[str],
    min_quality: float,
    annotate: bool
):
    """Analyze genomic variants in VCF file.

    Example: vetgeno analyze tumor.vcf --normal normal.vcf --species dog
    """
    console.print(f"[bold blue]Analyzing[/bold blue] {vcf_file}")

    settings = get_settings()

    with console.status("[bold green]Parsing VCF file...") as status:
        parser = GenomicParser()
        tumor_variants = parser.parse_vcf(vcf_file)
        console.print(f"  Found [cyan]{len(tumor_variants)}[/cyan] variants in tumor sample")

        normal_variants = []
        if normal:
            normal_variants = parser.parse_vcf(normal)
            console.print(f"  Found [cyan]{len(normal_variants)}[/cyan] variants in normal sample")

    with console.status("[bold green]Analyzing mutations..."):
        analyzer = MutationAnalyzer()

        # Find somatic mutations
        if normal_variants:
            somatic = analyzer.compare_tumor_vs_normal(tumor_variants, normal_variants)
            console.print(f"  Identified [cyan]{len(somatic)}[/cyan] somatic mutations")
            variants_to_analyze = somatic
        else:
            variants_to_analyze = tumor_variants

        # Annotate if requested
        if annotate:
            annotated = analyzer.annotate_mutations(variants_to_analyze)
            console.print(f"  Annotated [cyan]{len(annotated)}[/cyan] mutations")
        else:
            annotated = [analyzer.annotate_mutations([v])[0] for v in variants_to_analyze[:100]]

        # Filter driver mutations
        drivers = analyzer.filter_driver_mutations(annotated, min_quality=min_quality)
        console.print(f"  Found [cyan]{len(drivers)}[/cyan] potential driver mutations")

    # Create findings
    cancer_genes = list(set(m.gene for m in drivers if m.gene))
    findings = GenomicFindings(
        sample_id=Path(vcf_file).stem,
        total_variants=len(tumor_variants),
        somatic_mutations=len(variants_to_analyze),
        driver_mutations=drivers,
        mutated_genes=set(m.gene for m in drivers if m.gene),
        cancer_genes_affected=[g for g in cancer_genes],
        quality_metrics={"min_quality": min_quality}
    )

    # Display results
    console.print("\n[bold]Analysis Summary[/bold]")
    console.print(f"  Sample: {findings.sample_id}")
    console.print(f"  Total variants: {findings.total_variants}")
    console.print(f"  Somatic mutations: {findings.somatic_mutations}")
    console.print(f"  Driver mutations: {len(findings.driver_mutations)}")

    if drivers:
        console.print("\n[bold]Driver Mutations:[/bold]")
        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Gene", style="cyan")
        table.add_column("Variant", style="green")
        table.add_column("Impact", style="yellow")
        table.add_column("Quality", style="blue")

        for mut in drivers[:10]:  # Show top 10
            table.add_row(
                mut.gene or "Unknown",
                f"{mut.reference_allele}{mut.position}{mut.alternate_allele}",
                mut.impact.value,
                f"{mut.quality:.1f}" if mut.quality else "N/A"
            )

        console.print(table)

    # Save output
    if output:
        output_data = {
            "sample_id": findings.sample_id,
            "total_variants": findings.total_variants,
            "somatic_mutations": findings.somatic_mutations,
            "driver_mutations": [
                {
                    "gene": m.gene,
                    "chromosome": m.chromosome,
                    "position": m.position,
                    "ref": m.reference_allele,
                    "alt": m.alternate_allele,
                    "impact": m.impact.value,
                    "quality": m.quality
                }
                for m in findings.driver_mutations
            ]
        }

        output_path = Path(output)
        output_path.write_text(json.dumps(output_data, indent=2))
        console.print(f"\n[green]Results saved to[/green] {output}")


@main.command()
@click.argument("query")
@click.option("--max-results", type=int, default=10, help="Maximum results")
@click.option("--species", help="Filter by species (dog, cat, etc.)")
@click.option("--year", type=int, help="Filter by publication year")
@click.option("--site", help="Search specific site (dogdc, plos_vet, etc.)")
@click.option("--output", "-o", type=click.Path(), help="Output file")
@click.option("--format", type=click.Choice(["table", "markdown", "json"]), default="table")
def search(
    query: str,
    max_results: int,
    species: Optional[str],
    year: Optional[int],
    site: Optional[str],
    output: Optional[str],
    format: str
):
    """Search veterinary literature.

    Example: vetgeno search "KIT mutation mast cell tumor" --species dog
    """
    settings = get_settings()

    # Check PubMed email
    if not settings.search.pubmed.email:
        console.print("[yellow]Warning:[/yellow] PubMed email not configured. Set in config.yaml or use PUBMED_EMAIL env var.")
        console.print("  Using default: research@example.org")
        email = "research@example.org"
    else:
        email = settings.search.pubmed.email

    # PubMed search
    try:
        with console.status(f"[bold green]Searching PubMed for '{query}'..."):
            pubmed_searcher = create_pubmed_searcher(
                email=email,
                api_key=settings.search.pubmed.api_key,
                max_results=max_results
            )

            articles = pubmed_searcher.search(
                query=query,
                max_results=max_results,
                species=species,
                publication_year=year
            )

        console.print(f"\n[green]Found[/green] {len(articles)} articles in PubMed")

        if format == "table" and articles:
            table = Table(show_header=True, header_style="bold magenta")
            table.add_column("PMID", style="cyan")
            table.add_column("Title", style="white")
            table.add_column("Journal", style="green")
            table.add_column("Year", style="yellow")

            for article in articles[:max_results]:
                year = article.publication_date[:4] if article.publication_date else "N/A"
                table.add_row(
                    article.pmid,
                    article.title[:80] + "..." if len(article.title) > 80 else article.title,
                    article.journal or "Unknown",
                    year
                )

            console.print(table)

        elif format == "markdown" and articles:
            for article in articles:
                console.print(article.to_markdown())
                console.print("\n---\n")

        elif format == "json":
            data = [article.to_dict() for article in articles]
            console.print_json(json.dumps(data, indent=2))

    except Exception as e:
        console.print(f"[red]Error searching PubMed:[/red] {e}")
        articles = []

    # Site-specific search
    if site:
        try:
            with console.status(f"[bold green]Searching {site}..."):
                site_searcher = create_site_searcher()
                site_url = site_searcher.get_site_search_url(site, query)
                console.print(f"\n[green]Search URL:[/green] {site_url}")

                # Try to parse results
                results = site_searcher.search_site(site, query, max_results=max_results)

                if results:
                    console.print(f"\n[green]Found[/green] {len(results)} results from {site}")

                    for result in results[:5]:
                        console.print(f"  - {result.title}")
                        console.print(f"    {result.url}")
                else:
                    console.print(f"[yellow]Visit the URL above to view results[/yellow]")

        except Exception as e:
            console.print(f"[red]Error searching {site}:[/red] {e}")

    # Save output
    if output and articles:
        output_path = Path(output)

        if format == "json":
            output_path.write_text(json.dumps([a.to_dict() for a in articles], indent=2))
        else:
            # Save as markdown
            content = "# Search Results\n\n"
            for article in articles:
                content += article.to_markdown() + "\n\n---\n\n"
            output_path.write_text(content)

        console.print(f"\n[green]Results saved to[/green] {output}")


@main.command()
@click.argument("analysis_file", type=click.Path(exists=True))
@click.option("--search-query", help="Literature search query")
@click.option("--species", default="dog", help="Species for context")
@click.option("--output", "-o", type=click.Path(), help="Output report file")
@click.option("--format", type=click.Choice(["markdown", "html"]), default="markdown", help="Report format")
def report(
    analysis_file: str,
    search_query: Optional[str],
    species: str,
    output: Optional[str],
    format: str
):
    """Generate integrated report from analysis and literature.

    Example: vetgeno report analysis.json --search-query "KIT mutation dog" --output report.html
    """
    console.print(f"[bold blue]Generating report[/bold blue] from {analysis_file}")

    # Load analysis
    with open(analysis_file) as f:
        analysis_data = json.load(f)

    # Reconstruct findings
    from vetgeno.genomic.analyzer import AnnotatedMutation, Variant, VariantType, MutationImpact

    driver_mutations = []
    for m_data in analysis_data.get("driver_mutations", []):
        mut = AnnotatedMutation(
            chromosome=m_data.get("chromosome", ""),
            position=m_data.get("position", 0),
            reference_allele=m_data.get("ref", ""),
            alternate_allele=m_data.get("alt", ""),
            variant_type=VariantType.SNV,
            gene=m_data.get("gene"),
            impact=MutationImpact(m_data.get("impact", "unknown")),
            quality=m_data.get("quality")
        )
        driver_mutations.append(mut)

    findings = GenomicFindings(
        sample_id=analysis_data.get("sample_id", "unknown"),
        total_variants=analysis_data.get("total_variants", 0),
        somatic_mutations=analysis_data.get("somatic_mutations", 0),
        driver_mutations=driver_mutations,
        mutated_genes=set(m.gene for m in driver_mutations if m.gene),
        cancer_genes_affected=[m.gene for m in driver_mutations if m.gene],
        quality_metrics={}
    )

    console.print(f"  Loaded analysis: {findings.sample_id}")

    # Literature search
    articles = []
    if search_query:
        with console.status(f"[bold green]Searching literature..."):
            settings = get_settings()
            email = settings.search.pubmed.email or "research@example.org"

            try:
                pubmed_searcher = create_pubmed_searcher(email=email, max_results=10)
                articles = pubmed_searcher.search(search_query, species=species)
                console.print(f"  Found [cyan]{len(articles)}[/cyan] relevant articles")
            except Exception as e:
                console.print(f"  [yellow]Literature search failed:[/yellow] {e}")

    # Generate report
    with console.status("[bold green]Generating report..."):
        report_generator = ReportGenerator()
        report_obj = report_generator.generate_report(
            sample_id=findings.sample_id,
            genomic_findings=findings,
            articles=articles,
            species=species
        )

    # Determine output path
    if not output:
        output = f"{findings.sample_id}_report.{format}"

    # Save report
    if format == "html":
        html_content = report_generator.generate_html_report(report_obj)
        Path(output).write_text(html_content)
    else:
        report_obj.save(output)

    console.print(f"\n[green]✓ Report saved to[/green] {output}")


@main.command()
@click.option("--email", prompt="PubMed email", help="Email for PubMed API")
def config(email: str):
    """Initialize VetGeno configuration."""
    config_dir = Path.home() / ".vetgeno"
    config_dir.mkdir(exist_ok=True)

    config_file = config_dir / "config.yaml"

    settings = VetgenoConfig()
    settings.search.pubmed.email = email

    settings.to_yaml(config_file)

    console.print(f"[green]✓ Configuration saved to[/green] {config_file}")
    console.print("\nYou can now edit the configuration file to customize:")
    console.print("  - LLM provider and model")
    console.print("  - Reference genome paths")
    console.print("  - Site search configurations")


@main.command()
@click.argument("prompt", required=False)
@click.option("--interactive", "-i", is_flag=True, help="Interactive chat mode")
@click.option("--quiet", "-q", is_flag=True, help="Suppress step-by-step output")
@click.option("--no-tools", is_flag=True, help="Disable tool use (simple Q&A only)")
@click.option("--model", help="Override LLM model")
@click.option("--temperature", type=float, default=0.7, help="Sampling temperature")
def agent(
    prompt: Optional[str],
    interactive: bool,
    quiet: bool,
    no_tools: bool,
    model: Optional[str],
    temperature: float
):
    """AI-powered agent for genomic analysis and Q&A.

    The agent intelligently decides whether to use tools (parse VCF files,
    search literature, etc.) or provide direct answers based on your request.

    Examples:
        vetgeno agent "Analyze tumor.vcf and find relevant literature"
        vetgeno agent "What is KIT mutation in dogs?"
        vetgeno agent -i  # Interactive mode
        vetgeno agent --no-tools "Simple question without tools"
    """
    console.print("\n[bold cyan]VetGeno AI Agent[/bold cyan]")
    console.print("Powered by GLM-4.7-Flash")

    if no_tools:
        console.print("[dim]Mode: Simple Q&A (tools disabled)[/dim]\n")

        # Simple Q&A mode without tools
        from vetgeno.llm.client import create_llm_client

        llm_client = create_llm_client(model=model)

        if interactive or not prompt:
            console.print("[dim]Starting interactive mode. Type 'quit' or 'exit' to stop.\n")

            while True:
                try:
                    user_input = click.prompt("\n[You]", prompt_suffix=" ")

                    if user_input.lower() in ("quit", "exit", "q"):
                        console.print("\n[yellow]Ending session.[/yellow]")
                        break

                    if not user_input.strip():
                        continue

                    with console.status("[bold green]Thinking..."):
                        response = llm_client.query(
                            prompt=user_input,
                            system_prompt="You are a helpful veterinary genomics research assistant. Provide accurate, well-sourced information about veterinary oncology, genomics, and cancer biology."
                        )

                    console.print(f"\n[bold cyan]VetGeno:[/bold cyan] {response}")

                except KeyboardInterrupt:
                    console.print("\n\n[yellow]Interrupted. Type 'quit' to exit.[/yellow]")
                except EOFError:
                    console.print("\n[yellow]End of input. Exiting.[/yellow]")
                    break
                except Exception as e:
                    console.print(f"\n[red]Error: {e}[/red]")
                    console.print("[dim]You can continue or type 'quit' to exit.[/dim]")

            # Ensure client is closed even on exceptions
            try:
                llm_client.close()
            except Exception:
                pass

        else:
            # Single query
            console.print(f"[dim]Query: {prompt}[/dim]\n")

            try:
                response = llm_client.query(
                    prompt=prompt,
                    system_prompt="You are a helpful veterinary genomics research assistant."
                )
                console.print(f"\n[bold cyan]VetGeno:[/bold cyan]\n{response}")
            except KeyboardInterrupt:
                console.print("\n\n[yellow]Interrupted.[/yellow]")
            except Exception as e:
                console.print(f"\n[red]Error: {e}[/red]")

            llm_client.close()

    else:
        # Full agent mode with tools
        console.print("[dim]Mode: Agentic (tools enabled)[/dim]\n")
        console.print("[dim]Available tools: VCF parsing, mutation detection, literature search, report generation\n")

        from vetgeno.agent.langchain_agent import create_langchain_agent

        # Create agent
        agent_instance = create_langchain_agent(verbose=not quiet)

        if interactive or not prompt:
            # Interactive mode
            console.print("[dim]Starting interactive mode. Type 'quit' or 'exit' to stop.\n")

            while True:
                try:
                    user_input = click.prompt("\n[You]", prompt_suffix=" ")

                    if user_input.lower() in ("quit", "exit", "q"):
                        console.print("\n[yellow]Ending session.[/yellow]")
                        break

                    if not user_input.strip():
                        continue

                    # Run agent
                    response = agent_instance.run(user_input)

                    console.print(f"\n[bold cyan]VetGeno:[/bold cyan] {response}")

                except KeyboardInterrupt:
                    console.print("\n\n[yellow]Interrupted. Type 'quit' to exit.[/yellow]")
                except EOFError:
                    break

        else:
            # Single goal mode
            console.print(f"[dim]Goal: {prompt}[/dim]\n")

            try:
                response = agent_instance.run(prompt)
                console.print(f"\n[bold cyan]VetGeno:[/bold cyan]\n{response}")
            except KeyboardInterrupt:
                console.print("\n\n[yellow]Interrupted.[/yellow]")
            except Exception as e:
                console.print(f"\n[red]Error: {e}[/red]")


if __name__ == "__main__":
    main()
