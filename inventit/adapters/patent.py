"""SerpApi Google Patents search adapter and MCP tool definition for Muse Ember."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from inventit.config import Settings

DEFAULT_RESULT_LIMIT = 5
MAX_RESULT_LIMIT = 10
SERPAPI_PATENTS_URL = "https://serpapi.com/search.json"

PATENT_SEARCH_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "search_google_patents",
    "description": (
        "Search Google Patents (via SerpApi) for prior art across worldwide patent offices. "
        "Returns publication numbers, titles, abstracts, dates, and direct links to patents.google.com."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Keywords, mechanism terms, part names, or classifications to search for.",
            },
            "num_results": {
                "type": "integer",
                "description": "Number of patent records to return (1 to 10, default 5).",
                "default": 5,
            },
        },
        "required": ["query"],
    },
}


class PatentKeyMissingError(RuntimeError):
    """Raised when SERPAPI_API_KEY is missing."""


class PatentSearchError(RuntimeError):
    """Raised when SerpApi request fails or returns an error payload."""


class PatentLimitReachedError(RuntimeError):
    """Raised when maximum allowed SerpApi searches limit has been reached."""


def patent_status(
    settings: Settings,
    *,
    conn: Any = None,
    invention_id: str | None = None,
) -> dict[str, Any]:
    """Return runtime readiness and usage summary of the SerpApi Google Patents adapter."""
    configured = bool(settings.serpapi_key_configured)
    status: dict[str, Any] = {
        "provider": "google_patents_serpapi",
        "api_key_configured": configured,
        "max_searches_total": settings.serpapi_max_searches_total,
        "max_searches_per_invention": settings.serpapi_max_searches_per_invention,
        "blocker": (
            None
            if configured
            else "SERPAPI_API_KEY is not set in .env. Patent closeness search stays disabled until configured."
        ),
    }
    if conn is not None:
        try:
            from inventit.store import patent_usage_summary
            status["usage"] = patent_usage_summary(conn, settings, invention_id=invention_id)
        except Exception:
            pass
    return status


def search_google_patents(
    query: str,
    api_key: str | None = None,
    *,
    limit: int = DEFAULT_RESULT_LIMIT,
    timeout: float = 30.0,
) -> list[dict[str, Any]]:
    """Execute a Google Patents search via SerpApi and return normalized patent records."""
    key = (api_key or os.environ.get("SERPAPI_API_KEY", "")).strip()
    if not key:
        raise PatentKeyMissingError("SERPAPI_API_KEY is not configured.")

    clean_limit = max(1, min(int(limit), MAX_RESULT_LIMIT))
    # SerpApi's google_patents engine strictly requires `num` to be between 10 and 100
    serpapi_num = max(10, min(100, max(clean_limit, 10)))
    params = {
        "engine": "google_patents",
        "q": query.strip(),
        "api_key": key,
        "num": serpapi_num,
    }
    url = f"{SERPAPI_PATENTS_URL}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "inventit/0.1.0",
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            data = json.loads(raw)
    except urllib.error.HTTPError as exc:
        err_msg = f"SerpApi HTTP {exc.code}"
        try:
            body = json.loads(exc.read().decode("utf-8"))
            if isinstance(body, dict) and "error" in body:
                err_msg += f": {body['error']}"
        except Exception:
            pass
        raise PatentSearchError(err_msg) from exc
    except urllib.error.URLError as exc:
        raise PatentSearchError(f"SerpApi connection failed: {exc.reason}") from exc
    except TimeoutError as exc:
        raise PatentSearchError("SerpApi request timed out.") from exc
    except json.JSONDecodeError as exc:
        raise PatentSearchError(f"SerpApi returned invalid JSON: {exc}") from exc

    if isinstance(data, dict) and data.get("error"):
        raise PatentSearchError(f"SerpApi error: {data['error']}")

    results: list[dict[str, Any]] = []
    organic = data.get("organic_results", []) if isinstance(data, dict) else []
    for item in organic[:clean_limit]:
        if not isinstance(item, dict):
            continue
        patent_id = str(item.get("patent_id") or item.get("publication_number") or "").strip()
        link = str(item.get("link") or "").strip()
        if not link and patent_id:
            link = f"https://patents.google.com/patent/{urllib.parse.quote(patent_id)}/en"

        snippet = str(item.get("snippet") or item.get("abstract") or "").strip()
        title = str(item.get("title") or "").strip()

        results.append({
            "external_id": patent_id,
            "title": title or patent_id or "Untitled Patent",
            "abstract": snippet,
            "publication_date": str(item.get("publication_date") or "").strip() or None,
            "filing_date": str(item.get("filing_date") or "").strip() or None,
            "url": link,
            "inventor": str(item.get("inventor") or "").strip() or None,
            "assignee": str(item.get("assignee") or "").strip() or None,
        })

    return results


def execute_guarded_patent_search(
    conn: Any,
    settings: Settings,
    *,
    invention_id: str,
    spec_version: int,
    query: str,
    force_refresh: bool = False,
    limit: int = DEFAULT_RESULT_LIMIT,
) -> dict[str, Any]:
    """Execute a guarded patent search with spec-version caching and hard contest caps."""
    from inventit.store import (
        count_patent_searches,
        get_cached_patent_cards,
        record_patent_search,
        save_patent_comparison_cards,
    )

    clean_query = str(query or "").strip()
    if not clean_query:
        raise ValueError("Patent search query cannot be empty.")

    # 1. Check spec-version cache first unless force_refresh is requested
    if not force_refresh:
        cached_cards = get_cached_patent_cards(conn, invention_id, spec_version=spec_version)
        if cached_cards:
            record_patent_search(
                conn,
                invention_id=invention_id,
                spec_version=spec_version,
                query=clean_query,
                result_count=len(cached_cards),
                status="cached",
            )
            return {
                "patents": [c.get("evidence", c) for c in cached_cards],
                "cards": cached_cards,
                "cached": True,
                "source": "spec_cache",
                "count": len(cached_cards),
            }

    # 2. Check per-invention limit
    inv_searches = count_patent_searches(conn, invention_id=invention_id, status="succeeded")
    if inv_searches >= settings.serpapi_max_searches_per_invention:
        record_patent_search(
            conn,
            invention_id=invention_id,
            spec_version=spec_version,
            query=clean_query,
            status="limit_reached",
            error_message=(
                f"Per-invention limit of {settings.serpapi_max_searches_per_invention} SerpApi "
                f"searches reached ({inv_searches} performed)."
            ),
        )
        existing = get_cached_patent_cards(conn, invention_id)
        if existing:
            return {
                "patents": [c.get("evidence", c) for c in existing],
                "cards": existing,
                "cached": True,
                "source": "limit_reached_fallback",
                "count": len(existing),
                "limit_reached": True,
                "warning": (
                    f"Per-invention SerpApi limit ({settings.serpapi_max_searches_per_invention}) "
                    "reached. Reusing previously stored patent comparisons."
                ),
            }
        raise PatentLimitReachedError(
            f"Per-invention limit of {settings.serpapi_max_searches_per_invention} SerpApi "
            "searches reached. No further outbound queries allowed for this invention."
        )

    # 3. Check total contest limit
    total_searches = count_patent_searches(conn, status="succeeded")
    if total_searches >= settings.serpapi_max_searches_total:
        record_patent_search(
            conn,
            invention_id=invention_id,
            spec_version=spec_version,
            query=clean_query,
            status="limit_reached",
            error_message=(
                f"Total contest limit of {settings.serpapi_max_searches_total} SerpApi searches reached."
            ),
        )
        existing = get_cached_patent_cards(conn, invention_id)
        if existing:
            return {
                "patents": [c.get("evidence", c) for c in existing],
                "cards": existing,
                "cached": True,
                "source": "limit_reached_fallback",
                "count": len(existing),
                "limit_reached": True,
                "warning": (
                    f"Contest SerpApi search limit ({settings.serpapi_max_searches_total}) "
                    "reached. Reusing previously stored patent comparisons."
                ),
            }
        raise PatentLimitReachedError(
            f"Total contest budget limit of {settings.serpapi_max_searches_total} SerpApi "
            "searches reached. Outbound searches are locked."
        )

    # 4. Outbound call to SerpApi (enforcing limit: 1 call per execution)
    api_key = os.environ.get("SERPAPI_API_KEY", "").strip()
    try:
        patents = search_google_patents(clean_query, api_key=api_key, limit=limit)
    except Exception as exc:
        record_patent_search(
            conn,
            invention_id=invention_id,
            spec_version=spec_version,
            query=clean_query,
            status="failed",
            error_message=str(exc),
        )
        raise

    # 5. Persist into comparison_cards and record success
    cards = save_patent_comparison_cards(conn, invention_id, spec_version, patents)
    record_patent_search(
        conn,
        invention_id=invention_id,
        spec_version=spec_version,
        query=clean_query,
        result_count=len(patents),
        status="succeeded",
    )
    return {
        "patents": patents,
        "cards": cards,
        "cached": False,
        "source": "serpapi",
        "count": len(patents),
    }


def handle_patent_mcp_call(
    tool_name: str,
    arguments: dict[str, Any],
    api_key: str | None = None,
) -> dict[str, Any]:
    """MCP tool execution handler for patent queries (caps at max 1 call per turn)."""
    if tool_name not in ("search_google_patents", "search_patents"):
        return {"error": f"Unknown patent tool: {tool_name}"}

    query = str(arguments.get("query") or "").strip()
    if not query:
        return {"error": "Missing query argument for patent search."}

    num = arguments.get("num_results", DEFAULT_RESULT_LIMIT)
    try:
        results = search_google_patents(query, api_key=api_key, limit=num)
        return {"results": results, "count": len(results)}
    except (PatentKeyMissingError, PatentSearchError, PatentLimitReachedError) as exc:
        return {"error": str(exc), "results": []}
