"""
LLM integration module for genomic interpretation and report synthesis.
"""

from vetgeno.llm.client import LLMClient, LLMMessage, LLMResponse, create_llm_client

__all__ = [
    "LLMClient",
    "LLMMessage",
    "LLMResponse",
    "create_llm_client",
]
