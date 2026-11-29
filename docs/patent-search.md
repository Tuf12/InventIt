# Patent search

Patent search uses the USPTO Open Data Portal, not Meta's web search and not a browser. A server-side USPTO module queries `api.uspto.gov`, trims the hits, and hands Muse Ember a short list. Ember compares that list once against the Confirmed Spec and Invention Memory to populate the **Patent Closeness** card on **`Viability Verdict`**.

Meta's `web_search` tool can skip the search and answer from memory, and when it does search it reads whole pages at Ember's token rates. A patent question has to be based on records the portal returned.

## The API key

The Open Data Portal API is free. USPTO charges nothing for the key or for the patent data. The key is how they limit automated traffic.

Get it here: [Manage API Key](https://data.uspto.gov/apikey).

The steps around that page are on [Getting Started](https://data.uspto.gov/apis/getting-started). A USPTO.gov account, ID.me verification, and multi-factor authentication are required before the key appears. The account also needs four profile fields: job title, organization name, organization type, and intended use. If a key was turned off for missing those fields, the same Manage API Key page has **Activate API Key**. No new key is issued.

The app stores one project key and sends it as the `X-API-KEY` header. Inventors do not each create a key. The key stays on the server. It is not put in the Ember prompt and it is not committed to the repository.

## What the server calls

The search endpoint is:

`POST https://api.uspto.gov/api/v1/patent/applications/search`

The server builds the query from the open invention's Confirmed Spec plus active `distinction` and `rejection` terms. It asks the portal for a small page of hits and requests only the fields the comparison needs: application number, title, filing or grant date, abstract, and the closest claims when that text is available. Full specifications stay on the USPTO side.

The older PatentsView search API has been paused since March 20, 2026. This module uses the Open Data Portal, not PatentsView.

## What Ember sees

Ember does not call the portal and does not browse. The server supplies the trimmed list for this invention. One Ember turn reads that list alongside the Confirmed Spec and Invention Memory. The model says how close each hit is to this invention, names the exact application number, and states where this invention mechanically parts from it. A hit with no usable text stays marked unknown, not a finding that the idea is clear or blocked.

A new search replaces the previous comparison for that invention, storing trimmed USPTO records in `comparison_cards` rather than mixing them into concept memory ([invention-memory.md](invention-memory.md)). Confirmed distinctions and rejections stay in context so a familiar patent mechanism is not renamed into this invention, a `recall_invention` call can pull further guardrails mid-reasoning, and key mechanical forks identified in the comparison become `distinction` guards for later steps.

## What the inventor clicks

Each hit in the app is a link to that application's public page, built from the application number the portal returned. The inventor opens the USPTO record themselves. The link is not the API key page.

Product search is a different source. This server is for patents only.
