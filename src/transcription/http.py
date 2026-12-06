import httpx

from src.transcription.provider import ProviderError, TransientProviderError

# Worth trying again later: the request was fine, the service was not (or was too busy).
TRANSIENT_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 529}


async def post_json(
    client: httpx.AsyncClient, url: str, *, headers: dict[str, str], body: dict
) -> dict:
    """POSTs and returns the JSON answer. Raises `TransientProviderError` for timeouts,
    network errors, rate limits and outages, and `ProviderError` for anything else that failed.

    Messages never include the URL (it could carry a key). For a rejected request they include
    the provider's short reason ("temperature is not supported"): it describes the request's
    parameters, not the poem.
    """
    try:
        response = await client.post(url, headers=headers, json=body)
    except httpx.TimeoutException as exc:
        raise TransientProviderError("The provider timed out.") from exc
    except httpx.TransportError as exc:
        raise TransientProviderError("The provider could not be reached.") from exc

    if response.status_code in TRANSIENT_STATUS:
        raise TransientProviderError(
            f"The provider answered {response.status_code}: {_reason(response)}"
        )
    if response.status_code >= 400:
        raise ProviderError(
            f"The provider rejected the request ({response.status_code}): {_reason(response)}"
        )
    try:
        return response.json()
    except ValueError as exc:
        raise ProviderError("The provider answered with something that is not JSON.") from exc


def _reason(response: httpx.Response) -> str:
    """The provider's own short explanation of a rejected request, or a placeholder."""
    try:
        error = response.json()["error"]
        message = f"{error.get('type') or error.get('status') or ''} {error.get('message') or ''}"
    except (ValueError, KeyError, TypeError, AttributeError):
        return "no details"
    return " ".join(message.split())[:300] or "no details"
