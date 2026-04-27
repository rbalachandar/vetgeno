"""
Tests for genomic parsing and analysis.
"""

import pytest
from pathlib import Path

from vetgeno.genomic.parser import GenomicParser, Variant, VariantType
from vetgeno.genomic.analyzer import MutationAnalyzer, AnnotatedMutation, MutationImpact


@pytest.fixture
def sample_vcf():
    """Path to sample VCF file"""
    return Path(__file__).parent / "fixtures" / "sample_data.vcf"


@pytest.fixture
def parser():
    """GenomicParser instance"""
    return GenomicParser()


@pytest.fixture
def analyzer():
    """MutationAnalyzer instance"""
    return MutationAnalyzer()


class TestGenomicParser:
    """Test genomic file parsing"""

    def test_parse_vcf(self, parser, sample_vcf):
        """Test VCF file parsing"""
        variants = parser.parse_vcf(sample_vcf)

        assert len(variants) == 10
        assert variants[0].chromosome == "chr13"
        assert variants[0].position == 42345678
        assert variants[0].reference_allele == "G"
        assert variants[0].alternate_allele == "A"

    def test_variant_type_detection(self, parser, sample_vcf):
        """Test variant type classification"""
        variants = parser.parse_vcf(sample_vcf)

        # First variant is a SNV
        assert variants[0].variant_type == VariantType.SNV
        assert variants[0].is_snv

    def test_variant_key(self, parser, sample_vcf):
        """Test variant unique key generation"""
        variants = parser.parse_vcf(sample_vcf)

        key = variants[0].key
        assert "chr13" in key
        assert "42345678" in key
        assert "G>A" in key


class TestMutationAnalyzer:
    """Test mutation analysis"""

    def test_compare_tumor_vs_normal(self, analyzer, sample_vcf):
        """Test somatic mutation detection"""
        parser = GenomicParser()
        tumor_variants = parser.parse_vcf(sample_vcf)

        # Use subset as normal
        normal_variants = tumor_variants[:3]

        somatic = analyzer.compare_tumor_vs_normal(tumor_variants, normal_variants)

        # Should find variants not in normal
        assert len(somatic) == len(tumor_variants) - len(normal_variants)

    def test_annotate_mutations(self, analyzer, sample_vcf):
        """Test variant annotation"""
        parser = GenomicParser()
        variants = parser.parse_vcf(sample_vcf)

        annotated = analyzer.annotate_mutations(variants)

        assert len(annotated) == len(variants)
        assert all(isinstance(a, AnnotatedMutation) for a in annotated)

    def test_filter_driver_mutations(self, analyzer, sample_vcf):
        """Test driver mutation filtering"""
        parser = GenomicParser()
        variants = parser.parse_vcf(sample_vcf)
        annotated = analyzer.annotate_mutations(variants)

        drivers = analyzer.filter_driver_mutations(annotated, min_quality=100.0)

        # Should filter by quality
        for d in drivers:
            assert d.quality is None or d.quality >= 100.0

    def test_known_cancer_genes(self, analyzer):
        """Test known cancer gene detection"""
        # KIT is a known cancer gene
        assert analyzer.known_genes.is_cancer_gene("KIT")
        assert analyzer.known_genes.is_cancer_gene("TP53")
        assert analyzer.known_genes.is_cancer_gene("BRAF")

        # Unknown gene
        assert not analyzer.known_genes.is_cancer_gene("UNKNOWN_GENE")
