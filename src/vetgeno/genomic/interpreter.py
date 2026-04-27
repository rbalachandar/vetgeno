"""
Genomic interpreter using LLM to provide clinical insights on mutations.

Uses AI to suggest therapeutic targets and interpret genomic findings.
"""

from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime
import json


@dataclass
class TherapeuticTarget:
    """A potential therapeutic target identified from mutations"""
    gene: str
    mutation: str
    target_type: str  # e.g., "kinase_inhibitor", "monoclonal_antibody"
    suggested_drugs: List[str]
    evidence_level: str  # "A" (strong), "B" (moderate), "C" (preclinical)
    mechanism: Optional[str] = None
    clinical_trials: List[str] = field(default_factory=list)

    def __str__(self) -> str:
        return f"{self.gene} ({self.mutation}) - {self.target_type}: {', '.join(self.suggested_drugs)}"


@dataclass
class Interpretation:
    """LLM-generated interpretation of genomic findings"""
    mutation: str
    clinical_significance: str
    biological_impact: str
    therapeutic_relevance: str
    literature_references: List[str] = field(default_factory=list)
    confidence: str = "low"  # low, medium, high


class GenomicInterpreter:
    """
    LLM-assisted interpretation of genomic findings.

    Uses AI models to provide clinical insights on detected mutations.
    """

    # System prompts for different interpretation tasks
    SYSTEM_PROMPT = """You are a veterinary genomic specialist and molecular oncologist.
Your task is to interpret genetic mutations found in tumor samples and provide:
1. Clinical significance of the mutation
2. Biological impact on cellular function
3. Therapeutic relevance and potential treatment options
4. Suggested literature references

Always include appropriate disclaimers that this is for research purposes only and
requires veterinary professional verification."""

    MUTATION_INTERPRETATION_PROMPT = """Please analyze the following genetic mutation found in a veterinary tumor sample:

Gene: {gene}
Mutation: {mutation}
Type: {variant_type}
Location: {chromosome}:{position}

Provide a structured interpretation including:
1. Clinical Significance: What does this mutation mean for the patient?
2. Biological Impact: How does this affect protein function?
3. Therapeutic Relevance: Are there targeted therapies available?
4. Literature: Suggest 2-3 key PubMed search terms or specific papers

Format your response as a structured report with clear sections."""

    THERAPEUTIC_TARGETS_PROMPT = """Based on the following mutations identified in a tumor sample, suggest potential therapeutic targets:

{mutations_summary}

For each potential target, identify:
1. Target gene and mutation
2. Type of targeted therapy (kinase inhibitor, monoclonal antibody, etc.)
3. Specific drugs (approved or investigational) that may be relevant
4. Evidence level (A=strong clinical evidence, B=moderate, C=preclinical)
5. Brief mechanism of action

Focus on actionable targets with available therapeutic options."""

    CLINICAL_SUMMARY_PROMPT = """Synthesize the following genomic findings into a clinical summary for veterinary professionals:

{findings_summary}

Include:
1. Overall mutation burden and key findings
2. Most clinically significant mutations
3. Therapeutic opportunities
4. Recommended additional testing
5. Important caveats and limitations

Keep the summary concise but comprehensive, suitable for inclusion in a clinical report."""

    def __init__(self, llm_client=None):
        """
        Initialize the genomic interpreter.

        Args:
            llm_client: LLM client for interpretation (from vetgeno.llm.client)
        """
        self.llm_client = llm_client

    def interpret_mutation(
        self,
        gene: str,
        mutation: str,
        variant_type: str,
        chromosome: str,
        position: int
    ) -> Interpretation:
        """
        Interpret a single mutation using LLM.

        Args:
            gene: Gene symbol
            mutation: Mutation description (e.g., "V600E")
            variant_type: Type of variant
            chromosome: Chromosome name
            position: Genomic position

        Returns:
            Interpretation object with LLM-generated insights
        """
        if not self.llm_client:
            return self._fallback_interpretation(gene, mutation)

        prompt = self.MUTATION_INTERPRETATION_PROMPT.format(
            gene=gene or "Unknown",
            mutation=mutation,
            variant_type=variant_type,
            chromosome=chromosome,
            position=position
        )

        try:
            response = self.llm_client.query_with_system(
                user_prompt=prompt,
                system_prompt=self.SYSTEM_PROMPT
            )

            # Parse response into sections
            sections = self._parse_interpretation(response)

            return Interpretation(
                mutation=f"{gene}:{mutation}",
                clinical_significance=sections.get("Clinical Significance", "Not provided"),
                biological_impact=sections.get("Biological Impact", "Not provided"),
                therapeutic_relevance=sections.get("Therapeutic Relevance", "Not provided"),
                literature_references=sections.get("Literature", "").split("\n") if sections.get("Literature") else [],
                confidence="medium"
            )

        except Exception as e:
            print(f"Warning: LLM interpretation failed: {e}")
            return self._fallback_interpretation(gene, mutation)

    def suggest_therapeutic_targets(
        self,
        mutations: List[str]
    ) -> List[TherapeuticTarget]:
        """
        Suggest therapeutic targets based on mutation profile.

        Args:
            mutations: List of mutation descriptions

        Returns:
            List of potential therapeutic targets
        """
        if not self.llm_client:
            return self._fallback_targets(mutations)

        mutations_summary = "\n".join(f"- {m}" for m in mutations)

        prompt = self.THERAPEUTIC_TARGETS_PROMPT.format(
            mutations_summary=mutations_summary
        )

        try:
            response = self.llm_client.query_with_system(
                user_prompt=prompt,
                system_prompt=self.SYSTEM_PROMPT
            )

            return self._parse_therapeutic_targets(response)

        except Exception as e:
            print(f"Warning: Target suggestion failed: {e}")
            return self._fallback_targets(mutations)

    def generate_clinical_summary(self, findings: "GenomicFindings") -> str:
        """
        Generate clinical summary of genomic findings.

        Args:
            findings: GenomicFindings object with analysis results

        Returns:
            Clinical summary text
        """
        if not self.llm_client:
            return self._fallback_summary(findings)

        findings_summary = findings.get_summary()

        prompt = self.CLINICAL_SUMMARY_PROMPT.format(
            findings_summary=findings_summary
        )

        try:
            response = self.llm_client.query_with_system(
                user_prompt=prompt,
                system_prompt=self.SYSTEM_PROMPT
            )

            return response

        except Exception as e:
            print(f"Warning: Summary generation failed: {e}")
            return self._fallback_summary(findings)

    def _parse_interpretation(self, response: str) -> Dict[str, str]:
        """Parse LLM response into structured sections"""
        sections = {}
        current_section = None
        current_content = []

        for line in response.split("\n"):
            line = line.strip()

            # Check for section headers
            if line and not line[0].isdigit() and ":" in line:
                # Save previous section
                if current_section:
                    sections[current_section] = "\n".join(current_content).strip()

                # Start new section
                current_section = line.replace(":", "").strip()
                current_content = []

            elif current_section:
                current_content.append(line)

        # Save last section
        if current_section:
            sections[current_section] = "\n".join(current_content).strip()

        return sections

    def _parse_therapeutic_targets(self, response: str) -> List[TherapeuticTarget]:
        """Parse LLM response into TherapeuticTarget objects"""
        targets = []

        # Simplified parsing - in production would use more robust parsing
        lines = response.split("\n")
        current_target = None

        for line in lines:
            line = line.strip()

            # Look for gene/mutation pattern
            if ":" in line and not line.startswith("-"):
                parts = line.split(":")
                if len(parts) >= 2:
                    gene = parts[0].strip()
                    mutation = parts[1].split()[0].strip()

                    if current_target:
                        targets.append(current_target)

                    current_target = TherapeuticTarget(
                        gene=gene,
                        mutation=mutation,
                        target_type="unknown",
                        suggested_drugs=[],
                        evidence_level="C"
                    )

        if current_target:
            targets.append(current_target)

        return targets

    def _fallback_interpretation(self, gene: str, mutation: str) -> Interpretation:
        """Fallback interpretation when LLM is unavailable"""
        return Interpretation(
            mutation=f"{gene}:{mutation}",
            clinical_significance=f"Variant identified in {gene} gene. Clinical significance requires professional assessment.",
            biological_impact="Impact assessment requires annotation database lookup.",
            therapeutic_relevance="Therapeutic relevance requires expert review.",
            literature_references=[],
            confidence="low"
        )

    def _fallback_targets(self, mutations: List[str]) -> List[TherapeuticTarget]:
        """Fallback therapeutic targets when LLM is unavailable"""
        # Simple rule-based targeting
        targets = []

        for mut in mutations:
            if "KIT" in mut.upper():
                targets.append(TherapeuticTarget(
                    gene="KIT",
                    mutation=mut,
                    target_type="tyrosine_kinase_inhibitor",
                    suggested_drugs=["Toceranib", "Tofacitinib (investigational)"],
                    evidence_level="B",
                    mechanism="Inhibition of KIT receptor tyrosine kinase signaling"
                ))
            elif "BRAF" in mut.upper():
                targets.append(TherapeuticTarget(
                    gene="BRAF",
                    mutation=mut,
                    target_type="kinase_inhibitor",
                    suggested_drugs=["Vemurafenib (investigational)"],
                    evidence_level="C",
                    mechanism="Inhibition of BRAF kinase activity"
                ))

        return targets

    def _fallback_summary(self, findings: "GenomicFindings") -> str:
        """Fallback summary when LLM is unavailable"""
        return f"""
Genomic Analysis Summary
========================

Sample: {findings.sample_id}
Total Variants: {findings.total_variants}
Somatic Mutations: {findings.somatic_mutations}
Driver Mutations: {len(findings.driver_mutations)}

This analysis identified {len(findings.driver_mutations)} potential driver mutations.
Professional interpretation by a veterinary oncologist is recommended.

Full findings:
{findings.get_summary()}

---
Disclaimer: This report is for research purposes only and should not be used
for clinical decision-making without verification by a veterinary professional.
Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
