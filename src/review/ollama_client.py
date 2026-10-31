import json
import socket
import urllib.error
import urllib.request
from typing import List, Optional

from src.review.ai_config import (
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OLLAMA_TIMEOUT,
)


class OllamaClient:
    """HTTP client for communicating with a local Ollama instance.

    Uses standard library urllib to remain zero-dependency and 100% offline.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
    ):
        self.base_url = (base_url or OLLAMA_BASE_URL).rstrip("/")
        self.model = model or OLLAMA_MODEL
        self.timeout = timeout if timeout is not None else OLLAMA_TIMEOUT

    def is_available(self, timeout: float = 2.0) -> bool:
        """Check whether the local Ollama daemon is active and responding."""
        tags_url = f"{self.base_url}/api/tags"
        try:
            req = urllib.request.Request(tags_url, method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return response.status == 200
        except Exception:
            return False

    def list_models(self, timeout: float = 3.0) -> List[str]:
        """Return the list of model names currently installed in local Ollama."""
        tags_url = f"{self.base_url}/api/tags"
        try:
            req = urllib.request.Request(tags_url, method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as response:
                if response.status != 200:
                    return []
                data = json.loads(response.read().decode("utf-8"))
                models = data.get("models", [])
                names = []
                for m in models:
                    name = m.get("name")
                    if name:
                        names.append(name)
                return names
        except Exception:
            return []

    def has_model(self, model_name: Optional[str] = None) -> bool:
        """Check whether the target model is installed locally."""
        target = model_name or self.model
        available = self.list_models()
        # Direct match or prefix match (e.g., 'qwen2.5:3b' vs 'qwen2.5:3b')
        return any(
            target == name or target == name.split(":")[0] or name.startswith(target)
            for name in available
        )

    def generate_structured(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
    ) -> str:
        """Send a prompt to local Ollama and enforce JSON output formatting."""
        endpoint = f"{self.base_url}/api/chat"

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self.model,
            "messages": messages,
            "format": "json",
            "stream": False,
            "options": {
                "temperature": 0.1,
            },
        }

        data_bytes = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            endpoint,
            data=data_bytes,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                if response.status != 200:
                    raise RuntimeError(
                        f"Ollama returned HTTP status {response.status}"
                    )
                raw_body = response.read().decode("utf-8")
                res_json = json.loads(raw_body)

                # Check for error in Ollama response payload
                if "error" in res_json:
                    raise RuntimeError(f"Ollama error: {res_json['error']}")

                message = res_json.get("message", {})
                content = message.get("content", "")
                if not content:
                    raise ValueError("Ollama returned an empty response.")
                return content

        except urllib.error.HTTPError as error:
            error_body = ""
            try:
                error_body = error.read().decode("utf-8")
            except Exception:
                pass
            raise RuntimeError(
                f"Ollama HTTP {error.code}: {error.reason}. {error_body}"
            ) from error

        except urllib.error.URLError as error:
            if isinstance(error.reason, socket.timeout):
                raise TimeoutError(
                    f"Ollama request timed out after {self.timeout}s."
                ) from error
            raise ConnectionError(
                f"Could not connect to Ollama at {self.base_url}: {error.reason}"
            ) from error

        except (socket.timeout, TimeoutError) as error:
            raise TimeoutError(
                f"Ollama request timed out after {self.timeout}s."
            ) from error

        except json.JSONDecodeError as error:
            raise ValueError(
                "Failed to parse response from Ollama as JSON."
            ) from error
