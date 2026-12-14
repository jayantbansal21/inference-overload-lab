"""The API key and secret redaction."""

from __future__ import annotations

from pathlib import Path

KEY_NAME = "ROBOFLOW_API_KEY"


class LabError(RuntimeError):
    """A problem with the lab setup that the user must fix."""


class SetupError(LabError):
    """A setup problem that stops the whole run: no later scenario can work.

    Examples: the docker CLI is missing, the server does not start, or the
    server refuses the API key.
    """


def load_api_key(path: Path | str = ".env") -> str:
    """Read the Roboflow API key from a dotenv file.

    Args:
        path: Path of the dotenv file.

    Returns:
        The key, without surrounding spaces.

    Raises:
        LabError: The file is missing, or the key is absent or empty.
    """
    path = Path(path)
    if not path.is_file():
        raise LabError(f"{path} not found. Create it with a {KEY_NAME}= line.")
    for line in path.read_text().splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip() == KEY_NAME and value.strip():
            return value.strip()
    raise LabError(f"{KEY_NAME} is empty in {path}. Paste your Private API Key there.")


def redact(text: str, secret: str) -> str:
    """Replace every copy of the secret in the text.

    Args:
        text: Text that can contain the secret, for example server logs.
        secret: The value to hide. An empty value changes nothing.

    Returns:
        The text with each copy of the secret replaced by ``<redacted>``.
    """
    if not secret:
        return text
    return text.replace(secret, "<redacted>")
