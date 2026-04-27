"""
LLM Client for VetGeno - Multi-provider AI model client.

Supports:
- Anthropic Claude (default)
- OpenAI GPT models
- Any OpenAI-compatible API
- Zhipu AI GLM models
"""

import os
import time
import threading
import atexit
import logging
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field

import httpx

logger = logging.getLogger(__name__)


@dataclass
class LLMMessage:
    """LLM message"""
    role: str  # system, user, assistant
    content: str

    def to_dict(self) -> Dict[str, str]:
        """Convert to dictionary format"""
        return {"role": self.role, "content": self.content}


@dataclass
class LLMResponse:
    """LLM response"""
    content: str
    model: str
    provider: str
    usage: Dict[str, int] = field(default_factory=dict)
    raw_response: Optional[Dict[str, Any]] = None


class LLMClient:
    """
    Unified LLM client supporting multiple backends.

    Supports Anthropic Claude, OpenAI GPT, Zhipu AI GLM,
    and any OpenAI-compatible API.
    """

    # Class-level rate limiting for providers with strict limits
    _glm_lock = threading.Lock()
    _last_glm_call = 0
    # GLM-4.7-Flash free tier has very strict rate limits (~1 req/sec)
    # Default: 4 seconds between requests. Increase if hitting 429 errors:
    # export GLM_RATE_LIMIT_DELAY="6.0"  # for 1 req/6sec (very conservative)
    _glm_min_delay = float(os.getenv("GLM_RATE_LIMIT_DELAY", "4.0"))

    # Anthropic also has rate limits
    _anthropic_lock = threading.Lock()
    _last_anthropic_call = 0
    _anthropic_min_delay = float(os.getenv("ANTHROPIC_RATE_LIMIT_DELAY", "1.0"))

    def __init__(
        self,
        provider: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None
    ):
        """
        Initialize LLM client.

        Args:
            provider: 'openrouter', 'glm', 'anthropic', 'openai', or custom
            api_key: API key (reads from env if not provided)
            model: Model name
            base_url: Custom base URL for OpenAI-compatible APIs
        """
        self.provider = provider or os.getenv("LLM_PROVIDER", "openrouter")
        self.api_key = api_key or self._get_default_api_key()
        self.model = model or self._get_default_model()
        self.base_url = base_url or os.getenv("LLM_BASE_URL") or self._get_default_base_url()

        # Longer timeout for API calls
        self.client = httpx.Client(timeout=120.0)

        # Register cleanup on exit
        atexit.register(self.close)

    def _get_default_api_key(self) -> str:
        """Get default API key from environment"""
        if self.provider == "anthropic":
            return os.getenv("ANTHROPIC_API_KEY", "")
        elif self.provider == "openai":
            return os.getenv("OPENAI_API_KEY", "")
        elif self.provider == "glm":
            return os.getenv("ZHIPU_API_KEY", "")
        elif self.provider == "openrouter":
            return os.getenv("OPENROUTER_API_KEY", "")
        return os.getenv("LLM_API_KEY", "")

    def _get_default_model(self) -> str:
        """Get default model for provider"""
        if self.provider == "anthropic":
            return os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
        elif self.provider == "openai":
            return os.getenv("OPENAI_MODEL", "gpt-4o")
        elif self.provider == "glm":
            return os.getenv("GLM_MODEL", "glm-4.7-flash")
        elif self.provider == "openrouter":
            return os.getenv("OPENROUTER_MODEL", "nvidia/nemotron-3-super-120b-a12b:free")
        return os.getenv("LLM_MODEL", "gpt-4o")

    def _get_default_base_url(self) -> Optional[str]:
        """Get default base URL for provider"""
        if self.provider == "anthropic":
            return "https://api.anthropic.com/v1"
        elif self.provider == "openai":
            return "https://api.openai.com/v1"
        elif self.provider == "glm":
            return "https://api.z.ai/api/paas/v4"
        elif self.provider == "openrouter":
            return "https://openrouter.ai/api/v1"
        return None

    def chat(
        self,
        messages: List[LLMMessage],
        temperature: float = 0.7,
        max_tokens: int = 4000,
        **kwargs
    ) -> LLMResponse:
        """
        Send chat completion request.

        Args:
            messages: List of message objects
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            **kwargs: Additional parameters

        Returns:
            LLMResponse with content and metadata
        """
        if self.provider == "anthropic":
            return self._chat_anthropic(messages, temperature, max_tokens, **kwargs)
        elif self.provider == "glm":
            return self._chat_glm(messages, temperature, max_tokens, **kwargs)
        elif self.provider == "openrouter":
            return self._chat_openai_compat(messages, temperature, max_tokens, **kwargs)
        else:
            return self._chat_openai_compat(messages, temperature, max_tokens, **kwargs)

    def _chat_anthropic(
        self,
        messages: List[LLMMessage],
        temperature: float,
        max_tokens: int,
        **kwargs
    ) -> LLMResponse:
        """Chat with Anthropic Claude API"""
        with LLMClient._anthropic_lock:
            # Rate limiting
            now = time.time()
            time_since_last = now - LLMClient._last_anthropic_call
            if time_since_last < LLMClient._anthropic_min_delay:
                time.sleep(LLMClient._anthropic_min_delay - time_since_last)

            url = f"{self.base_url}/messages"

            # Anthropic requires system message to be separate
            system_message = ""
            user_messages = []

            for msg in messages:
                if msg.role == "system":
                    system_message = msg.content
                else:
                    user_messages.append(msg.to_dict())

            headers = {
                "x-api-key": self.api_key,
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01"
            }

            payload = {
                "model": self.model,
                "messages": user_messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
                **kwargs
            }

            if system_message:
                payload["system"] = system_message

            response = self.client.post(url, headers=headers, json=payload)
            response.raise_for_status()

            data = response.json()

            # Update last call time only on success
            LLMClient._last_anthropic_call = time.time()

            return LLMResponse(
                content=data["content"][0]["text"],
                model=data.get("model", self.model),
                provider="anthropic",
                usage=data.get("usage", {}),
                raw_response=data
            )

    def _chat_glm(
        self,
        messages: List[Dict],
        temperature: float,
        max_tokens: int,
        **kwargs
    ) -> LLMResponse:
        """Chat with Zhipu AI GLM - with rate limiting"""
        with LLMClient._glm_lock:
            max_retries = 5
            base_delay = 6.0

            # Debug logging
            debug = os.getenv("DEBUG_GLM_RATE_LIMIT", "").lower() == "true"

            for attempt in range(max_retries):
                # Wait for minimum delay since last REQUEST START (not end)
                now = time.time()
                time_since_last = now - LLMClient._last_glm_call
                required_delay = LLMClient._glm_min_delay

                # Add jitter to avoid synchronized requests
                import random
                jitter = random.uniform(0.8, 1.2)
                required_delay *= jitter

                if debug:
                    logger.debug(f"[GLM] Time since last request: {time_since_last:.2f}s, required: {required_delay:.2f}s")

                if time_since_last < required_delay:
                    sleep_time = required_delay - time_since_last
                    if debug:
                        logger.debug(f"[GLM] Sleeping {sleep_time:.2f}s...")
                    time.sleep(sleep_time)

                # Mark request start time BEFORE sending (rate limit counters use start time)
                request_start = time.time()
                LLMClient._last_glm_call = request_start  # Update immediately

                if debug:
                    logger.debug(f"[GLM] Sending request (attempt {attempt + 1}/{max_retries})")

                url = f"{self.base_url}/chat/completions"

                headers = {
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                }

                payload = {
                    "model": self.model,
                    "messages": [m.to_dict() if isinstance(m, LLMMessage) else m for m in messages],
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    **kwargs
                }

                response = self.client.post(url, headers=headers, json=payload)

                # Handle rate limiting (429) with exponential backoff
                if response.status_code == 429:
                    if attempt < max_retries - 1:
                        # Longer backoff: 6s, 12s, 24s, 48s, 96s
                        delay = base_delay * (2 ** attempt)
                        logger.warning(f"[GLM] 429 error - waiting {delay:.1f}s before retry (attempt {attempt + 1}/{max_retries})")
                        logger.info("[GLM] This may be from previous API activity. Try waiting 1-2 minutes.")
                        time.sleep(delay)
                        # After waiting, update _last_glm_call to now
                        LLMClient._last_glm_call = time.time()
                        continue
                    else:
                        raise Exception(f"Rate limit exceeded after {max_retries} retries. Your API key may be rate-limited from recent activity.")

                response.raise_for_status()
                data = response.json()

                if debug:
                    logger.debug(f"[GLM] Request successful")

                return LLMResponse(
                    content=data["choices"][0]["message"]["content"],
                    model=data.get("model", self.model),
                    provider="glm",
                    usage=data.get("usage", {}),
                    raw_response=data
                )

    def _chat_openai_compat(
        self,
        messages: List[LLMMessage],
        temperature: float,
        max_tokens: int,
        **kwargs
    ) -> LLMResponse:
        """Chat with OpenAI-compatible API"""
        url = f"{self.base_url}/chat/completions"

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.model,
            "messages": [m.to_dict() for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
            **kwargs
        }

        response = self.client.post(url, headers=headers, json=payload)
        response.raise_for_status()

        data = response.json()

        # Handle error responses (even with 200 status, some APIs return errors)
        if "error" in data:
            error_info = data["error"]
            error_msg = error_info.get("message", str(error_info))
            raise Exception(f"API returned error: {error_msg}")

        # Check for expected structure
        if "choices" not in data:
            raise Exception(f"API response missing 'choices'. Response: {data}")

        return LLMResponse(
            content=data["choices"][0]["message"]["content"],
            model=data.get("model", self.model),
            provider=self.provider,
            usage=data.get("usage", {}),
            raw_response=data
        )

    def query(self, prompt: str, context: str = "", system_prompt: str = "") -> str:
        """
        Simple query interface.

        Args:
            prompt: The user question/prompt
            context: Optional context (as system message)
            system_prompt: Optional system prompt (overrides context)

        Returns:
            Response text
        """
        messages = []

        # Use explicit system_prompt if provided, otherwise use context
        sys_msg = system_prompt if system_prompt else (f"Context: {context}" if context else "")
        if sys_msg:
            messages.append(LLMMessage(role="system", content=sys_msg))

        messages.append(LLMMessage(role="user", content=prompt))

        response = self.chat(messages)
        return response.content

    def query_with_system(self, user_prompt: str, system_prompt: str) -> str:
        """
        Query with explicit system and user prompts.

        Args:
            user_prompt: The user message
            system_prompt: The system message

        Returns:
            Response text
        """
        messages = [
            LLMMessage(role="system", content=system_prompt),
            LLMMessage(role="user", content=user_prompt)
        ]

        response = self.chat(messages)
        return response.content

    def close(self):
        """Close the HTTP client"""
        try:
            if hasattr(self, 'client') and self.client:
                self.client.close()
        except Exception:
            pass  # Ignore errors during cleanup

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def __del__(self):
        """Ensure resources are cleaned up"""
        self.close()


def create_llm_client(**kwargs) -> LLMClient:
    """
    Factory function to create LLM client.

    Reads configuration from environment variables:
    - LLM_PROVIDER: anthropic, openai, glm, or custom (default: glm)
    - ZHIPU_API_KEY: API key for Zhipu AI GLM
    - ANTHROPIC_API_KEY: API key for Anthropic Claude
    - OPENAI_API_KEY: API key for OpenAI
    - GLM_MODEL: Model name for GLM (default: glm-4.7-flash)
    - LLM_MODEL: Default model name
    - LLM_BASE_URL: Custom base URL

    Returns:
        Configured LLMClient instance

    Example:
        >>> # Use GLM-4.7-Flash (default)
        >>> client = create_llm_client()
        >>>
        >>> # Use custom model
        >>> client = create_llm_client(provider="glm", model="glm-4-plus")
    """
    return LLMClient(**kwargs)
