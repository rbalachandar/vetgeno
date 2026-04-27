"""
Site-specific search for veterinary oncology databases.

Provides targeted search to specific veterinary and cancer research websites.
"""

import re
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
from urllib.parse import urlencode, quote_plus
import httpx


@dataclass
class SearchResult:
    """A search result from a web search"""
    title: str
    url: str
    description: Optional[str] = None
    source: str = "unknown"  # Source website name
    relevance_score: Optional[float] = None

    def to_markdown(self) -> str:
        """Convert to markdown format"""
        lines = [
            f"### {self.title}",
            "",
            f"**Source**: [{self.source}]({self.url})",
        ]

        if self.description:
            lines.extend(["", self.description])

        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "title": self.title,
            "url": self.url,
            "description": self.description,
            "source": self.source,
            "relevance_score": self.relevance_score
        }


@dataclass
class SiteConfig:
    """Configuration for a searchable site"""
    name: str
    base_url: str
    search_path: str = ""
    query_param: str = "q"
    enabled: bool = True

    @property
    def search_url(self) -> str:
        """Get base search URL for this site"""
        if self.search_path:
            return f"{self.base_url.rstrip('/')}/{self.search_path.lstrip('/')}"
        return self.base_url.rstrip("/")


# Predefined veterinary oncology and research sites
VETERINARY_SITES = {
    "dogdc": SiteConfig(
        name="Dog Cancer Genome Database",
        base_url="https://www.dogdc.org/",
        search_path="search",
        query_param="q"
    ),
    "vet_osc": SiteConfig(
        name="Veterinary Oncology",
        base_url="https://veterinaryoncology.org/",
        search_path="search",
        query_param="s"
    ),
    "plos_vet": SiteConfig(
        name="PLOS ONE Veterinary Research",
        base_url="https://journals.plos.org/plosone/",
        search_path="search",
        query_param="q"
    ),
    "frontiers_vet": SiteConfig(
        name="Frontiers in Veterinary Science",
        base_url="https://www.frontiersin.org/journals/veterinary-science",
        search_path="search",
        query_param="search"
    ),
    "biorxiv_vet": SiteConfig(
        name="bioRxiv Veterinary Preprints",
        base_url="https://www.biorxiv.org/",
        search_path="search",
        query_param="q"
    ),
    "ncbi": SiteConfig(
        name="NCBI Databases",
        base_url="https://www.ncbi.nlm.nih.gov/",
        search_path="search",
        query_param="term"
    ),
}


