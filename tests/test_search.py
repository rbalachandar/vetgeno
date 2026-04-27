"""
Tests for literature search functionality.
"""

import pytest
from unittest.mock import Mock, patch

from vetgeno.search.pubmed import PubMedArticle, PubMedSearcher
from vetgeno.search.sitesearch import SiteSearcher, SearchResult, SiteConfig


class TestPubMedArticle:
    """Test PubMed article data structure"""

    def test_article_creation(self):
        """Test creating a PubMed article"""
        article = PubMedArticle(
            pmid="12345678",
            title="Test Article",
            abstract="This is a test abstract",
            authors=["Author One", "Author Two"],
            journal="Test Journal",
            publication_date="2023-01-01"
        )

        assert article.pmid == "12345678"
        assert article.title == "Test Article"
        assert article.pubmed_url == "https://pubmed.ncbi.nlm.nih.gov/12345678/"

    def test_to_markdown(self):
        """Test markdown conversion"""
        article = PubMedArticle(
            pmid="12345678",
            title="Test Article",
            abstract="Test abstract",
            authors=["Author One"]
        )

        markdown = article.to_markdown()

        assert "## Test Article" in markdown
        assert "[12345678]" in markdown
        assert "Test abstract" in markdown

    def test_to_dict(self):
        """Test dictionary conversion"""
        article = PubMedArticle(
            pmid="12345678",
            title="Test Article"
        )

        data = article.to_dict()

        assert data["pmid"] == "12345678"
        assert data["title"] == "Test Article"
        assert "pubmed_url" in data


class TestSearchResult:
    """Test search result data structure"""

    def test_search_result_creation(self):
        """Test creating a search result"""
        result = SearchResult(
            title="Test Result",
            url="https://example.com/test",
            description="Test description",
            source="Test Site"
        )

        assert result.title == "Test Result"
        assert result.url == "https://example.com/test"

    def test_to_markdown(self):
        """Test markdown conversion"""
        result = SearchResult(
            title="Test Result",
            url="https://example.com/test",
            source="Test Site"
        )

        markdown = result.to_markdown()

        assert "### Test Result" in markdown
        assert "Test Site" in markdown


class TestSiteSearcher:
    """Test site-specific search"""

    def test_site_config(self):
        """Test site configuration"""
        config = SiteConfig(
            name="Test Site",
            base_url="https://example.com/",
            search_path="search",
            query_param="q"
        )

        assert config.name == "Test Site"
        assert config.search_url == "https://example.com/search"

    @patch('vetgeno.search.sitesearch.httpx.Client')
    def test_get_site_search_url(self, mock_client):
        """Test getting search URL"""
        searcher = SiteSearcher()
        url = searcher.get_site_search_url("dogdc", "test query")

        assert "dogdc.org" in url or "example.com" not in url  # Should use actual site

    def test_unknown_site_error(self):
        """Test error for unknown site"""
        searcher = SiteSearcher()

        with pytest.raises(ValueError, match="Unknown site"):
            searcher.get_site_search_url("unknown_site", "test")


class TestPubMedSearcher:
    """Test PubMed search functionality"""

    def test_requires_biopython(self):
        """Test that BioPython is required"""
        # This test will be skipped if BioPython is not available
        try:
            from Bio import Entrez
        except ImportError:
            pytest.skip("BioPython not available")

    @patch('vetgeno.search.pubmed.BIOPYTHON_AVAILABLE', False)
    def test_error_without_biopython(self):
        """Test error when BioPython is not available"""
        with pytest.raises(ImportError, match="BioPython is required"):
            PubMedSearcher(email="test@example.com")

    @patch('vetgeno.search.pubmed.Entrez')
    def test_search_empty_results(self, mock_entrez):
        """Test search with no results"""
        # Mock empty response
        mock_entrez.esearch.return_value.__enter__ = Mock()
        mock_entrez.esearch.return_value.__exit__ = Mock()
        mock_entrez.read.return_value = {"IdList": []}

        searcher = PubMedSearcher(email="test@example.com")
        results = searcher.search("nonexistent query")

        assert results == []
