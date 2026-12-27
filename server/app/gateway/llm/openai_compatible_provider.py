import requests

from app.gateway.llm.llm_provider import LLMProvider
from app.model.llm.tutor_chat import ChatRole
from app.module.logging_module import logger


class OpenAICompatibleProvider(LLMProvider):
    def __init__(
        self,
        name: str,
        base_url: str,
        model: str,
        temperature: float,
        timeout: int,
        api_key: str | None = None,
        chat_template_kwargs: dict[str, object] | None = None,
    ):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.timeout = timeout
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.chat_template_kwargs = chat_template_kwargs

    def generate(self, prompt: str, system_prompt: str, max_tokens: int) -> str | None:
        return self.chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": ChatRole.USER, "content": prompt},
            ],
            max_tokens,
        )

    def chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int,
        *,
        temperature: float | None = None,
    ) -> str | None:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if self.chat_template_kwargs is not None:
            payload["chat_template_kwargs"] = self.chat_template_kwargs

        try:
            response = requests.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=self.headers,
                timeout=self.timeout,
            )
            response.raise_for_status()
            choice = response.json()["choices"][0]
            content = choice.get("message", {}).get("content", choice.get("text"))
            if isinstance(content, str):
                return content
        except requests.HTTPError as exc:
            logger.error("%s LLM returned HTTP %s", self.name, exc.response.status_code)
            return None
        except requests.RequestException as exc:
            logger.error("%s LLM request failed: %s", self.name, type(exc).__name__)
            return None
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            pass

        logger.error("%s LLM returned an unexpected response", self.name)
        return None

    def is_loaded(self) -> bool:
        try:
            response = requests.get(
                f"{self.base_url}/models", headers=self.headers, timeout=2
            )
            return response.status_code == 200
        except requests.RequestException:
            return False
