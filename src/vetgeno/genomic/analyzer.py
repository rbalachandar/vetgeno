"""
Mutation analyzer for detecting and annotating genetic variants.

Compares tumor vs normal samples and identifies potentially pathogenic mutations.
"""

from typing import List, Optional, Dict, Set, Tuple
from dataclasses import dataclass, field
from enum import Enum

from vetgeno.genomic.parser import Variant, VariantType, DNASequence
from vetgeno.genomic.vep_annotator import VEPAnnotator, VEPAnnotation


class MutationImpact(Enum):
    """Predicted impact of mutation"""
    HIGH = "high"  # Likely pathogenic
    MODERATE = "moderate"  # Possibly damaging
    LOW = "low"  # Probably benign
    UNKNOWN = "unknown"  # Cannot determine


@dataclass
class AnnotatedMutation(Variant):
    """A mutation with functional annotation"""
    gene: Optional[str] = None  # Affected gene symbol
    transcript: Optional[str] = None  # Transcript ID
    consequence: Optional[str] = None  # Functional consequence (e.g., missense)
    impact: MutationImpact = MutationImpact.UNKNOWN
    amino_acid_change: Optional[str] = None  # e.g., "p.V600E"
    is_synonymous: bool = False
    is_coding: bool = False
    is_splice_site: bool = False
    is_frameshift: bool = False
    is_known_hotspot: bool = False  # Known cancer hotspot mutation

    # Clinical annotations
    clinical_significance: Optional[str] = None  # e.g., "Pathogenic"
    pubmed_ids: List[str] = field(default_factory=list)

    # Population frequencies
    population_frequency: Optional[float] = None  # Frequency in population

    # VEP-specific annotations (when using VEP)
    vep_annotation: Optional[str] = None  # Full VEP annotation string
    polyphen_score: Optional[float] = None  # PolyPhen prediction score (0-1)
    sift_score: Optional[float] = None  # SIFT prediction score (0-1)
    vep_impact: Optional[str] = None  # VEP impact (HIGH, MODERATE, LOW, MODIFIER)

    @property
    def is_driver_mutation(self) -> bool:
        """Check if this is likely a driver mutation"""
        return self.impact in (MutationImpact.HIGH, MutationImpact.MODERATE)


class KnownGene:
    """Information about a known gene"""

    # Known cancer genes in veterinary oncology
    VETERINARY_CANCER_GENES: Set[str] = {
        "KIT", "PDGFRA", "TP53", "PTEN", "PIK3CA", "BRAF", "NRAS", "KRAS",
        "HRAS", "EGFR", "ERBB2", "MYC", "MDM2", "CDKN2A", "RB1", "ATM",
        "CHEK2", "BRCA1", "BRCA2", "PALB2", "STK11", "FH", "SDHB", "SDHD",
        "VHL", "TSC1", "TSC2", "NF1", "NF2", "RET", "MET", "ALK", "ROS1",
        "NTRK1", "NTRK2", "NTRK3", "FGFR1", "FGFR2", "FGFR3", "IDH1", "IDH2",
        "TERT", "TERTP", "CTNNB1", "APC", "SMAD4", "ACVR1", "GNAS", "JAK2",
        "MPL", "CALR", "CSF1R", "FLT3", "NPM1", "DNMT3A", "TET2", "ASXL1",
        "CBL", "SOCS1", "SOCS3", "STAT3", "STAT5A", "STAT5B", "NOTCH1",
        "FBXW7", "PTCH1", "SMO", "SMARCB1", "SMARCA4", "ARID1A", "BAP1",
        "CDK4", "CDK6", "CCND1", "CCND2", "CCND3", "CDKN1A", "CDKN1B",
        "FOXO1", "FOXO3", "AKT1", "AKT2", "AKT3", "MTOR", "RICTOR", "RPTOR",
        "TSC1", "TSC2", "EIF4A1", "EIF4E", "MYB", "MYBL2", "ETV6", "ETV1",
        "ERG", "TMPRSS2", "TMPRSS2-ERG", "FUS", "DDIT3", "SYT", "SSX1", "SSX2",
    }

    # Known hotspots (specific positions with known cancer mutations)
    KNOWN_HOTSPOTS: Dict[str, Set[Tuple[int, str]]] = {
        # KIT gene (mast cell tumors, gastrointestinal stromal tumors)
        "KIT": {
            (551, "A>T"),  # Exon 9
            (552, "G>A"),
            (823, "T>C"),  # Exon 11
            (824, "G>A"),
            (1676, "A>T"),  # Exon 17 (D816V equivalent)
        },
        # BRAF gene
        "BRAF": {
            (1799, "T>A"),  # V600E
        },
        # TP53 gene
        "TP53": {
            (215, "C>G"),  # R72P
            (818, "G>A"),  # R273H
        },
    }

    @classmethod
    def is_cancer_gene(cls, gene: str) -> bool:
        """Check if gene is a known cancer gene"""
        return gene.upper() in cls.VETERINARY_CANCER_GENES

    @classmethod
    def is_known_hotspot(cls, gene: str, position: int, ref: str, alt: str) -> bool:
        """Check if variant is a known hotspot mutation"""
        gene = gene.upper()
        if gene in cls.KNOWN_HOTSPOTS:
            return (position, f"{ref}>{alt}") in cls.KNOWN_HOTSPOTS[gene]
        return False


