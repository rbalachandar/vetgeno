"""
Genomic file parser for FASTA and VCF formats.

Supports parsing DNA sequences and variant calls from standard genomic file formats.
"""

import os
from pathlib import Path
from typing import Dict, List, Optional, Any, Iterator
from dataclasses import dataclass, field
from enum import Enum


class VariantType(Enum):
    """Types of genetic variants"""
    SNV = "snv"  # Single nucleotide variant
    INSERTION = "insertion"
    DELETION = "deletion"
    DUPLICATION = "duplication"
    INVERSION = "inversion"
    COMPLEX = "complex"


@dataclass
class Variant:
    """A genetic variant (mutation)"""
    chromosome: str
    position: int
    reference_allele: str
    alternate_allele: str
    variant_type: VariantType
    quality: Optional[float] = None
    filter_status: str = "PASS"
    info: Dict[str, Any] = field(default_factory=dict)
    sample_id: Optional[str] = None
    genotype: Optional[str] = None

    @property
    def is_snv(self) -> bool:
        """Check if this is a single nucleotide variant"""
        return (
            self.variant_type == VariantType.SNV and
            len(self.reference_allele) == 1 and
            len(self.alternate_allele) == 1
        )

    @property
    def key(self) -> str:
        """Unique key for this variant"""
        return f"{self.chromosome}:{self.position}_{self.reference_allele}>{self.alternate_allele}"

    def __str__(self) -> str:
        """String representation"""
        return f"{self.chromosome}:{self.position} {self.reference_allele}>{self.alternate_allele}"


@dataclass
class DNASequence:
    """A DNA sequence with metadata"""
    sequence_id: str
    sequence: str
    description: Optional[str] = None
    species: Optional[str] = None

    @property
    def length(self) -> int:
        """Get sequence length"""
        return len(self.sequence)

    def gc_content(self) -> float:
        """Calculate GC content percentage"""
        gc = sum(1 for base in self.sequence.upper() if base in "GC")
        return (gc / self.length * 100) if self.length > 0 else 0.0

    def reverse_complement(self) -> str:
        """Get reverse complement of sequence"""
        complement = {"A": "T", "T": "A", "G": "C", "C": "G", "N": "N"}
        return "".join(complement.get(base, "N") for base in reversed(self.sequence.upper()))


@dataclass
class ReferenceGenome:
    """Reference genome data"""
    species: str
    build: str  # e.g., "canfam3", "felcatus9"
    chromosomes: Dict[str, DNASequence] = field(default_factory=dict)
    source: Optional[str] = None
    version: Optional[str] = None

    def get_chromosome(self, chrom_name: str) -> Optional[DNASequence]:
        """Get chromosome by name"""
        # Handle common naming variants
        for name in [chrom_name, chrom_name.replace("chr", ""), f"chr{chrom_name}"]:
            if name in self.chromosomes:
                return self.chromosomes[name]
        return None

    def add_chromosome(self, seq: DNASequence) -> None:
        """Add a chromosome sequence"""
        self.chromosomes[seq.sequence_id] = seq


