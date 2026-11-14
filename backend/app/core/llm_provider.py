import logging
from typing import Dict, Any, List, Optional, Protocol
from backend.app.core.config import settings

logger = logging.getLogger(__name__)

class LLMResponse:
    def __init__(
        self,
        content: str,
        provider: str,
        is_mock: bool = False,
        bullets: Optional[List[str]] = None,
        raw_error: Optional[str] = None,
    ):
        self.content = content
        self.provider = provider
        self.is_mock = is_mock
        self.bullets = bullets or []
        self.raw_error = raw_error

    def to_dict(self) -> Dict[str, Any]:
        res = {
            "content": self.content,
            "provider": self.provider,
            "is_mock": self.is_mock,
        }
        if self.bullets:
            res["bullets"] = self.bullets
        if self.raw_error:
            res["error"] = self.raw_error
        if self.is_mock:
            res["notice"] = "[LOCAL DEVELOPMENT MOCK] Generated deterministically without external AI API."
        return res

class BaseLLMProvider(Protocol):
    provider_name: str
    is_mock: bool

    def summarize(self, title: str, domain: str, text: str) -> LLMResponse:
        ...

    def explain(self, selection: str, page_title: str) -> LLMResponse:
        ...

    def chat(self, prompt: str, context: str) -> LLMResponse:
        ...

class MockLLMProvider:
    """
    Deterministic Mock LLM Provider for local development and offline testing.
    Explicitly labels all outputs as mock responses with zero fabricated AI claims.
    """
    provider_name = "mock"
    is_mock = True

    def summarize(self, title: str, domain: str, text: str) -> LLMResponse:
        words = len(text.split()) if text else 0
        bullets = [
            f"Active page context: '{title.strip()}' on domain {domain}.",
            f"Extracted {words} words across readable structural sections.",
            f"Content excerpt: {text[:150].strip()}...",
        ]
        content = (
            f"### [Mock] Page Summary: {title}\n"
            f"- **Domain:** `{domain}` (~{words} words)\n"
            + "\n".join(f"- {b}" for b in bullets)
        )
        return LLMResponse(content=content, provider="mock", is_mock=True, bullets=bullets)

    def explain(self, selection: str, page_title: str) -> LLMResponse:
        content = (
            f"[Mock Explanation] Selected snippet: \"{selection.strip()}\"\n\n"
            f"In the context of '{page_title}', this passage represents key structural content "
            f"extracted via the Nexus content script parser."
        )
        return LLMResponse(content=content, provider="mock", is_mock=True)

    def chat(self, prompt: str, context: str) -> LLMResponse:
        content = (
            f"[Mock Assistant] Received your query: '{prompt}'.\n"
            f"Active page context contains {len(context.split())} words. "
            f"Configure GEMINI_API_KEY or OPENAI_API_KEY in .env to enable live generative AI responses."
        )
        return LLMResponse(content=content, provider="mock", is_mock=True)