class MutationAnalyzer:
    """Analyze mutations and predict impact"""

    def __init__(self, use_vep: bool = True, species: str = "dog"):
        """
        Initialize mutation analyzer.

        Args:
            use_vep: Whether to use VEP for annotation (default True)
            species: Species for VEP annotation (default "dog")
        """
        self.known_genes = KnownGene()
        self.use_vep = use_vep
        self.species = species
        self._vep_annotator: Optional[VEPAnnotator] = None

        if use_vep:
            try:
                self._vep_annotator = VEPAnnotator(species=species)
            except Exception as e:
                import logging
                logging.getLogger(__name__).warning(f"Failed to initialize VEP: {e}. Using fallback annotation.")
                self.use_vep = False

    @property
    def vep_annotator(self) -> Optional[VEPAnnotator]:
        """Get VEP annotator (lazy initialization)"""
        return self._vep_annotator

    def close(self):
        """Close the VEP annotator if it's open"""
        if self._vep_annotator:
            try:
                self._vep_annotator.close()
            except Exception:
                pass
            self._vep_annotator = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def compare_tumor_vs_normal(
        self,
        tumor_variants: List[Variant],
        normal_variants: List[Variant]
    ) -> List[Variant]:
        """
        Compare tumor vs normal samples to find somatic mutations.

        Args:
            tumor_variants: Variants from tumor sample
            normal_variants: Variants from normal/germline sample

        Returns:
            List of somatic mutations (present in tumor but not normal)
        """
        # Create set of normal variant keys for fast lookup
        normal_keys = {var.key for var in normal_variants}

        # Find variants only in tumor
        somatic_mutations = [
            var for var in tumor_variants
            if var.key not in normal_keys
        ]

        return somatic_mutations

    def annotate_mutations(
        self,
        variants: List[Variant],
        reference_sequence: Optional[DNASequence] = None,
        use_vep: Optional[bool] = None
    ) -> List[AnnotatedMutation]:
        """
        Annotate variants with gene information and predicted impact.

        Args:
            variants: List of variants to annotate
            reference_sequence: Optional reference sequence for context
            use_vep: Override default VEP setting for this call

        Returns:
            List of annotated mutations

        Note:
            Uses Ensembl VEP API when available for comprehensive annotation.
            Falls back to simplified annotation if VEP is unavailable.
        """
        # Determine whether to use VEP
        should_use_vep = use_vep if use_vep is not None else self.use_vep
        vep_annotations: Dict[str, VEPAnnotation] = {}

        # Pre-fetch VEP annotations if enabled
        if should_use_vep and self._vep_annotator:
            import logging
            logger = logging.getLogger(__name__)
            logger.info("Fetching VEP annotations for variants...")

            vep_list = []
            for var in variants:
                vep_list.append({
                    "chromosome": var.chromosome,
                    "position": var.position,
                    "ref": var.reference_allele,
                    "alt": var.alternate_allele
                })

            annotations = self._vep_annotator.annotate_variants_batch(vep_list)

            for vep_ann in annotations:
                if vep_ann:
                    vep_annotations[vep_ann.variant_id] = vep_ann

        annotated = []

        for var in variants:
            # Create annotated mutation
            ann = AnnotatedMutation(
                chromosome=var.chromosome,
                position=var.position,
                reference_allele=var.reference_allele,
                alternate_allele=var.alternate_allele,
                variant_type=var.variant_type,
                quality=var.quality,
                filter_status=var.filter_status,
                info=var.info.copy() if var.info else {},
                sample_id=var.sample_id,
                genotype=var.genotype
            )

            # Get VEP annotation if available
            variant_id = f"{var.chromosome}_{var.position}_{var.reference_allele}_{var.alternate_allele}"
            vep_ann = vep_annotations.get(variant_id.replace("chr", "").replace("CHR", ""))

            if vep_ann:
                # Use VEP annotation
                ann.gene = vep_ann.gene
                ann.transcript = vep_ann.gene_id
                ann.consequence = vep_ann.consequence or vep_ann.most_severe_consequence
                ann.is_synonymous = vep_ann.most_severe_consequence == "synonymous_variant"
                ann.is_coding = vep_ann.within_feature

                # Map VEP impact to our enum
                if vep_ann.impact == "HIGH":
                    ann.impact = MutationImpact.HIGH
                elif vep_ann.impact == "MODERATE":
                    ann.impact = MutationImpact.MODERATE
                elif vep_ann.impact == "LOW":
                    ann.impact = MutationImpact.LOW
                else:
                    ann.impact = MutationImpact.UNKNOWN

                # Add VEP-specific annotations
                ann.vep_annotation = vep_ann.most_severe_consequence
                ann.polyphen_score = vep_ann.polyphen_score
                ann.sift_score = vep_ann.sift_score
                ann.clinical_significance = vep_ann.clinical_significance

            else:
                # Fallback to simplified annotation
                ann.gene = self._map_variant_to_gene(var)
                ann.impact = self._predict_impact(var, ann.gene)
                ann.consequence = self._predict_consequence(var)
                ann.is_synonymous = (ann.consequence == "synonymous_variant")
                ann.is_coding = ann.consequence not in (
                    "intergenic_variant",
                    "intron_variant",
                    "upstream_gene_variant",
                    "downstream_gene_variant"
                )

            # Check for known hotspot
            if ann.gene:
                ann.is_known_hotspot = self.known_genes.is_known_hotspot(
                    ann.gene,
                    var.position,
                    var.reference_allele,
                    var.alternate_allele
                )

            # Check for frameshift
            if var.variant_type in (VariantType.INSERTION, VariantType.DELETION):
                ann.is_frameshift = self._is_frameshift(var)

            annotated.append(ann)

        return annotated

    def filter_driver_mutations(
        self,
        mutations: List[AnnotatedMutation],
        min_quality: float = 20.0,
        exclude_common: bool = True
    ) -> List[AnnotatedMutation]:
        """
        Filter for potential driver mutations.

        Args:
            mutations: List of annotated mutations
            min_quality: Minimum quality score
            exclude_common: Exclude common polymorphisms

        Returns:
            Filtered list of potential driver mutations
        """
        drivers = []

        for mut in mutations:
            # Quality filter
            if mut.quality is not None and mut.quality < min_quality:
                continue

            # Filter out common variants if requested
            if exclude_common and mut.population_frequency:
                if mut.population_frequency > 0.01:  # >1% in population
                    continue

            # Include high/moderate impact variants
            if mut.is_driver_mutation:
                drivers.append(mut)
            elif mut.gene and self.known_genes.is_cancer_gene(mut.gene):
                # Include variants in known cancer genes
                drivers.append(mut)

        return drivers

    def _map_variant_to_gene(self, var: Variant) -> Optional[str]:
        """
        Map variant to gene (simplified).

        Note: Production implementation would use gene annotation database.
        """
        # Simplified mapping based on chromosome and position
        # In production, use GTF/GFF3 files or Ensembl API

        # Canine chromosome mappings (simplified examples)
        canine_gene_regions = {
            # KIT gene on CFA 13
            ("13", 40000000, 45000000): "KIT",
            # TP53 gene on CFA 5
            ("5", 30000000, 35000000): "TP53",
            # BRAF gene on CFA 16
            ("16", 20000000, 25000000): "BRAF",
        }

        chrom_key = var.chromosome.replace("chr", "")
        for (chrom, start, end), gene in canine_gene_regions.items():
            if chrom == chrom_key and start <= var.position <= end:
                return gene

        return None

    def _predict_impact(self, var: Variant, gene: Optional[str]) -> MutationImpact:
        """Predict functional impact of variant"""
        # High impact: stop gained, frameshift, splice site
        if var.variant_type in (VariantType.DELETION, VariantType.INSERTION):
            if len(var.reference_allele) > 3 or len(var.alternate_allele) > 3:
                return MutationImpact.HIGH

        # Moderate impact: missense variants in cancer genes
        if gene and self.known_genes.is_cancer_gene(gene):
            if var.is_snv:
                return MutationImpact.MODERATE

        return MutationImpact.UNKNOWN

    def _predict_consequence(self, var: Variant) -> str:
        """Predict variant consequence"""
        if not var.is_snv:
            if var.variant_type == VariantType.INSERTION:
                return "frameshift_variant"
            elif var.variant_type == VariantType.DELETION:
                return "frameshift_variant"
            return "sequence_variant"

        # For SNVs, need to know if in coding region
        # Simplified: assume missense if we have a gene mapped
        return "missense_variant"

    def _is_frameshift(self, var: Variant) -> bool:
        """Check if indel causes frameshift"""
        # Simplified check - production would verify coding frame
        ref_len = len(var.reference_allele)
        alt_len = len(var.alternate_allele)
        return (ref_len % 3 != 0) or (alt_len % 3 != 0)


@dataclass
class GenomicFindings:
    """Summary of genomic analysis findings"""
    sample_id: str
    total_variants: int
    somatic_mutations: int
    driver_mutations: List[AnnotatedMutation]
    mutated_genes: Set[str]
    cancer_genes_affected: List[str]
    quality_metrics: Dict[str, float]

    def get_summary(self) -> str:
        """Get text summary of findings"""
        lines = [
            f"Genomic Analysis Summary for {self.sample_id}",
            "=" * 50,
            f"Total variants detected: {self.total_variants}",
            f"Somatic mutations: {self.somatic_mutations}",
            f"Driver mutations identified: {len(self.driver_mutations)}",
        ]

        if self.cancer_genes_affected:
            lines.append("")
            lines.append("Cancer genes affected:")
            for gene in sorted(self.cancer_genes_affected):
                lines.append(f"  - {gene}")

        if self.driver_mutations:
            lines.append("")
            lines.append("Key driver mutations:")
            for mut in self.driver_mutations[:5]:  # Show top 5
                lines.append(f"  - {mut.gene or 'Unknown'}: {mut}")

        return "\n".join(lines)
