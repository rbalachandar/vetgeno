"""
Configuration management for VetGeno.

Uses Pydantic Settings for type-safe configuration with environment variable support.
"""

import os
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field

import yaml
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class LLMConfig(BaseModel):
    """LLM configuration"""
    provider: str = "openrouter"  # openrouter (free Nemotron), glm, anthropic, openai
    model: str = "nvidia/nemotron-3-super-120b-a12b:free"  # Free model on OpenRouter
    api_key_env: str = "OPENROUTER_API_KEY"
    api_key: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 4000


class PubMedConfig(BaseModel):
    """PubMed search configuration"""
    email: str = ""  # Required by PubMed
    api_key: Optional[str] = None
    api_key_env: Optional[str] = None
    max_results: int = 20
    timeout: int = 30


class SiteConfig(BaseModel):
    """Individual site configuration"""
    base_url: str
    enabled: bool = True


class SearchConfig(BaseModel):
    """Knowledge search configuration"""
    pubmed: PubMedConfig = field(default_factory=PubMedConfig)
    sites: Dict[str, SiteConfig] = field(default_factory=dict)


class GenomeConfig(BaseModel):
    """Reference genome configuration"""
    url: Optional[str] = None
    path: Optional[str] = None


class GenomicsConfig(BaseModel):
    """Genomic analysis configuration"""
    reference_genomes: Dict[str, GenomeConfig] = field(default_factory=dict)


class AdvancedConfig(BaseModel):
    """Advanced features configuration"""
    use_llamaindex: bool = False


class VetgenoConfig(BaseModel):
    """Main VetGeno configuration"""
    llm: LLMConfig = field(default_factory=LLMConfig)
    search: SearchConfig = field(default_factory=SearchConfig)
    genomics: GenomicsConfig = field(default_factory=GenomicsConfig)
    advanced: AdvancedConfig = field(default_factory=AdvancedConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> "VetgenoConfig":
        """Load configuration from YAML file with validation"""
        try:
            with open(path, "r") as f:
                data = yaml.safe_load(f) or {}
            config = cls.model_validate(data)

            # Validate critical fields
            if not config.llm.provider:
                raise ValueError("Configuration error: 'llm.provider' is required")

            if not config.llm.api_key_env and not config.llm.api_key:
                raise ValueError("Configuration error: Either 'llm.api_key_env' or 'llm.api_key' must be set")

            return config

        except FileNotFoundError:
            # Return default config if file doesn't exist
            return cls()
        except Exception as e:
            raise ValueError(f"Failed to load configuration from {path}: {e}")

    def to_yaml(self, path: str | Path) -> None:
        """Save configuration to YAML file"""
        with open(path, "w") as f:
            yaml.dump(
                self.model_dump(mode="json", exclude_none=True),
                f,
                default_flow_style=False,
                sort_keys=False
            )


def _get_default_config_path() -> Path:
    """Get default configuration file path"""
    config_dir = Path.home() / ".vetgeno"
    config_dir.mkdir(exist_ok=True)
    return config_dir / "config.yaml"


def _load_config() -> VetgenoConfig:
    """Load configuration from file or use defaults"""
    config_path = os.getenv("VETGENO_CONFIG")
    if not config_path:
        config_path = _get_default_config_path()

    if Path(config_path).exists():
        try:
            return VetgenoConfig.from_yaml(config_path)
        except Exception as e:
            logger.warning(f"Failed to load config from {config_path}: {e}")

    # Return default configuration
    config = VetgenoConfig()

    # Set up default sites
    config.search.sites = {
        "dogdc": SiteConfig(base_url="https://www.dogdc.org/"),
        "vet_osc": SiteConfig(base_url="https://veterinaryoncology.org/"),
        "plos_vet": SiteConfig(base_url="https://journals.plos.org/plosone/"),
    }

    # Set up default reference genomes
    config.genomics.reference_genomes = {
        "dog": GenomeConfig(
            url="https://ftp.ncbi.nlm.nih.gov/genomes/refseq/canis_lupus_familiaris/",
            path=str(Path.home() / ".vetgeno" / "genomes" / "canfam3.fa")
        ),
        "cat": GenomeConfig(
            url="https://ftp.ncbi.nlm.nih.gov/genomes/refseq/felis_catus/",
            path=str(Path.home() / ".vetgeno" / "genomes" / "felcatus.fa")
        ),
    }

    return config


# Global settings instance
_settings: Optional[VetgenoConfig] = None


def get_settings() -> VetgenoConfig:
    """Get global settings instance"""
    global _settings
    if _settings is None:
        _settings = _load_config()
    return _settings


def reload_settings() -> VetgenoConfig:
    """Reload settings from file"""
    global _settings
    _settings = None
    return get_settings()


# Convenience access
settings = get_settings
