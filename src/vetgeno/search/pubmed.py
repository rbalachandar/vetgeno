"""
PubMed search module using BioPython Entrez.

Provides direct access to PubMed literature search via NCBI E-utilities API.
"""

import time
import xml.etree.ElementTree as ET
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime

# BioPython Entrez for PubMed access
try:
    from Bio import Entrez
    BIOPYTHON_AVAILABLE = True
except ImportError:
    BIOPYTHON_AVAILABLE = False
    Entrez = None


@dataclass
class PubMedArticle:
    """A PubMed article record"""
    pmid: str  # PubMed ID
    title: str
    abstract: Optional[str] = None
    authors: List[str] = field(default_factory=list)
    journal: Optional[str] = None
    publication_date: Optional[str] = None
    doi: Optional[str] = None
    keywords: List[str] = field(default_factory=list)

    # Additional metadata
    pubmed_url: str = field(init=False)
    citation: str = field(init=False)

    def __post_init__(self):
        """Generate derived fields"""
        self.pubmed_url = f"https://pubmed.ncbi.nlm.nih.gov/{self.pmid}/"
        self.citation = self._generate_citation()

    def _generate_citation(self) -> str:
        """Generate simple citation"""
        if self.authors:
            authors_str = ", ".join(self.authors[:3])
            if len(self.authors) > 3:
                authors_str += " et al."
        else:
            authors_str = "Unknown"

        year = self.publication_date[:4] if self.publication_date else "n.d."
        journal = self.journal or "Unknown Journal"

        return f"{authors_str} ({year}). {self.title}. {journal}."

    def to_markdown(self) -> str:
        """Convert to markdown format"""
        lines = [
            f"## {self.title}",
            "",
            f"**PMID**: [{self.pmid}]({self.pubmed_url})",
        ]

        if self.authors:
            lines.append(f"**Authors**: {', '.join(self.authors)}")

        if self.journal:
            lines.append(f"**Journal**: {self.journal}")

        if self.publication_date:
            lines.append(f"**Published**: {self.publication_date}")

        if self.doi:
            lines.append(f"**DOI**: {self.doi}")

        if self.abstract:
            lines.extend(["", "**Abstract**", "", self.abstract])

        if self.keywords:
            lines.extend(["", "**Keywords**", ", ".join(self.keywords)])

        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "pmid": self.pmid,
            "title": self.title,
            "abstract": self.abstract,
            "authors": self.authors,
            "journal": self.journal,
            "publication_date": self.publication_date,
            "doi": self.doi,
            "keywords": self.keywords,
            "pubmed_url": self.pubmed_url,
            "citation": self.citation
        }