class GeminiLLMProvider:
    """
    Real Google Gemini provider.
    Activated only when GEMINI_API_KEY is configured.
    """
    provider_name = "gemini"
    is_mock = False

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.GEMINI_API_KEY
        if not self.api_key or not self.api_key.strip():
            logger.warning("[Nexus AI] GEMINI_API_KEY not configured. Falling back to MockLLMProvider.")
            self._fallback = MockLLMProvider()
        else:
            self._fallback = None

    def summarize(self, title: str, domain: str, text: str) -> LLMResponse:
        if self._fallback:
            resp = self._fallback.summarize(title, domain, text)
            resp.raw_error = "GEMINI_API_KEY is not configured; served via fallback mock provider."
            return resp

        # Real Gemini API call (via httpx to ensure zero missing SDK issues)
        try:
            import httpx
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={self.api_key}"
            prompt = f"Summarize the following webpage concisely in 3 bullet points:\nTitle: {title}\nDomain: {domain}\nContent:\n{text[:12000]}"
            payload = {"contents": [{"parts": [{"text": prompt}]}]}
            
            with httpx.Client(timeout=15.0) as client:
                res = client.post(url, json=payload)
                if res.status_code == 200:
                    data = res.json()
                    summary_text = data["candidates"][0]["content"]["parts"][0]["text"]
                    bullets = [line.strip("- *").strip() for line in summary_text.split("\n") if line.strip().startswith(("-", "*"))]
                    return LLMResponse(content=summary_text, provider="gemini", is_mock=False, bullets=bullets or [summary_text[:120]])
                else:
                    logger.error(f"[Nexus AI] Gemini API error: {res.status_code} - {res.text}")
                    return LLMResponse(
                        content="Failed to generate Gemini summary due to API error.",
                        provider="gemini",
                        is_mock=False,
                        raw_error=f"Gemini API returned HTTP {res.status_code}: {res.text[:200]}"
                    )
        except Exception as e:
            logger.error(f"[Nexus AI] Gemini invocation failed: {e}")
            return LLMResponse(
                content="Gemini API invocation failed.",
                provider="gemini",
                is_mock=False,
                raw_error=str(e)
            )

    def explain(self, selection: str, page_title: str) -> LLMResponse:
        if self._fallback:
            resp = self._fallback.explain(selection, page_title)
            resp.raw_error = "GEMINI_API_KEY is not configured; served via fallback mock provider."
            return resp

        try:
            import httpx
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={self.api_key}"
            prompt = f"Explain the following selected text from the page '{page_title}' clearly in 2 concise sentences:\n\"{selection}\""
            payload = {"contents": [{"parts": [{"text": prompt}]}]}
            
            with httpx.Client(timeout=15.0) as client:
                res = client.post(url, json=payload)
                if res.status_code == 200:
                    data = res.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    return LLMResponse(content=text, provider="gemini", is_mock=False)
                else:
                    return LLMResponse(content="Gemini API error during explanation.", provider="gemini", raw_error=res.text[:200])
        except Exception as e:
            return LLMResponse(content="Gemini invocation failed.", provider="gemini", raw_error=str(e))

    def chat(self, prompt: str, context: str) -> LLMResponse:
        if self._fallback:
            resp = self._fallback.chat(prompt, context)
            resp.raw_error = "GEMINI_API_KEY is not configured; served via fallback mock provider."
            return resp

        try:
            import httpx
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={self.api_key}"
            full_prompt = f"Context from current webpage:\n{context[:10000]}\n\nUser Question: {prompt}\nAnswer directly based on context."
            payload = {"contents": [{"parts": [{"text": full_prompt}]}]}
            
            with httpx.Client(timeout=15.0) as client:
                res = client.post(url, json=payload)
                if res.status_code == 200:
                    data = res.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    return LLMResponse(content=text, provider="gemini", is_mock=False)
                else:
                    return LLMResponse(content="Gemini API error during chat.", provider="gemini", raw_error=res.text[:200])
        except Exception as e:
            return LLMResponse(content="Gemini invocation failed.", provider="gemini", raw_error=str(e))

