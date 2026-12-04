"""Small ports for model transport and secret storage."""

from __future__ import annotations

from typing import Protocol


class ModelPort(Protocol):
    def complete(self, base_url: str, api_key: str, model: str, messages: list[dict]) -> str:
        """Return assistant text for an OpenAI-compatible chat request."""


class SecretPort(Protocol):
    def encrypt(self, value: str) -> str:
        """Encrypt a plaintext secret for local storage."""

    def decrypt(self, token: str) -> str:
        """Decrypt a locally stored secret."""