class PubMedSearcher:
    """
    Search PubMed using BioPython Entrez.

    Requires BioPython to be installed.
    """

    def __init__(
        self,
        email: str,
        api_key: Optional[str] = None,
        max_results: int = 20,
        tool_name: str = "vetgeno"
    ):
        """
        Initialize PubMed searcher.

        Args:
            email: Email address (required by PubMed)
            api_key: Optional NCBI API key (increases rate limits)
            max_results: Default maximum number of results
            tool_name: Tool name for API requests

        Raises:
            ImportError: If BioPython is not available
        """
        if not BIOPYTHON_AVAILABLE:
            raise ImportError(
                "BioPython is required for PubMed search. "
                "Install with: pip install biopython"
            )

        self.email = email
        self.api_key = api_key
        self.max_results = max_results
        self.tool_name = tool_name

        # Configure Entrez
        Entrez.email = email
        Entrez.tool = tool_name
        if api_key:
            Entrez.api_key = api_key

    def search(
        self,
        query: str,
        max_results: Optional[int] = None,
        species: Optional[str] = None,
        publication_year: Optional[int] = None
    ) -> List[PubMedArticle]:
        """
        Search PubMed for articles.

        Args:
            query: Search query (uses PubMed search syntax)
            max_results: Maximum number of results (uses default if not specified)
            species: Optional species filter (e.g., "dogs", "cats")
            publication_year: Optional publication year filter

        Returns:
            List of PubMedArticle objects

        Example:
            >>> searcher = PubMedSearcher(email="user@example.com")
            >>> articles = searcher.search("KIT mutation mast cell tumor dog")
        """
        if not BIOPYTHON_AVAILABLE:
            raise ImportError("BioPython is required for PubMed search")

        # Build search query
        search_query = self._build_query(query, species, publication_year)

        # Search PubMed
        try:
            handle = Entrez.esearch(
                db="pubmed",
                term=search_query,
                retmax=max_results or self.max_results,
                sort="relevance"
            )
            record = Entrez.read(handle)
            handle.close()

            pmids = record.get("IdList", [])

            if not pmids:
                return []

            # Fetch article details
            articles = self.fetch_articles(pmids)

            return articles

        except Exception as e:
            print(f"PubMed search error: {e}")
            return []

    def fetch_articles(self, pmids: List[str]) -> List[PubMedArticle]:
        """
        Fetch detailed article information for given PMIDs.

        Args:
            pmids: List of PubMed IDs

        Returns:
            List of PubMedArticle objects
        """
        if not pmids:
            return []

        articles = []

        try:
            # Fetch in batch
            handle = Entrez.efetch(
                db="pubmed",
                id=",".join(pmids),
                rettype="medline",
                retmode="xml"
            )

            records = Entrez.read(handle)
            handle.close()

            # Parse each article
            for record in records.get("PubmedArticle", []):
                article = self._parse_article(record)
                if article:
                    articles.append(article)

            # Small delay to be respectful to the API
            time.sleep(0.34)  # NCBI requests max 3 requests/second without API key

            return articles

        except Exception as e:
            print(f"Error fetching articles: {e}")
            return []

    def fetch_by_pmid(self, pmid: str) -> Optional[PubMedArticle]:
        """
        Fetch a single article by PMID.

        Args:
            pmid: PubMed ID

        Returns:
            PubMedArticle object or None if not found
        """
        articles = self.fetch_articles([pmid])
        return articles[0] if articles else None

    def _build_query(
        self,
        query: str,
        species: Optional[str] = None,
        publication_year: Optional[int] = None
    ) -> str:
        """Build PubMed search query with filters"""
        search_terms = [query]

        # Add species filter
        if species:
            species_map = {
                "dog": "dog OR dogs OR canine",
                "cat": "cat OR cats OR feline",
                "horse": "horse OR horses OR equine",
                "cow": "cow OR cows OR bovine OR cattle",
                "sheep": "sheep OR sheep OR ovine",
                "pig": "pig OR pigs OR porcine OR swine",
            }
            species_term = species_map.get(species.lower(), species)
            search_terms.append(f"({species_term})")

        # Add year filter
        if publication_year:
            search_terms.append(f"{publication_year}[PDAT]")

        # Combine terms
        if len(search_terms) == 1:
            return search_terms[0]

        return " AND ".join(f"({term})" for term in search_terms)

    def _parse_article(self, record: Dict[str, Any]) -> Optional[PubMedArticle]:
        """Parse PubMed article record"""
        try:
            medline = record.get("MedlineCitation", {})
            article_data = medline.get("Article", {})

            # Basic fields
            pmid = str(medline.get("PMID", ""))
            title = article_data.get("ArticleTitle", "")

            if not pmid or not title:
                return None

            # Authors
            authors = []
            for author in article_data.get("AuthorList", []):
                if "LastName" in author and "ForeName" in author:
                    authors.append(f"{author['ForeName']} {author['LastName']}")
                elif "LastName" in author and "Initials" in author:
                    authors.append(f"{author['Initials']} {author['LastName']}")

            # Journal
            journal_info = article_data.get("Journal", {})
            journal = journal_info.get("Title", "")
            pub_date = self._parse_publication_date(journal_info.get("JournalIssue", {}))

            # Abstract
            abstract_text = None
            abstract_data = article_data.get("Abstract", {})
            if abstract_data and "AbstractText" in abstract_data:
                abstract_parts = abstract_data["AbstractText"]
                if isinstance(abstract_parts, list):
                    abstract_text = " ".join(str(p) for p in abstract_parts)
                else:
                    abstract_text = str(abstract_parts)

            # Keywords
            keywords = []
            keyword_list = medline.get("KeywordList", [])
            if keyword_list:
                for kw in keyword_list[0] if isinstance(keyword_list[0], list) else keyword_list:
                    keywords.append(str(kw))

            # DOI
            doi = None
            for aid in article_data.get("ArticleIdList", []):
                if aid.attributes.get("IdType") == "doi":
                    doi = str(aid)
                    break

            return PubMedArticle(
                pmid=pmid,
                title=title,
                abstract=abstract_text,
                authors=authors,
                journal=journal,
                publication_date=pub_date,
                doi=doi,
                keywords=keywords
            )

        except Exception as e:
            print(f"Error parsing article: {e}")
            return None

    def _parse_publication_date(self, issue: Dict[str, Any]) -> Optional[str]:
        """Parse publication date from journal issue"""
        pub_date = issue.get("PubDate", {})

        if "Year" in pub_date:
            year = pub_date["Year"]
            month = pub_date.get("Month", "")
            day = pub_date.get("Day", "")

            if month and day:
                return f"{year}-{month}-{day}"
            elif month:
                return f"{year}-{month}"
            return year

        return None


def create_pubmed_searcher(
    email: str,
    api_key: Optional[str] = None,
    max_results: int = 20
) -> PubMedSearcher:
    """
    Factory function to create PubMed searcher.

    Args:
        email: Email address (required by PubMed)
        api_key: Optional NCBI API key
        max_results: Default maximum number of results

    Returns:
        Configured PubMedSearcher instance

    Raises:
        ImportError: If BioPython is not available
    """
    return PubMedSearcher(
        email=email,
        api_key=api_key,
        max_results=max_results
    )