class OpenAILLMProvider:
    """
    Real OpenAI provider (or OpenAI-compatible endpoints).
    Activated only when OPENAI_API_KEY is configured.
    """
    provider_name = "openai"
    is_mock = False

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.OPENAI_API_KEY
        if not self.api_key or not self.api_key.strip():
            logger.warning("[Nexus AI] OPENAI_API_KEY not configured. Falling back to MockLLMProvider.")
            self._fallback = MockLLMProvider()
        else:
            self._fallback = None

    def summarize(self, title: str, domain: str, text: str) -> LLMResponse:
        if self._fallback:
            resp = self._fallback.summarize(title, domain, text)
            resp.raw_error = "OPENAI_API_KEY is not configured; served via fallback mock provider."
            return resp

        try:
            import httpx
            url = "https://api.openai.com/v1/chat/completions"
            headers = {"Authorization": f"Bearer {self.api_key}"}
            payload = {
                "model": "gpt-4o-mini",
                "messages": [
                    {"role": "system", "content": "You are a browser assistant that summarizes webpages concisely in 3 bullets."},
                    {"role": "user", "content": f"Title: {title}\nDomain: {domain}\nContent:\n{text[:12000]}"}
                ],
                "temperature": 0.3
            }
            with httpx.Client(timeout=15.0) as client:
                res = client.post(url, json=payload, headers=headers)
                if res.status_code == 200:
                    data = res.json()
                    summary_text = data["choices"][0]["message"]["content"]
                    bullets = [line.strip("- *").strip() for line in summary_text.split("\n") if line.strip().startswith(("-", "*"))]
                    return LLMResponse(content=summary_text, provider="openai", is_mock=False, bullets=bullets or [summary_text[:120]])
                else:
                    return LLMResponse(content="OpenAI API error during summary.", provider="openai", raw_error=res.text[:200])
        except Exception as e:
            return LLMResponse(content="OpenAI invocation failed.", provider="openai", raw_error=str(e))

    def explain(self, selection: str, page_title: str) -> LLMResponse:
        if self._fallback:
            resp = self._fallback.explain(selection, page_title)
            resp.raw_error = "OPENAI_API_KEY is not configured; served via fallback mock provider."
            return resp

        try:
            import httpx
            url = "https://api.openai.com/v1/chat/completions"
            headers = {"Authorization": f"Bearer {self.api_key}"}
            payload = {
                "model": "gpt-4o-mini",
                "messages": [
                    {"role": "system", "content": "Explain the selected passage concisely in 2 sentences in context of the active page."},
                    {"role": "user", "content": f"Page Title: {page_title}\nSelected Text: \"{selection}\""}
                ],
                "temperature": 0.3
            }
            with httpx.Client(timeout=15.0) as client:
                res = client.post(url, json=payload, headers=headers)
                if res.status_code == 200:
                    text = res.json()["choices"][0]["message"]["content"]
                    return LLMResponse(content=text, provider="openai", is_mock=False)
                else:
                    return LLMResponse(content="OpenAI API error during explanation.", provider="openai", raw_error=res.text[:200])
        except Exception as e:
            return LLMResponse(content="OpenAI invocation failed.", provider="openai", raw_error=str(e))

    def chat(self, prompt: str, context: str) -> LLMResponse:
        if self._fallback:
            resp = self._fallback.chat(prompt, context)
            resp.raw_error = "OPENAI_API_KEY is not configured; served via fallback mock provider."
            return resp

        try:
            import httpx
            url = "https://api.openai.com/v1/chat/completions"
            headers = {"Authorization": f"Bearer {self.api_key}"}
            payload = {
                "model": "gpt-4o-mini",
                "messages": [
                    {"role": "system", "content": "Answer the user question directly using the provided webpage context."},
                    {"role": "user", "content": f"Context:\n{context[:10000]}\n\nQuestion: {prompt}"}
                ],
                "temperature": 0.3
            }
            with httpx.Client(timeout=15.0) as client:
                res = client.post(url, json=payload, headers=headers)
                if res.status_code == 200:
                    text = res.json()["choices"][0]["message"]["content"]
                    return LLMResponse(content=text, provider="openai", is_mock=False)
                else:
                    return LLMResponse(content="OpenAI API error during chat.", provider="openai", raw_error=res.text[:200])
        except Exception as e:
            return LLMResponse(content="OpenAI invocation failed.", provider="openai", raw_error=str(e))

def get_llm_provider(name: Optional[str] = None) -> BaseLLMProvider:
    """
    Factory function resolving configured LLM Provider.
    Defaults safely to MockLLMProvider when no API keys are present.
    """
    provider_type = (name or settings.AI_PROVIDER).lower()
    
    if provider_type == "gemini":
        return GeminiLLMProvider()
    elif provider_type == "openai":
        return OpenAILLMProvider()
    return MockLLMProvider()