class SiteSearcher:
    """
    Search specific veterinary and research websites.

    Provides targeted search to predefined veterinary oncology sites.
    """

    def __init__(
        self,
        sites: Optional[Dict[str, SiteConfig]] = None,
        timeout: int = 30
    ):
        """
        Initialize site searcher.

        Args:
            sites: Dictionary of site configurations (uses default if not provided)
            timeout: Request timeout in seconds
        """
        self.sites = sites or VETERINARY_SITES
        self.client = httpx.Client(timeout=timeout)
        self.timeout = timeout

    def search_site(
        self,
        site: str,
        query: str,
        max_results: int = 10
    ) -> List[SearchResult]:
        """
        Search a specific site.

        Args:
            site: Site name (e.g., "dogdc", "plos_vet")
            query: Search query
            max_results: Maximum number of results

        Returns:
            List of SearchResult objects

        Raises:
            ValueError: If site is not found or disabled
        """
        if site not in self.sites:
            available = ", ".join(s for s, cfg in self.sites.items() if cfg.enabled)
            raise ValueError(
                f"Unknown site '{site}'. Available sites: {available}"
            )

        site_config = self.sites[site]

        if not site_config.enabled:
            raise ValueError(f"Site '{site}' is disabled")

        # Build search URL
        search_url = self._build_search_url(site_config, query)

        try:
            response = self.client.get(search_url, follow_redirects=True)
            response.raise_for_status()

            # Parse results based on site
            return self._parse_search_results(
                response.text,
                site,
                max_results
            )

        except httpx.HTTPError as e:
            print(f"HTTP error searching {site}: {e}")
            return []
        except Exception as e:
            print(f"Error searching {site}: {e}")
            return []

    def search_all(
        self,
        query: str,
        max_results: int = 5
    ) -> Dict[str, List[SearchResult]]:
        """
        Search all enabled sites.

        Args:
            query: Search query
            max_results: Maximum results per site

        Returns:
            Dictionary mapping site names to results
        """
        results = {}

        for site_name, site_config in self.sites.items():
            if site_config.enabled:
                results[site_name] = self.search_site(site_name, query, max_results)

        return results

    def get_site_search_url(self, site: str, query: str) -> str:
        """
        Get the direct search URL for a site (user-friendly).

        Args:
            site: Site name
            query: Search query

        Returns:
            URL that the user can visit to see search results

        Example:
            >>> searcher = SiteSearcher()
            >>> url = searcher.get_site_search_url("dogdc", "mast cell tumor")
            >>> print(url)
            https://www.dogdc.org/search?q=mast+cell+tumor
        """
        if site not in self.sites:
            raise ValueError(f"Unknown site: {site}")

        site_config = self.sites[site]
        return self._build_search_url(site_config, query)

    def _build_search_url(self, site_config: SiteConfig, query: str) -> str:
        """Build search URL for a site"""
        params = {site_config.query_param: query}
        return f"{site_config.search_url}?{urlencode(params)}"

    def _parse_search_results(
        self,
        html: str,
        site: str,
        max_results: int
    ) -> List[SearchResult]:
        """
        Parse search results from HTML (simplified).

        Note: This is a simplified implementation. For production use,
        consider using a proper HTML parser or site-specific APIs.
        """
        results: List[SearchResult] = []

        # Try to extract results using simple patterns
        # In production, use BeautifulSoup or similar

        if site == "dogdc":
            results = self._parse_dogdc_results(html, max_results)
        elif site == "plos_vet":
            results = self._parse_plos_results(html, max_results)
        else:
            # Generic parsing
            results = self._parse_generic_results(html, site, max_results)

        return results[:max_results]

    def _parse_dogdc_results(self, html: str, max_results: int) -> List[SearchResult]:
        """Parse DOGDC search results"""
        results = []

        # Simplified pattern matching - in production use proper HTML parser
        # Look for common patterns in search result HTML

        # Title patterns (simplified)
        title_pattern = re.compile(r'<h\d+[^>]*>(.*?)</h\d+>', re.DOTALL)
        url_pattern = re.compile(r'href="(/[^"]+)"')

        titles = title_pattern.findall(html)
        urls = url_pattern.findall(html)

        site_config = self.sites["dogdc"]

        for i, title in enumerate(titles[:max_results]):
            # Clean HTML tags from title
            clean_title = re.sub(r'<[^>]+>', '', title).strip()

            if clean_title and i < len(urls):
                full_url = f"{site_config.base_url.rstrip('/')}{urls[i]}"

                results.append(SearchResult(
                    title=clean_title,
                    url=full_url,
                    source=site_config.name
                ))

        return results

    def _parse_plos_results(self, html: str, max_results: int) -> List[SearchResult]:
        """Parse PLOS search results"""
        results = []

        # PLOS-specific parsing
        article_pattern = re.compile(
            r'<h3[^>]*class="[^"]*title[^"]*"[^>]*>(.*?)</h3>',
            re.DOTALL
        )
        link_pattern = re.compile(r'href="([^"]+)"')

        articles = article_pattern.findall(html)

        site_config = self.sites["plos_vet"]

        for article_html in articles[:max_results]:
            # Extract title
            title_match = re.search(r'>(.*?)</a>', article_html)
            if title_match:
                title = title_match.group(1).strip()
                title = re.sub(r'<[^>]+>', '', title)

                # Extract link
                link_match = link_pattern.search(article_html)
                if link_match:
                    url = link_match.group(1)

                    results.append(SearchResult(
                        title=title,
                        url=url,
                        source=site_config.name
                    ))

        return results

    def _parse_generic_results(
        self,
        html: str,
        site: str,
        max_results: int
    ) -> List[SearchResult]:
        """Generic result parser for unknown sites"""
        results = []
        site_config = self.sites.get(site)

        if not site_config:
            return results

        # Very basic extraction
        title_pattern = re.compile(r'<title>(.*?)</title>', re.IGNORECASE)

        title_match = title_pattern.search(html)
        if title_match:
            # Return the search URL itself as a result
            # since we couldn't parse specific results
            results.append(SearchResult(
                title=f"Search results for {site}",
                url=site_config.search_url,
                description=f"Visit {site_config.name} to view results",
                source=site_config.name
            ))

        return results

    def close(self):
        """Close the HTTP client"""
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def create_site_searcher(
    sites: Optional[Dict[str, SiteConfig]] = None,
    timeout: int = 30
) -> SiteSearcher:
    """
    Factory function to create site searcher.

    Args:
        sites: Optional custom site configurations
        timeout: Request timeout in seconds

    Returns:
        Configured SiteSearcher instance
    """
    return SiteSearcher(sites=sites, timeout=timeout)
