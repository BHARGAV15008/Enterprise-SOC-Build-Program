#!/usr/bin/env python3
"""
threat_intel/retro_search/nightly-retro-search.py

Nightly retro-search job: pulls all IOCs ingested in the last 24h and runs them
against the last 90 days of Wazuh alerts + Zeek network telemetry. New matches
are written back as enriched alerts with `data.retro_search.match: true` and
feed the Tier-2 hunt backlog. Runs nightly at 02:00 customer-local time via cron.

Schedule: 0 2 * * *  /opt/soc/threat_intel/retro_search/nightly-retro-search.py
"""
from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

import requests
from elasticsearch import Elasticsearch

# --- Configuration -----------------------------------------------------------
CACHE_DIR = Path("/var/cache/soc/intel")
LOG_FILE = "/var/log/soc/retro-search.log"
ES_HOSTS = [h.strip() for h in os.environ.get("ES_HOSTS", "https://es-node-01.internal:9200").split(",")]
ES_USER = os.environ.get("ES_USER", "wazuh_internal")
ES_PASS = os.environ.get("ES_PASS", "")
THEHIVE_URL = os.environ.get("THEHIVE_URL", "http://thehive.internal:9000")
THEHIVE_API_KEY = os.environ.get("THEHIVE_API_KEY", "")
HISTORICAL_WINDOW_DAYS = 90
RETRO_SEARCH_MATCH_INDEX = "wazuh-alerts-*"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler(LOG_FILE), logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("retro-search")


def load_iocs() -> list[dict[str, Any]]:
    """Load all IOCs from the last 24h cache files into a single list."""
    iocs: list[dict[str, Any]] = []
    misp_path = CACHE_DIR / "misp-iocs.jsonl"
    if misp_path.exists():
        for line in misp_path.read_text().splitlines():
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
                iocs.append({"source": "misp", **obj})
            except json.JSONDecodeError:
                continue
    log.info("Loaded %d MISP IOCs from %s", sum(1 for i in iocs if i["source"] == "misp"), misp_path)
    return iocs


def build_query_by_type(iocs: Iterable[dict]) -> dict:
    """Build an ES bool query grouping IOC types into should clauses."""
    by_type: dict[str, list[str]] = {}
    for ioc in iocs:
        t = ioc.get("type")
        v = ioc.get("value")
        if t and v:
            by_type.setdefault(t, []).append(v)

    should: list[dict] = []
    type_to_es_field = {
        "ip-src": "data.srcip",
        "ip-dst": "data.dstip",
        "domain": "data.win.eventdata.targetFilename",
        "hostname": "data.win.eventdata.targetFilename",
        "md5": "data.win.eventdata.hashes.md5",
        "sha256": "data.win.eventdata.hashes.sha256",
        "url": "data.win.eventdata.commandLine",
    }
    for t, values in by_type.items():
        field = type_to_es_field.get(t)
        if not field or not values:
            continue
        should.append({"terms": {field: list(set(values))}})

    return {"bool": {"should": should, "minimum_should_match": 1}}


def search_historical(es: Elasticsearch, query: dict) -> list[dict]:
    """Run the IOC query against the last 90 days of Wazuh alerts."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=HISTORICAL_WINDOW_DAYS)).isoformat()
    body = {
        "query": {"bool": {"must": [query, {"range": {"@timestamp": {"gte": cutoff}}}]}},
        "size": 1000,
        "sort": [{"@timestamp": "asc"}],
    }
    log.info("Running retro-search query against %s", RETRO_SEARCH_MATCH_INDEX)
    try:
        resp = es.search(index=RETRO_SEARCH_MATCH_INDEX, body=body)
    except Exception as exc:
        log.error("ES search failed: %s", exc)
        return []
    hits = resp.get("hits", {}).get("hits", [])
    log.info("Retro-search matched %d documents", len(hits))
    return hits


def write_back_matches(es: Elasticsearch, hits: list[dict], iocs: list[dict]) -> int:
    """Write the matched alerts back as enriched retro-search results."""
    if not hits:
        return 0
    ioc_values = {ioc["value"] for ioc in iocs if ioc.get("value")}
    today_idx = datetime.utcnow().strftime("retro-search-%Y.%m.%d")
    written = 0
    for hit in hits:
        source = hit["_source"]
        # Determine which IOC matched
        matched = [v for v in ioc_values if v in json.dumps(source)]
        doc = {
            "@timestamp": datetime.utcnow().isoformat() + "Z",
            "event.kind": "enrichment",
            "event.module": "retro-search",
            "data.retro_search.match": True,
            "data.retro_search.matched_iocs": matched,
            "data.retro_search.original_event_id": hit["_id"],
            "data.retro_search.original_event_timestamp": source.get("@timestamp"),
            "data.retro_search.source_event_rule": source.get("rule", {}).get("description"),
            "data.retro_search.source_event_mitre": source.get("rule", {}).get("mitre", {}).get("id"),
        }
        es.index(index=today_idx, document=doc)
        written += 1
    log.info("Wrote %d retro-search enrichment documents to %s", written, today_idx)
    return written


def open_thehive_alerts_if_high_severity(matches: int) -> None:
    """If > 10 retro-search matches found, open a TheHive alert for Tier-2 review."""
    if matches < 10:
        return
    alert = {
        "title": f"[Retro-search] {matches} historical matches for new IOCs",
        "description": f"Overnight retro-search of newly ingested IOCs against the last {HISTORICAL_WINDOW_DAYS}d of telemetry produced {matches} matches. Tier-2 hunt backlog entry required.",
        "type": "internal",
        "source": "retro-search",
        "severity": 2,
        "tags": ["retro-search", "auto", "hunt-backlog"],
        "date": int(datetime.utcnow().timestamp() * 1000),
    }
    headers = {"Authorization": f"Bearer {THEHIVE_API_KEY}", "Content-Type": "application/json"}
    try:
        requests.post(f"{THEHIVE_URL}/api/alert", json=alert, headers=headers, timeout=30)
        log.info("Opened TheHive alert for retro-search matches")
    except Exception as exc:
        log.error("Failed to open TheHive alert: %s", exc)


def main() -> int:
    log.info("=== nightly retro-search start ===")
    iocs = load_iocs()
    if not iocs:
        log.info("No new IOCs in last 24h; exiting")
        return 0

    es = Elasticsearch(ES_HOSTS, basic_auth=(ES_USER, ES_PASS), verify_certs=False, request_timeout=60)
    query = build_query_by_type(iocs)
    hits = search_historical(es, query)
    written = write_back_matches(es, hits, iocs)
    open_thehive_alerts_if_high_severity(written)

    log.info("=== nightly retro-search done: %d matches, %d enrichments written ===", len(hits), written)
    return 0


if __name__ == "__main__":
    sys.exit(main())
