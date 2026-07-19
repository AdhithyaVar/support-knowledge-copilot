"""
Provider-agnostic LLM client. Backend selected via config.yaml
generation.llm_provider, overridable with the LLM_PROVIDER env var.

This abstraction exists because both Phase 3 (answer generation) and
Phase 4 (eval judge) call the LLM — without it, swapping providers means
editing two call sites instead of one. Flagged as a design weakness to
avoid in the pre-build audit.
"""
from __future__ import annotations

import os


class LLMClient:
    def __init__(self, config: dict):
        gen_cfg = config["generation"]
        self.provider = os.environ.get("LLM_PROVIDER", gen_cfg["llm_provider"])
        self.max_tokens = gen_cfg["max_tokens"]
        self.temperature = gen_cfg["temperature"]

        if self.provider == "groq":
            self._init_groq(gen_cfg)
        elif self.provider == "ollama":
            self._init_ollama(gen_cfg)
        else:
            raise ValueError(f"Unknown LLM provider '{self.provider}'. Use 'groq' or 'ollama'.")

    def _init_groq(self, gen_cfg: dict) -> None:
        import groq

        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GROQ_API_KEY environment variable not set. Copy .env.example to "
                ".env, add your key from console.groq.com, and either load it with "
                "python-dotenv or set it directly in your shell before running."
            )
        self._client = groq.Groq(api_key=api_key)
        self._model = gen_cfg["groq_model"]

    def _init_ollama(self, gen_cfg: dict) -> None:
        import ollama

        self._client = ollama.Client(host=gen_cfg["ollama_base_url"])
        self._model = gen_cfg["ollama_model"]

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        if self.provider == "groq":
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=self.max_tokens,
                temperature=self.temperature,
            )
            return response.choices[0].message.content

        elif self.provider == "ollama":
            response = self._client.chat(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                options={"temperature": self.temperature, "num_predict": self.max_tokens},
            )
            return response["message"]["content"]

        raise RuntimeError(f"Unreachable: unknown provider '{self.provider}'")
