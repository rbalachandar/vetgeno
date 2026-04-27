"""
VEP (Variant Effect Predictor) API integration for VetGeno.

Uses Ensembl's free REST API to annotate genetic variants with
functional consequences, gene information, and clinical significance.

Supports veterinary species: dog, cat, horse, cow, and more.
"""

import httpx
import logging
from typing import List, Dict, Any, Optional, Set
from dataclasses import dataclass
from pathlib import Path
import json
import time
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


@dataclass
class VEPAnnotation:
    """Annotation from VEP for a single variant"""
    variant_id: str
    gene: Optional[str]
    gene_id: Optional[str]
    consequence: Optional[str]
    impact: Optional[str]  # HIGH, MODERATE, LOW, MODIFIER
    biotype: Optional[str]
    is_canonical: bool
    clinical_significance: Optional[str]
    distance_to_gene: Optional[int]
    within_feature: bool

    # Additional info
    most_severe_consequence: Optional[str]
    polyphen_score: Optional[float]
    sift_score: Optional[float]

    # Raw response for debugging
    raw_response: Dict[str, Any]


class VEPAnnotator:
    """
    Annotate variants using Ensembl VEP API.

    Free, no API key required, supports veterinary genomes.
    """

    # Ensembl species mapping
    SPECIES_MAP = {
        "dog": "canis_lupus_familiaris",
        "canis_lupus_familiaris": "dog",
        "cat": "felis_catus",
        "felis_catus": "cat",
        "horse": "equus_caballus",
        "equus_caballus": "horse",
        "cow": "bos_taurus",
        "bos_taurus": "cow",
        "human": "homo_sapiens",
        "homo_sapiens": "human"
    }

    # VEP API endpoint
    VEP_API_URL = "https://rest.ensembl.org"

    # Known cancer genes for veterinary species
    CANCER_GENES = {
        "dog": {
            "KIT", "PDGFRA", "TP53", "PTEN", "PIK3CA", "BRAF",
            "NRAS", "HRAS", "KRAS", "MDM2", "CDKN2A", "RB1",
            "CTNNB1", "APC", "SMAD4", "STK11", "VHL", "MET"
        },
        "cat": {
            "KIT", "PDGFRA", "TP53", "PTEN", "PIK3CA", "BRAF",
            "NRAS", "HRAS", "KRAS"
        }
    }

    def __init__(
        self,
        species: str = "dog",
        cache_dir: Optional[Path] = None,
        cache_expiry_hours: int = 24,
        use_cache: bool = True
    ):
        """
        Initialize VEP annotator.

        Args:
            species: Species to analyze (dog, cat, horse, etc.)
            cache_dir: Directory for caching annotations
            cache_expiry_hours: How long to cache results (default 24h)
            use_cache: Whether to use caching (default True)
        """
        self.species = species.lower()
        self.ensembl_species = self._get_ensembl_species(self.species)
        self.use_cache = use_cache
        self.cache_expiry = timedelta(hours=cache_expiry_hours)

        # Set up cache
        if cache_dir is None:
            cache_dir = Path.home() / ".vetgeno" / "vep_cache"
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        # Session for HTTP requests
        self.client = httpx.Client(
            headers={
                "Content-Type": "application/json",
                "User-Agent": "VetGeno/1.0 (veterinary-genomics-research)"
            },
            timeout=10.0
        )

        logger.info(f"VEP Annotator initialized for species: {self.ensembl_species}")

    def _get_ensembl_species(self, species: str) -> str:
        """Convert common name to Ensembl species name"""
        return self.SPECIES_MAP.get(species.lower(), species.lower())

    def _get_cache_path(self, variant_id: str) -> Path:
        """Get cache file path for a variant"""
        return self.cache_dir / f"{self.species}_{variant_id}.json"

    def _load_from_cache(self, variant_id: str) -> Optional[Dict[str, Any]]:
        """Load annotation from cache if valid"""
        if not self.use_cache:
            return None

        cache_path = self._get_cache_path(variant_id)
        if not cache_path.exists():
            return None

        try:
            with open(cache_path, 'r') as f:
                cached = json.load(f)

            # Check if cache is still valid
            cached_time = datetime.fromisoformat(cached.get("cached_at", ""))
            if datetime.now() - cached_time > self.cache_expiry:
                cache_path.unlink()  # Remove expired cache
                return None

            return cached.get("data")

        except Exception as e:
            logger.debug(f"Cache read error for {variant_id}: {e}")
            return None

    def _save_to_cache(self, variant_id: str, data: Dict[str, Any]) -> None:
        """Save annotation to cache"""
        if not self.use_cache:
            return

        cache_path = self._get_cache_path(variant_id)
        try:
            with open(cache_path, 'w') as f:
                json.dump({
                    "cached_at": datetime.now().isoformat(),
                    "data": data
                }, f)
        except Exception as e:
            logger.debug(f"Cache write error for {variant_id}: {e}")

    def _create_variant_id(
        self,
        chromosome: str,
        position: int,
        ref: str,
        alt: str
    ) -> str:
        """Create a unique identifier for a variant"""
        chrom = chromosome.replace("chr", "").replace("CHR", "")
        return f"{chrom}_{position}_{ref}_{alt}"

    def annotate_variant(
        self,
        chromosome: str,
        position: int,
        ref: str,
        alt: str
    ) -> Optional[VEPAnnotation]:
        """
        Annotate a single variant using VEP API.

        Args:
            chromosome: Chromosome name (e.g., "13", "chr13")
            position: Genomic position (1-based)
            ref: Reference allele
            alt: Alternate allele

        Returns:
            VEPAnnotation or None if annotation fails
        """
        variant_id = self._create_variant_id(chromosome, position, ref, alt)

        # Check cache first
        cached = self._load_from_cache(variant_id)
        if cached:
            logger.debug(f"Using cached annotation for {variant_id}")
            return self._parse_vep_response(cached[0] if cached else {}, variant_id)

        # Clean chromosome name
        chrom = chromosome.replace("chr", "").replace("CHR", "")

        # Build API URL
        # Format: https://rest.ensembl.org/vep/:species/:region/:alleles
        url = f"{self.VEP_API_URL}/vep/{self.ensembl_species}/{chrom}:{position}/{ref}/{alt}"

        try:
            logger.debug(f"Fetching VEP annotation for {variant_id}")

            response = self.client.get(
                url,
                params={
                    "canonical": "1",  # Add canonical transcript info
                    "domains": "1",    # Add protein domain info
                    "protein": "1",    # Add protein position
                    "hgvs": "1"        # Add HGVS notation
                }
            )

            if response.status_code == 404:
                logger.warning(f"Variant not found in VEP: {variant_id}")
                return None

            response.raise_for_status()
            data = response.json()

            # Cache the response
            if data:
                self._save_to_cache(variant_id, data)
                # Rate limiting - be nice to Ensembl
                time.sleep(0.1)

            return self._parse_vep_response(data[0] if data else {}, variant_id)

        except httpx.HTTPError as e:
            logger.error(f"VEP API error for {variant_id}: {e}")
            return None
        except Exception as e:
            logger.error(f"VEP annotation error for {variant_id}: {e}")
            return None

    def _parse_vep_response(
        self,
        vep_data: Dict[str, Any],
        variant_id: str
    ) -> Optional[VEPAnnotation]:
        """Parse VEP API response into VEPAnnotation"""
        if not vep_data:
            return None

        try:
            # Extract transcript consequences
            transcripts = vep_data.get("transcript_consequences", [])
            if not transcripts:
                # Intergenic or no transcript data
                return VEPAnnotation(
                    variant_id=variant_id,
                    gene=vep_data.get("colocated_variants", [{}])[0].get("gene_symbol"),
                    gene_id=None,
                    consequence=vep_data.get("most_severe_consequence"),
                    impact=None,
                    biotype=None,
                    is_canonical=False,
                    clinical_significance=vep_data.get("colocated_variants", [{}])[0].get("clin_sig"),
                    distance_to_gene=vep_data.get("nearest"),
                    within_feature=False,
                    most_severe_consequence=vep_data.get("most_severe_consequence"),
                    polyphen_score=None,
                    sift_score=None,
                    raw_response=vep_data
                )

            # Find canonical transcript
            canonical = next(
                (t for t in transcripts if t.get("canonical") == 1),
                transcripts[0]  # Fallback to first transcript
            )

            # Extract gene info
            gene_symbol = canonical.get("gene_symbol") or vep_data.get("display_name")
            gene_id = canonical.get("gene_id")

            # Extract consequence terms
            consequence_terms = canonical.get("consequence_terms", [])
            most_severe = vep_data.get("most_severe_consequence", consequence_terms[0] if consequence_terms else None)

            # Determine impact
            impact = self._determine_impact(most_severe)

            # Extract prediction scores
            polyphen = canonical.get("polyphen_score")
            sift = canonical.get("sift_score")

            # Check if variant is in a cancer gene
            is_cancer_gene = gene_symbol in self.CANCER_GENES.get(self.species, set())

            # Clinical significance
            clin_sig = canonical.get("clin_sig")
            if clin_sig and isinstance(clin_sig, list):
                clin_sig = clin_sig[0] if clin_sig else None

            return VEPAnnotation(
                variant_id=variant_id,
                gene=gene_symbol,
                gene_id=gene_id,
                consequence=", ".join(consequence_terms) if consequence_terms else most_severe,
                impact=impact,
                biotype=canonical.get("biotype"),
                is_canonical=canonical.get("canonical", False),
                clinical_significance=clin_sig,
                distance_to_gene=vep_data.get("nearest"),
                within_feature=bool(gene_symbol),
                most_severe_consequence=most_severe,
                polyphen_score=polyphen,
                sift_score=sift,
                raw_response=vep_data
            )

        except Exception as e:
            logger.error(f"Error parsing VEP response for {variant_id}: {e}")
            return None

    def _determine_impact(self, consequence: Optional[str]) -> Optional[str]:
        """Determine impact level from consequence term"""
        if not consequence:
            return None

        consequence = consequence.lower()

        # HIGH impact variants
        if any(x in consequence for x in [
            "stop_gained", "frameshift", "splice_acceptor",
            "splice_donor", "start_lost", "transcript_ablation"
        ]):
            return "HIGH"

        # MODERATE impact variants
        if any(x in consequence for x in [
            "missense_variant", "inframe_insertion", "inframe_deletion",
            "stop_lost", "splice_region_variant"
        ]):
            return "MODERATE"

        # LOW impact variants
        if any(x in consequence for x in [
            "synonymous_variant", "start_lost", "stop_retained_variant"
        ]):
            return "LOW"

        # MODIFIER impact (regulatory, intergenic, etc.)
        return "MODIFIER"

    def annotate_variants_batch(
        self,
        variants: List[Dict[str, Any]],
        batch_size: int = 50
    ) -> List[Optional[VEPAnnotation]]:
        """
        Annotate multiple variants in batch.

        Args:
            variants: List of variant dicts with keys: chromosome, position, ref, alt
            batch_size: Process in batches to avoid overwhelming the API

        Returns:
            List of VEPAnnotation objects (None for failed annotations)
        """
        annotations = []

        for i in range(0, len(variants), batch_size):
            batch = variants[i:i+batch_size]
            logger.info(f"Processing batch {i//batch_size + 1}/{(len(variants)-1)//batch_size + 1}")

            for var in batch:
                annotation = self.annotate_variant(
                    chromosome=var.get("chromosome", ""),
                    position=var.get("position", 0),
                    ref=var.get("ref", ""),
                    alt=var.get("alt", "")
                )
                annotations.append(annotation)

        return annotations

    def is_cancer_gene(self, gene: Optional[str]) -> bool:
        """Check if a gene is a known cancer gene for the species"""
        if not gene:
            return False
        return gene in self.CANCER_GENES.get(self.species, set())

    def get_cancer_genes(self) -> Set[str]:
        """Get all known cancer genes for the species"""
        return self.CANCER_GENES.get(self.species, set())

    def close(self):
        """Close the HTTP client"""
        try:
            if hasattr(self, 'client') and self.client:
                self.client.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def create_vep_annotator(species: str = "dog", **kwargs) -> VEPAnnotator:
    """Factory function to create a VEP annotator."""
    return VEPAnnotator(species=species, **kwargs)
