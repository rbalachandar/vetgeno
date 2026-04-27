"""
Tool function implementations for VetGeno agent.

These functions are called by the agent to perform specific tasks.
"""

import json
from typing import List, Dict, Any, Optional
from pathlib import Path

from vetgeno.genomic.parser import GenomicParser
from vetgeno.genomic.analyzer import MutationAnalyzer, AnnotatedMutation
from vetgeno.search.pubmed import PubMedSearcher, create_pubmed_searcher
from vetgeno.search.sitesearch import SiteSearcher
from vetgeno.report.generator import ReportGenerator
from vetgeno.config import get_settings


def parse_vcf_file(file_path: str, sample_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Parse a VCF file and extract variant information.

    Args:
        file_path: Path to VCF file
        sample_id: Optional sample identifier

    Returns:
        Dictionary with parsed variant data
    """
    try:
        parser = GenomicParser()
        variants = parser.parse_vcf(file_path, sample_id=sample_id)

        # Convert variants to dictionaries for serialization
        variant_dicts = []
        for var in variants:
            variant_dicts.append({
                "chromosome": var.chromosome,
                "position": var.position,
                "reference": var.reference_allele,
                "alternate": var.alternate_allele,
                "type": var.variant_type.value,
                "quality": var.quality,
                "filter": var.filter_status,
                "info": var.info
            })

        return {
            "file_path": file_path,
            "sample_id": sample_id or Path(file_path).stem,
            "total_variants": len(variants),
            "variants": variant_dicts
        }

    except FileNotFoundError:
        return {
            "error": f"File not found: {file_path}",
            "total_variants": 0,
            "variants": []
        }
    except Exception as e:
        return {
            "error": str(e),
            "total_variants": 0,
            "variants": []
        }


def search_pubmed(
    query: str,
    max_results: int = 10,
    species: str = ""
) -> Dict[str, Any]:
    """
    Search PubMed for relevant literature.

    Args:
        query: Search query
        max_results: Maximum number of results
        species: Optional species filter

    Returns:
        Dictionary with search results
    """
    try:
        settings = get_settings()
        email = settings.search.pubmed.email or "research@example.org"

        searcher = create_pubmed_searcher(
            email=email,
            api_key=settings.search.pubmed.api_key,
            max_results=max_results
        )

        articles = searcher.search(
            query=query,
            max_results=max_results,
            species=species if species else None
        )

        # Convert articles to dictionaries
        article_dicts = []
        for article in articles:
            article_dicts.append({
                "pmid": article.pmid,
                "title": article.title,
                "authors": article.authors,
                "journal": article.journal,
                "year": article.publication_date[:4] if article.publication_date else None,
                "abstract": article.abstract,
                "url": article.pubmed_url
            })

        return {
            "query": query,
            "total_results": len(articles),
            "articles": article_dicts
        }

    except Exception as e:
        return {
            "error": str(e),
            "query": query,
            "total_results": 0,
            "articles": []
        }


def detect_mutations(
    variants: Optional[List[Dict[str, Any]]] = None,
    normal_variants: Optional[List[Dict[str, Any]]] = None,
    min_quality: float = 20.0
) -> Dict[str, Any]:
    """
    Analyze variants to detect driver mutations.

    Args:
        variants: List of variant dictionaries
        normal_variants: Optional normal sample variants
        min_quality: Minimum quality threshold

    Returns:
        Dictionary with detected mutations
    """
    try:
        # Reconstruct Variant objects from dictionaries
        from vetgeno.genomic.parser import Variant, VariantType

        def variant_from_dict(v: Dict[str, Any]) -> Variant:
            return Variant(
                chromosome=v.get("chromosome", ""),
                position=v.get("position", 0),
                reference_allele=v.get("reference", ""),
                alternate_allele=v.get("alternate", ""),
                variant_type=VariantType(v.get("type", "snv")),
                quality=v.get("quality"),
                filter_status=v.get("filter", "PASS"),
                info=v.get("info", {})
            )

        # Handle None variants (will be populated from state)
        if not variants:
            return {
                "error": "No variants provided. Please run parse_vcf first.",
                "total_variants": 0,
                "somatic_mutations": 0,
                "driver_mutations": 0,
                "cancer_genes_affected": [],
                "mutations": []
            }

        tumor_variants = [variant_from_dict(v) for v in variants]
        normal_list = [variant_from_dict(v) for v in (normal_variants or [])]

        # Analyze with VEP enabled by default
        analyzer = MutationAnalyzer(use_vep=True, species="dog")

        # Find somatic mutations if normal provided
        if normal_list:
            somatic = analyzer.compare_tumor_vs_normal(tumor_variants, normal_list)
        else:
            somatic = tumor_variants

        # Annotate (with VEP if available)
        annotated = analyzer.annotate_mutations(somatic)

        # Filter drivers
        drivers = analyzer.filter_driver_mutations(annotated, min_quality=min_quality)

        # Convert to dictionaries with VEP annotations
        driver_dicts = []
        for mut in drivers:
            mutation_dict = {
                "gene": mut.gene,
                "chromosome": mut.chromosome,
                "position": mut.position,
                "reference": mut.reference_allele,
                "alternate": mut.alternate_allele,
                "type": mut.variant_type.value,
                "impact": mut.impact.value,
                "consequence": mut.consequence,
                "quality": mut.quality,
                "is_driver": mut.is_driver_mutation,
                # VEP-specific fields
                "vep_annotation": mut.vep_annotation,
                "polyphen_score": mut.polyphen_score,
                "sift_score": mut.sift_score,
                "clinical_significance": mut.clinical_significance
            }
            driver_dicts.append(mutation_dict)

        # Clean up VEP annotator if it exists
        if hasattr(analyzer, 'close'):
            analyzer.close()

        cancer_genes = list(set(m.get("gene") for m in driver_dicts if m.get("gene")))

        return {
            "total_variants": len(variants),
            "somatic_mutations": len(somatic),
            "driver_mutations": len(drivers),
            "cancer_genes_affected": cancer_genes,
            "mutations": driver_dicts,
            "vep_enabled": True  # Indicate VEP was used
        }

    except Exception as e:
        return {
            "error": str(e),
            "total_variants": 0,
            "somatic_mutations": 0,
            "driver_mutations": 0,
            "cancer_genes_affected": [],
            "mutations": []
        }


def generate_report(
    sample_id: str,
    mutations: List[Dict[str, Any]],
    articles: Optional[List[Dict[str, Any]]] = None,
    output_path: str = "",
    format: str = "markdown",
    species: str = "dog"
) -> Dict[str, Any]:
    """
    Generate a comprehensive analysis report.

    Args:
        sample_id: Sample identifier
        mutations: List of detected mutations
        articles: Optional literature articles
        output_path: Path to save report
        format: Report format
        species: Species for context

    Returns:
        Dictionary with report information
    """
    try:
        # Convert dictionaries back to objects
        from vetgeno.genomic.analyzer import AnnotatedMutation, GenomicFindings, MutationImpact
        from vetgeno.genomic.parser import Variant, VariantType
        from vetgeno.search.pubmed import PubMedArticle

        # Reconstruct mutations (handle None)
        mutation_objs = []
        if mutations:
            for m in mutations:
                mut = AnnotatedMutation(
                    chromosome=m.get("chromosome", ""),
                    position=m.get("position", 0),
                    reference_allele=m.get("reference", ""),
                    alternate_allele=m.get("alternate", ""),
                    variant_type=VariantType(m.get("type", "snv")),
                    gene=m.get("gene"),
                    impact=MutationImpact(m.get("impact", "unknown")),
                    consequence=m.get("consequence"),
                    quality=m.get("quality")
                )
                mutation_objs.append(mut)

        # Create findings
        cancer_genes = list(set(m.gene for m in mutation_objs if m.gene))
        findings = GenomicFindings(
            sample_id=sample_id,
            total_variants=sum(1 for m in (mutations or []) if m.get("position")),
            somatic_mutations=len(mutation_objs),
            driver_mutations=mutation_objs,
            mutated_genes=set(cancer_genes),
            cancer_genes_affected=cancer_genes,
            quality_metrics={"min_quality": 20.0}
        )

        # Convert articles (handle None)
        article_objs = []
        if articles:
            for a in articles:
                art = PubMedArticle(
                    pmid=a.get("pmid", ""),
                    title=a.get("title", ""),
                    authors=a.get("authors", []),
                    journal=a.get("journal", ""),
                    publication_date=a.get("year", ""),
                    abstract=a.get("abstract")
                )
                article_objs.append(art)

        # Generate report
        generator = ReportGenerator()
        report = generator.generate_report(
            sample_id=sample_id,
            genomic_findings=findings,
            articles=article_objs,
            species=species
        )

        # Determine output path
        if not output_path:
            output_path = f"{sample_id}_report.{format}"

        # Save report
        if format == "html":
            html_content = generator.generate_html_report(report)
            Path(output_path).write_text(html_content)
        else:
            report.save(output_path)

        return {
            "success": True,
            "report_id": report.report_id,
            "output_path": output_path,
            "format": format,
            "summary": {
                "sample_id": sample_id,
                "driver_mutations": len(mutation_objs),
                "articles": len(article_objs)
            }
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "report_id": None,
            "output_path": output_path
        }