class GenomicParser:
    """Parser for genomic file formats (FASTA, VCF)"""

    @staticmethod
    def parse_fasta(file_path: str | Path) -> Dict[str, DNASequence]:
        """
        Parse FASTA format file.

        Args:
            file_path: Path to FASTA file

        Returns:
            Dictionary mapping sequence IDs to DNASequence objects

        Raises:
            FileNotFoundError: If file doesn't exist
            ValueError: If file format is invalid
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"FASTA file not found: {file_path}")

        sequences: Dict[str, DNASequence] = {}
        current_id: Optional[str] = None
        current_desc: Optional[str] = None
        current_seq: List[str] = []

        with open(file_path, "r") as f:
            for line in f:
                line = line.strip()

                if not line:
                    continue

                if line.startswith(">"):
                    # Save previous sequence
                    if current_id is not None:
                        sequences[current_id] = DNASequence(
                            sequence_id=current_id,
                            sequence="".join(current_seq),
                            description=current_desc
                        )

                    # Start new sequence
                    header = line[1:].strip()
                    parts = header.split(maxsplit=1)
                    current_id = parts[0]
                    current_desc = parts[1] if len(parts) > 1 else None
                    current_seq = []

                else:
                    # Append to current sequence
                    if current_id is None:
                        raise ValueError("Invalid FASTA: sequence data before header")
                    current_seq.append(line.upper())

            # Save last sequence
            if current_id is not None:
                sequences[current_id] = DNASequence(
                    sequence_id=current_id,
                    sequence="".join(current_seq),
                    description=current_desc
                )

        return sequences

    @staticmethod
    def parse_vcf(
        file_path: str | Path,
        sample_id: Optional[str] = None,
        strict: bool = False
    ) -> List[Variant]:
        """
        Parse VCF (Variant Call Format) file.

        Args:
            file_path: Path to VCF file
            sample_id: Optional sample ID to extract
            strict: If True, raise exception on malformed lines (default: False)

        Returns:
            List of Variant objects

        Raises:
            FileNotFoundError: If file doesn't exist
            ValueError: If file format is invalid and strict=True
        """
        import logging
        logger = logging.getLogger(__name__)

        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"VCF file not found: {file_path}")

        variants: List[Variant] = []
        header_lines: List[str] = []
        in_header = True
        skipped_lines = 0  # Track skipped lines for logging

        # VCF standard column indices
        # 0: CHROM, 1: POS, 2: ID, 3: REF, 4: ALT, 5: QUAL, 6: FILTER, 7: INFO
        chrom_idx = pos_idx = id_idx = ref_idx = alt_idx = qual_idx = filter_idx = info_idx = format_idx = -1
        sample_indices: List[int] = []
        sample_names: List[str] = []

        with open(file_path, "r") as f:
            line_num = 0
            for line in f:
                line_num += 1
                line = line.strip()

                if not line or line.startswith("#"):
                    if line.startswith("##"):
                        header_lines.append(line)
                    elif line.startswith("#CHROM"):
                        # Column header line - parse column names
                        columns = line.split("\t")
                        for i, col in enumerate(columns):
                            col_upper = col.upper()
                            if col_upper == "#CHROM":
                                chrom_idx = i
                            elif col_upper == "POS":
                                pos_idx = i
                            elif col_upper == "ID":
                                id_idx = i
                            elif col_upper == "REF":
                                ref_idx = i
                            elif col_upper == "ALT":
                                alt_idx = i
                            elif col_upper == "QUAL":
                                qual_idx = i
                            elif col_upper == "FILTER":
                                filter_idx = i
                            elif col_upper == "INFO":
                                info_idx = i
                            elif col_upper == "FORMAT":
                                format_idx = i
                            else:
                                # Sample column
                                sample_indices.append(i)
                                sample_names.append(col)

                        in_header = False
                    continue

                if in_header:
                    continue

                # Parse variant line
                parts = line.split("\t")

                if len(parts) < 8:
                    continue  # Skip invalid lines

                try:
                    chromosome = parts[chrom_idx]
                    position = int(parts[pos_idx])
                    reference = parts[ref_idx]
                    alternates = parts[alt_idx].split(",")

                    # Parse quality
                    quality_str = parts[qual_idx] if qual_idx >= 0 and qual_idx < len(parts) else "."
                    quality = float(quality_str) if quality_str != "." else None

                    # Parse filter status
                    filter_status = parts[filter_idx] if filter_idx >= 0 and filter_idx < len(parts) else "."

                    # Parse INFO field
                    info_dict: Dict[str, Any] = {}
                    if info_idx >= 0 and info_idx < len(parts):
                        info_str = parts[info_idx]
                        for item in info_str.split(";"):
                            if "=" in item:
                                key, value = item.split("=", 1)
                                info_dict[key] = value
                            else:
                                info_dict[item] = True

                    # Create variant for each alternate allele
                    for alt in alternates:
                        if alt == "." or alt == "":
                            continue

                        variant_type = GenomicParser._determine_variant_type(reference, alt)

                        # Get genotype for specific sample
                        genotype = None
                        if sample_id and sample_indices:
                            # Find sample column by name
                            for i, name in enumerate(sample_names):
                                if name == sample_id and i < len(sample_indices):
                                    idx = sample_indices[i]
                                    if idx < len(parts):
                                        genotype = parts[idx]
                                        break

                        variant = Variant(
                            chromosome=chromosome,
                            position=position,
                            reference_allele=reference,
                            alternate_allele=alt,
                            variant_type=variant_type,
                            quality=quality,
                            filter_status=filter_status,
                            info=info_dict,
                            sample_id=sample_id,
                            genotype=genotype
                        )

                        variants.append(variant)

                except (ValueError, IndexError) as e:
                    # Handle malformed lines based on strict mode
                    if strict:
                        raise ValueError(f"Malformed VCF line {line_num}: {line[:100]}... Error: {e}")
                    skipped_lines += 1
                    logger.debug(f"Skipped malformed line {line_num}: {e}")
                    continue

        # Log summary if any lines were skipped
        if skipped_lines > 0:
            logger.warning(f"Skipped {skipped_lines} malformed lines while parsing VCF file. "
                          f"Use strict=True to see detailed errors.")

        return variants

    @staticmethod
    def _determine_variant_type(ref: str, alt: str) -> VariantType:
        """Determine variant type from reference and alternate alleles"""
        ref_len = len(ref)
        alt_len = len(alt)

        if ref_len == 1 and alt_len == 1:
            return VariantType.SNV
        elif ref_len < alt_len:
            if ref[0] == alt[0]:
                return VariantType.INSERTION
            return VariantType.INSERTION
        elif ref_len > alt_len:
            if ref[0] == alt[0] if alt_len > 0 else True:
                return VariantType.DELETION
            return VariantType.DELETION
        else:
            return VariantType.COMPLEX

    @staticmethod
    def load_reference_genome(
        species: str = "dog",
        build: Optional[str] = None,
        config_path: Optional[str] = None
    ) -> Optional[ReferenceGenome]:
        """
        Load reference genome from file.

        Args:
            species: Species name (dog, cat, etc.)
            build: Genome build (e.g., canfam3)
            config_path: Path to genome FASTA file

        Returns:
            ReferenceGenome object or None if not found

        Note:
            For production use, implement proper reference genome downloading
            from NCBI or Ensembl.
        """
        if config_path is None:
            return None

        fasta_path = Path(config_path)
        if not fasta_path.exists():
            return None

        sequences = GenomicParser.parse_fasta(fasta_path)

        return ReferenceGenome(
            species=species,
            build=build or species,
            chromosomes=sequences
        )

    @staticmethod
    def write_vcf(variants: List[Variant], output_path: str | Path) -> None:
        """
        Write variants to VCF file.

        Args:
            variants: List of variants to write
            output_path: Output file path
        """
        output_path = Path(output_path)

        with open(output_path, "w") as f:
            # Write VCF header
            f.write("##fileformat=VCFv4.2\n")
            f.write("##source=vetgeno\n")
            f.write("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n")

            # Write variants
            for var in variants:
                # Build INFO string
                info_parts = []
                if var.info:
                    for key, value in var.info.items():
                        if value is True:
                            info_parts.append(key)
                        else:
                            info_parts.append(f"{key}={value}")

                info_str = ";".join(info_parts) if info_parts else "."

                qual_str = f"{var.quality:.2f}" if var.quality is not None else "."

                f.write(
                    f"{var.chromosome}\t{var.position}\t.\t"
                    f"{var.reference_allele}\t{var.alternate_allele}\t"
                    f"{qual_str}\t{var.filter_status}\t{info_str}\n"
                )
