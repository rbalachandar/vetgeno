"""
Report generator for synthesizing genomic analysis and literature search.

Creates comprehensive reports combining genomic findings with literature context.
"""

from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from jinja2 import Template

from vetgeno.genomic.analyzer import AnnotatedMutation, GenomicFindings
from vetgeno.search.pubmed import PubMedArticle
from vetgeno.search.sitesearch import SearchResult


@dataclass
class Report:
    """A generated analysis report"""
    report_id: str
    sample_id: str
    generated_at: datetime
    content: str  # Markdown content
    format: str = "markdown"  # markdown, html

    # Report sections
    summary: str = ""
    genomic_findings: str = ""
    literature_review: str = ""
    clinical_interpretation: str = ""
    recommendations: str = ""

    def save(self, output_path: str | Path) -> None:
        """Save report to file"""
        output_path = Path(output_path)

        if output_path.suffix == ".html" and self.format == "markdown":
            content = self._markdown_to_html(self.content)
        else:
            content = self.content

        output_path.write_text(content, encoding="utf-8")

    def _markdown_to_html(self, markdown: str) -> str:
        """Convert markdown to HTML (basic implementation)"""
        # For full markdown support, use markdown library
        try:
            import markdown
            return markdown.markdown(markdown, extensions=['tables', 'fenced_code'])
        except ImportError:
            # Fallback: simple conversion
            html = markdown
            html = html.replace("\n## ", "\n<h2>").replace("\n", "</h2>\n")
            return f"<html><body>{html}</body></html>"


