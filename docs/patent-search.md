# Patent search

Patent search uses Google Patents via SerpApi, not Meta's ungrounded memory and not a slow headless browser. A server-side module (`inventit/adapters/patent.py`) or MCP tool queries SerpApi's Google Patents engine, trims the hits into compact records, and hands Muse Ember a short list. Ember compares that list once against the Confirmed Spec and Invention Memory to populate the **Patent Closeness** card on **`Viability Verdict`**.

Meta's `web_search` tool can skip the search and answer from memory, and when it does search it reads whole pages at Ember's token rates. A patent question has to be based on real published patent records.

## The API key

SerpApi provides structured Google Patents data with an instant API key:
- Sign up at [serpapi.com](https://serpapi.com/)
- No third-party authenticator app, no ID.me, and no government portal verification required.
- Free tier includes 100–250 searches per month, which is ample for development and hackathon runs.

The app stores one project key in `.env` as `SERPAPI_API_KEY`. The key stays on the server. It is not put in the Ember prompt and it is not committed to the repository.

## What the server calls

The search endpoint is:

`GET https://serpapi.com/search.json?engine=google_patents&q=...&api_key=...`

The server plans up to 4 distinct technical search angles from the open invention's Confirmed Spec plus active `distinction` and `rejection` terms (specific mechanism, formal patent-examiner/CPC synonyms, functional assembly, and a broad fallback), escalating across angles when initial results are empty or weak. Each call fetches 10 organic hits from SerpApi (`num=10`), deduplicates by publication number across angles, and hands the top ~14 unique candidate patents to Muse Ember. Each invention is guarded by a `10`-search cap (`INVENTIT_SERPAPI_MAX_SEARCHES_PER_INVENTION=10`) with no app-wide cap (`INVENTIT_SERPAPI_MAX_SEARCHES_TOTAL=0`). It extracts only the fields the comparison needs:
- `patent_id` / `publication_number` (e.g., `US-11234567-B2` or `US20240012345A1`)
- `title`
- `abstract` / `snippet`
- `publication_date` and `filing_date`
- `link` (`https://patents.google.com/patent/...`)

Full specifications and bulk patent documents stay on Google Patents.

## MCP tool interface

The patent search adapter also exports an MCP-compatible function tool definition:

```json
{
  "type": "function",
  "name": "search_google_patents",
  "description": "Search Google Patents (via SerpApi) for prior art across worldwide patent offices...",
  "parameters": {
    "type": "object",
    "properties": {
      "query": { "type": "string", "description": "Keywords or mechanism terms..." },
      "num_results": { "type": "integer", "default": 5 }
    },
    "required": ["query"]
  }
}
```

This can be driven by Muse Ember as an MCP tool or run directly during the Viability Investigation pipeline.

## What Ember sees

Ember does not run arbitrary web scrapers. The server supplies the trimmed list of patent hits for this invention. One Ember turn reads that list alongside the Confirmed Spec and Invention Memory. The model says how close each hit is to this invention, names the exact patent publication number, and states where this invention mechanically parts from it. A hit with no usable text stays marked unknown, not a finding that the idea is clear or blocked.

A new search replaces the previous comparison for that invention, storing trimmed patent records in `comparison_cards` rather than mixing them into concept memory ([invention-memory.md](invention-memory.md)). Confirmed distinctions and rejections stay in context so a familiar patent mechanism is not renamed into this invention, a `recall_invention` call can pull further guardrails mid-reasoning, and key mechanical forks identified in the comparison become `distinction` guards for later steps.

## What the inventor clicks

Each hit in the app is a direct link to that patent's public Google Patents page (`https://patents.google.com/patent/{patent_id}/en`). The inventor opens the public record themselves without any login or authenticator wall.

Product search is a different source. This service is for patents only.
