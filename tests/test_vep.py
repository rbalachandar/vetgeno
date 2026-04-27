"""
Test VEP annotator functionality.
"""

import pytest
from vetgeno.genomic.vep_annotator import VEPAnnotator, VEPAnnotation


class TestVEPAnnotator:
    """Test suite for VEP annotator"""

    def test_initialization(self):
        """Test VEP annotator initialization"""
        annotator = VEPAnnotator(species="dog")
        assert annotator.species == "dog"
        assert annotator.ensembl_species == "canis_lupus_familiaris"
        assert annotator.use_cache == True
        annotator.close()

    def test_species_mapping(self):
        """Test species name mapping"""
        annotator = VEPAnnotator(species="dog")
        assert annotator._get_ensembl_species("dog") == "canis_lupus_familiaris"
        assert annotator._get_ensembl_species("DOG") == "canis_lupus_familiaris"
        assert annotator._get_ensembl_species("cat") == "felis_catus"
        assert annotator._get_ensembl_species("horse") == "equus_caballus"
        annotator.close()

    def test_variant_id_creation(self):
        """Test variant ID creation"""
        annotator = VEPAnnotator(species="dog")
        variant_id = annotator._create_variant_id("13", 42345678, "G", "A")
        assert variant_id == "13_42345678_G_A"
        annotator.close()

    def test_cancer_gene_check(self):
        """Test cancer gene identification"""
        annotator = VEPAnnotator(species="dog")
        assert annotator.is_cancer_gene("KIT") == True
        assert annotator.is_cancer_gene("TP53") == True
        assert annotator.is_cancer_gene("BRAF") == True
        assert annotator.is_cancer_gene("UNKNOWN") == False
        annotator.close()

    def test_get_cancer_genes(self):
        """Test getting all cancer genes"""
        annotator = VEPAnnotator(species="dog")
        cancer_genes = annotator.get_cancer_genes()
        assert "KIT" in cancer_genes
        assert "TP53" in cancer_genes
        assert len(cancer_genes) > 10
        annotator.close()

    @pytest.mark.slow
    @pytest.mark.network
    def test_annotate_variant_real_api(self):
        """Test real API call (may fail without network)"""
        annotator = VEPAnnotator(species="dog")

        # Test a known variant in KIT gene (dog chromosome 13)
        annotation = annotator.annotate_variant(
            chromosome="13",
            position=42345678,
            ref="G",
            alt="A"
        )

        # This may return None if variant not found or API unavailable
        if annotation:
            assert isinstance(annotation, VEPAnnotation)
            assert annotation.variant_id is not None
            # Gene might not be found for random position
            if annotation.gene:
                assert isinstance(annotation.gene, str)

        annotator.close()

    def test_impact_determination(self):
        """Test impact level determination"""
        annotator = VEPAnnotator(species="dog")

        # HIGH impact variants
        assert annotator._determine_impact("stop_gained") == "HIGH"
        assert annotator._determine_impact("frameshift_variant") == "HIGH"
        assert annotator._determine_impact("splice_acceptor_variant") == "HIGH"

        # MODERATE impact variants
        assert annotator._determine_impact("missense_variant") == "MODERATE"

        # LOW impact variants
        assert annotator._determine_impact("synonymous_variant") == "LOW"

        # MODIFIER impact (regulatory)
        assert annotator._determine_impact("intergenic_variant") == "MODIFIER"

        annotator.close()

    def test_cache_functionality(self):
        """Test caching mechanism"""
        import tempfile
        import shutil

        # Use temporary directory for cache
        with tempfile.TemporaryDirectory() as tmpdir:
            annotator = VEPAnnotator(species="dog", cache_dir=tmpdir, use_cache=True)

            # Create a fake cached response
            variant_id = "test_variant_123"
            fake_data = [{
                "most_severe_consequence": "missense_variant",
                "gene_symbol": "KIT",
                "consequence_terms": ["missense_variant"]
            }]
            annotator._save_to_cache(variant_id, fake_data)

            # Load from cache
            loaded = annotator._load_from_cache(variant_id)
            assert loaded is not None
            assert loaded[0]["gene_symbol"] == "KIT"

            annotator.close()

    def test_context_manager(self):
        """Test using VEP annotator as context manager"""
        with VEPAnnotator(species="dog") as annotator:
            assert annotator is not None
            assert annotator.species == "dog"
        # Client should be closed after exiting context


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