class ReportGenerator:
    """
    Generate comprehensive reports from genomic analysis and literature search.

    Uses templates to create structured reports with proper citations.
    """

    # Markdown report template
    MARKDOWN_TEMPLATE = """# Veterinary Genomic Analysis Report

**Report ID**: {{ report_id }}
**Sample ID**: {{ sample_id }}
**Generated**: {{ generated_at }}
**Species**: {{ species|default('Unknown') }}

---

⚠️ **DISCLAIMER**: This report is for research and educational purposes only. It is not intended for clinical decision-making. All findings should be verified by a veterinary professional.

## Executive Summary

{{ summary }}

---

## Genomic Findings

### Analysis Overview

- **Total Variants Detected**: {{ total_variants }}
- **Somatic Mutations**: {{ somatic_mutations }}
- **Driver Mutations Identified**: {{ num_drivers }}

### Detected Mutations

{% for mutation in mutations %}
#### {{ mutation.gene or 'Unknown Gene' }} - {{ mutation.chromosome }}:{{ mutation.position }}

- **Variant**: {{ mutation.reference_allele }} → {{ mutation.alternate_allele }}
- **Type**: {{ mutation.variant_type.value }}
- **Impact**: {{ mutation.impact.value }}
- **Quality**: {{ mutation.quality|default('N/A') }}

{% if mutation.consequence %}
- **Predicted Consequence**: {{ mutation.consequence }}
{% endif %}

{% if mutation.amino_acid_change %}
- **Amino Acid Change**: {{ mutation.amino_acid_change }}
{% endif %}

{% endfor %}

### Mutated Genes

{% if cancer_genes %}
The following known cancer-associated genes were affected:
{% for gene in cancer_genes %}
- {{ gene }}
{% endfor %}
{% else %}
No mutations in known cancer genes were detected.
{% endif %}

---

## Literature Review

### Relevant Publications

{% for article in articles %}
#### {{ article.title }}

- **Authors**: {{ article.authors|join(', ') }}
- **Journal**: {{ article.journal }}
- **Year**: {{ article.publication_date }}
- **PMID**: [{{ article.pmid }}]({{ article.pubmed_url }})

{% if article.abstract %}
**Abstract**:
{{ article.abstract }}
{% endif %}

{% endfor %}

---

## Clinical Interpretation

{{ clinical_interpretation }}

---

## Therapeutic Opportunities

{% if targets %}
### Potential Therapeutic Targets

{% for target in targets %}
#### {{ target.gene }} ({{ target.mutation }})

- **Target Type**: {{ target.target_type }}
- **Suggested Agents**: {{ target.suggested_drugs|join(', ') }}
- **Evidence Level**: {{ target.evidence_level }}

{% if target.mechanism %}
- **Mechanism**: {{ target.mechanism }}
{% endif %}

{% endfor %}
{% else %}
No specific therapeutic targets identified from current mutation profile.
{% endif %}

---

## Recommendations

{{ recommendations }}

---

## Methods and Limitations

### Analysis Methods

- **Variant Calling**: Standard pipeline for tumor-normal comparison
- **Annotation**: Simplified gene mapping and impact prediction
- **Literature Search**: PubMed and veterinary oncology databases

### Limitations

1. **Annotation**: Gene annotation is simplified; clinical validation required
2. **Species-Specific Data**: Limited veterinary-specific databases
3. **Interpretation**: AI-generated interpretation requires expert review
4. **Coverage**: Not all genomic regions were analyzed

### Recommended Follow-Up

- Confirm variants with Sanger sequencing
- Consult with veterinary oncologist
- Review primary literature for context
- Consider breed-specific predispositions

---

## References

{% for article in articles %}
{{ loop.index }}. {{ article.citation }}

{% endfor %}

{% for site in site_searches %}
{{ loop.index + articles|length }}. Results from {{ site.source }}: {{ site.url }}

{% endfor %}

---

**Report generated by VetGeno v{{ version }}**
*For research use only - not for clinical diagnosis*
"""

    def __init__(self, llm_client=None):
        """
        Initialize report generator.

        Args:
            llm_client: Optional LLM client for synthesis
        """
        self.llm_client = llm_client
        self.template = Template(self.MARKDOWN_TEMPLATE)

    def generate_report(
        self,
        sample_id: str,
        genomic_findings: GenomicFindings,
        articles: Optional[List[PubMedArticle]] = None,
        site_results: Optional[List[SearchResult]] = None,
        clinical_interpretation: Optional[str] = None,
        species: str = "dog",
        targets: Optional[List[Any]] = None,
        recommendations: Optional[str] = None
    ) -> Report:
        """
        Generate comprehensive analysis report.

        Args:
            sample_id: Sample identifier
            genomic_findings: Genomic analysis results
            articles: Relevant PubMed articles
            site_results: Results from site searches
            clinical_interpretation: LLM-generated clinical interpretation
            species: Species name
            targets: Therapeutic targets identified
            recommendations: Clinical recommendations

        Returns:
            Report object with markdown content
        """
        # Generate report ID
        report_id = f"report_{sample_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # Generate sections
        summary = self._generate_summary(genomic_findings)
        interpretation = clinical_interpretation or self._generate_interpretation(genomic_findings)
        recs = recommendations or self._generate_recommendations(genomic_findings, articles)

        # Extract cancer genes
        cancer_genes = sorted(genomic_findings.cancer_genes_affected) if genomic_findings else []

        # Prepare site search URLs
        site_searches = []
        if site_results:
            for result in site_results[:5]:  # Limit to top 5
                site_searches.append({
                    "source": result.source,
                    "url": result.url
                })

        # Render template
        content = self.template.render(
            report_id=report_id,
            sample_id=sample_id,
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            species=species,
            summary=summary,
            total_variants=genomic_findings.total_variants if genomic_findings else 0,
            somatic_mutations=genomic_findings.somatic_mutations if genomic_findings else 0,
            num_drivers=len(genomic_findings.driver_mutations) if genomic_findings else 0,
            mutations=genomic_findings.driver_mutations if genomic_findings else [],
            cancer_genes=cancer_genes,
            articles=articles or [],
            site_searches=site_searches,
            clinical_interpretation=interpretation,
            targets=targets or [],
            recommendations=recs,
            version="0.1.0"
        )

        return Report(
            report_id=report_id,
            sample_id=sample_id,
            generated_at=datetime.now(),
            content=content,
            format="markdown",
            summary=summary,
            genomic_findings=content,
            literature_review="",
            clinical_interpretation=interpretation,
            recommendations=recs
        )

    def _generate_summary(self, findings: GenomicFindings) -> str:
        """Generate executive summary"""
        if not findings:
            return "No genomic findings available for summary."

        lines = [
            f"This analysis identified **{findings.somatic_mutations} somatic mutations**",
            f"in sample {findings.sample_id}, of which **{len(findings.driver_mutations)}**",
            "are classified as potential driver mutations."
        ]

        if findings.cancer_genes_affected:
            lines.extend([
                "",
                "Mutations were detected in the following cancer-associated genes:",
                ", ".join(sorted(findings.cancer_genes_affected)) + "."
            ])

        lines.extend([
            "",
            "**Clinical correlation is recommended** to determine the significance",
            "of these findings in the context of the patient's clinical presentation."
        ])

        return "\n".join(lines)

    def _generate_interpretation(self, findings: GenomicFindings) -> str:
        """Generate clinical interpretation (fallback without LLM)"""
        if not findings or not findings.driver_mutations:
            return "No driver mutations detected. Further analysis may be warranted."

        lines = ["### Key Findings\n"]

        for mut in findings.driver_mutations[:5]:
            gene = mut.gene or "Unknown gene"
            lines.append(f"- **{gene}**: {mut.reference_allele}{mut.position}{mut.alternate_allele}")
            lines.append(f"  - Impact: {mut.impact.value}")
            if mut.consequence:
                lines.append(f"  - Predicted: {mut.consequence}")
            lines.append("")

        lines.extend([
            "### Clinical Significance",
            "",
            "The identified mutations may have therapeutic implications.",
            "Consultation with a veterinary oncologist is recommended",
            "to discuss targeted therapy options and clinical trials."
        ])

        return "\n".join(lines)

    def _generate_recommendations(
        self,
        findings: GenomicFindings,
        articles: Optional[List[PubMedArticle]]
    ) -> str:
        """Generate clinical recommendations"""
        recommendations = [
            "### Follow-up Recommendations",
            "",
            "1. **Professional Review**: Have findings reviewed by a board-certified",
            "   veterinary oncologist.",
            "",
            "2. **Variant Confirmation**: Consider confirmatory testing (Sanger sequencing)",
            "   for clinically relevant variants.",
            ""
        ]

        if findings and findings.cancer_genes_affected:
            recommendations.extend([
                "3. **Targeted Therapy Evaluation**: Evaluate eligibility for targeted",
                "   therapies based on detected mutations.",
                ""
            ])

        if articles:
            recommendations.extend([
                "4. **Literature Review**: Review recent publications for emerging",
                f"   treatment options ({len(articles)} relevant articles identified).",
                ""
            ])

        recommendations.extend([
            "5. **Clinical Trials**: Consider enrollment in clinical trials",
            "   if available.",
            "",
            "### Additional Testing",
            "",
            "- Consider RNA-seq for expression validation",
            "- Assess tumor mutational burden (TMB)",
            "- Evaluate for additional copy number variations"
        ])

        return "\n".join(recommendations)

    def generate_html_report(self, report: Report) -> str:
        """
        Convert markdown report to HTML.

        Args:
            report: Report with markdown content

        Returns:
            HTML string
        """
        try:
            import markdown
            from jinja2 import Template

            html_template = Template("""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>VetGeno Analysis Report - {{ sample_id }}</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif; line-height: 1.6; max-width: 900px; margin: 0 auto; padding: 20px; }
        h1, h2, h3 { color: #2c3e50; }
        h1 { border-bottom: 2px solid #3498db; padding-bottom: 10px; }
        h2 { border-bottom: 1px solid #ecf0f1; padding-bottom: 5px; margin-top: 30px; }
        .disclaimer { background: #fff3cd; border-left: 4px solid #ffc107; padding: 15px; margin: 20px 0; }
        table { border-collapse: collapse; width: 100%; margin: 20px 0; }
        th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
        th { background-color: #3498db; color: white; }
        tr:nth-child(even) { background-color: #f2f2f2; }
        .mutation { background: #f8f9fa; padding: 10px; margin: 10px 0; border-radius: 5px; }
        .footer { margin-top: 40px; padding-top: 20px; border-top: 1px solid #ecf0f1; color: #7f8c8d; font-size: 0.9em; }
    </style>
</head>
<body>
{{ content }}
<div class="footer">
    <p>Generated by VetGeno - Veterinary Genomic Analysis Assistant</p>
    <p>For research use only - not for clinical diagnosis</p>
</div>
</body>
</html>""")

            md = markdown.Markdown(extensions=['tables', 'fenced_code', 'nl2br'])
            content_html = md.convert(report.content)

            return html_template.render(
                sample_id=report.sample_id,
                content=content_html
            )

        except ImportError:
            # Fallback if markdown not available
            return f"<html><body><pre>{report.content}</pre></body></html>"
