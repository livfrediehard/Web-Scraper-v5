"""
HAR capture module.

Builds a HAR 1.2 file from Playwright CDP network events, closely matching
what Chrome DevTools "Export HAR with content" produces.

Architecture:
- HarRecorder attaches to a Playwright page via CDP session
- Listens to Network.* events to collect requests, responses, bodies
- On finish, assembles and writes a valid HAR 1.2 JSON file
"""
import base64
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _mime_to_type(mime: str) -> str:
    """Map MIME type to HAR entry type."""
    mime = mime.split(";")[0].strip().lower()
    if "javascript" in mime or "ecmascript" in mime:
        return "script"
    if "css" in mime:
        return "stylesheet"
    if mime.startswith("image/"):
        return "image"
    if mime in ("application/json", "text/json"):
        return "xhr"
    if "html" in mime:
        return "document"
    if "font" in mime:
        return "font"
    if "media" in mime or "audio" in mime or "video" in mime:
        return "media"
    if "websocket" in mime:
        return "websocket"
    return "other"


def _parse_headers(headers: Dict[str, str]) -> List[Dict[str, str]]:
    return [{"name": k, "value": v} for k, v in headers.items()]


def _parse_cookies(headers: Dict[str, str], is_request: bool) -> List[Dict[str, Any]]:
    """Parse Cookie / Set-Cookie headers into HAR cookie format."""
    cookies = []
    if is_request:
        cookie_header = headers.get("cookie", "")
        if cookie_header:
            for part in cookie_header.split(";"):
                part = part.strip()
                if "=" in part:
                    name, _, value = part.partition("=")
                    cookies.append({"name": name.strip(), "value": value.strip()})
    else:
        for key, val in headers.items():
            if key.lower() == "set-cookie":
                # Parse set-cookie value
                parts = val.split(";")
                if parts:
                    name_val = parts[0].strip()
                    if "=" in name_val:
                        name, _, value = name_val.partition("=")
                        cookie: Dict[str, Any] = {
                            "name": name.strip(),
                            "value": value.strip(),
                        }
                        for attr in parts[1:]:
                            attr = attr.strip()
                            if attr.lower().startswith("domain="):
                                cookie["domain"] = attr[7:].strip()
                            elif attr.lower().startswith("path="):
                                cookie["path"] = attr[5:].strip()
                            elif attr.lower().startswith("expires="):
                                cookie["expires"] = attr[8:].strip()
                            elif attr.lower() == "httponly":
                                cookie["httpOnly"] = True
                            elif attr.lower() == "secure":
                                cookie["secure"] = True
                        cookies.append(cookie)
    return cookies


def _query_string(url: str) -> List[Dict[str, str]]:
    """Extract query parameters from URL."""
    parsed = urlparse(url)
    if not parsed.query:
        return []
    params = []
    for part in parsed.query.split("&"):
        if "=" in part:
            name, _, value = part.partition("=")
            params.append({"name": name, "value": value})
        else:
            params.append({"name": part, "value": ""})
    return params


class HarRecorder:
    """
    Attaches to a Playwright page via CDP session and records network
    traffic into an in-memory HAR structure.
    """

    def __init__(self, page, capture_bodies: bool = False):
        self._page = page
        self._capture_bodies = capture_bodies
        self._cdp: Optional[Any] = None
        self._entries: Dict[str, Dict] = {}  # requestId -> entry data
        self._page_start_time: float = time.time()
        self._page_start_dt: str = _now_iso()
        self._creator_version = "1.0.0"

    async def start(self):
        """Enable CDP Network domain and attach listeners."""
        self._cdp = await self._page.context.new_cdp_session(self._page)
        await self._cdp.send("Network.enable", {
            "maxResourceBufferSize": 100 * 1024 * 1024,
            "maxTotalBufferSize": 500 * 1024 * 1024,
        })
        self._cdp.on("Network.requestWillBeSent", self._on_request)
        self._cdp.on("Network.responseReceived", self._on_response)
        self._cdp.on("Network.loadingFinished", self._on_loading_finished)
        self._cdp.on("Network.loadingFailed", self._on_loading_failed)
        self._cdp.on("Network.requestWillBeSentExtraInfo", self._on_request_extra)
        self._cdp.on("Network.responseReceivedExtraInfo", self._on_response_extra)
        self._page_start_time = time.time()
        self._page_start_dt = _now_iso()

    def _on_request(self, params: Dict):
        request_id = params.get("requestId", "")
        request = params.get("request", {})
        ts = params.get("timestamp", 0.0)
        wall_time = params.get("wallTime", time.time())

        # HAR entry skeleton
        entry = {
            "_requestId": request_id,
            "_timestamp": ts,
            "_wallTime": wall_time,
            "_resourceType": params.get("type", "Other"),
            "_redirects": [],
            "startedDateTime": datetime.fromtimestamp(wall_time, tz=timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%S.%f"
            )[:-3] + "Z",
            "time": -1,
            "request": {
                "method": request.get("method", "GET"),
                "url": request.get("url", ""),
                "httpVersion": "HTTP/1.1",
                "headers": _parse_headers(request.get("headers", {})),
                "cookies": _parse_cookies(request.get("headers", {}), is_request=True),
                "queryString": _query_string(request.get("url", "")),
                "headersSize": -1,
                "bodySize": -1,
            },
            "response": {
                "status": 0,
                "statusText": "",
                "httpVersion": "HTTP/1.1",
                "headers": [],
                "cookies": [],
                "content": {
                    "size": -1,
                    "mimeType": "application/octet-stream",
                },
                "redirectURL": "",
                "headersSize": -1,
                "bodySize": -1,
            },
            "cache": {},
            "timings": {
                "blocked": -1,
                "dns": -1,
                "connect": -1,
                "send": 0,
                "wait": -1,
                "receive": -1,
                "ssl": -1,
            },
        }

        # Handle POST body
        post_data = request.get("postData", "")
        if post_data:
            mime = request.get("headers", {}).get("content-type", "")
            entry["request"]["postData"] = {
                "mimeType": mime,
                "text": post_data,
            }
            entry["request"]["bodySize"] = len(post_data.encode("utf-8"))

        # Handle redirect chain
        redirect_response = params.get("redirectResponse")
        if redirect_response and request_id in self._entries:
            old_entry = self._entries[request_id]
            old_entry["response"]["status"] = redirect_response.get("status", 0)
            old_entry["response"]["statusText"] = redirect_response.get("statusText", "")
            old_entry["response"]["headers"] = _parse_headers(
                redirect_response.get("headers", {})
            )
            old_entry["response"]["redirectURL"] = request.get("url", "")
            entry["_redirects"] = old_entry.get("_redirects", []) + [old_entry]

        self._entries[request_id] = entry

    def _on_request_extra(self, params: Dict):
        """Supplement request with extra headers (incl. cookies) from CDP."""
        request_id = params.get("requestId", "")
        if request_id not in self._entries:
            return
        extra_headers = params.get("headers", {})
        if extra_headers:
            # Merge extra headers into request
            existing = {h["name"].lower(): h for h in self._entries[request_id]["request"]["headers"]}
            for name, value in extra_headers.items():
                existing[name.lower()] = {"name": name, "value": value}
            self._entries[request_id]["request"]["headers"] = list(existing.values())
            # Re-parse cookies with updated headers
            merged = {h["name"]: h["value"] for h in self._entries[request_id]["request"]["headers"]}
            self._entries[request_id]["request"]["cookies"] = _parse_cookies(merged, is_request=True)

    def _on_response(self, params: Dict):
        request_id = params.get("requestId", "")
        if request_id not in self._entries:
            return
        response = params.get("response", {})
        ts = params.get("timestamp", 0.0)
        entry = self._entries[request_id]

        headers = response.get("headers", {})
        entry["response"]["status"] = response.get("status", 0)
        entry["response"]["statusText"] = response.get("statusText", "")
        entry["response"]["headers"] = _parse_headers(headers)
        entry["response"]["cookies"] = _parse_cookies(headers, is_request=False)
        entry["response"]["redirectURL"] = response.get("headers", {}).get("location", "")
        entry["_resourceType"] = params.get("type", entry.get("_resourceType", "Other"))

        mime = response.get("mimeType", "application/octet-stream")
        entry["response"]["content"]["mimeType"] = mime

        # Protocol
        protocol = response.get("protocol", "http/1.1").upper()
        if protocol.startswith("H3") or protocol == "HTTP/3":
            protocol = "h3"
        elif protocol.startswith("H2") or protocol == "HTTP/2":
            protocol = "h2"
        entry["request"]["httpVersion"] = protocol
        entry["response"]["httpVersion"] = protocol

        # Timing from Playwright response timing
        timing = response.get("timing", {})
        if timing:
            request_time = entry.get("_timestamp", 0.0)
            send_start = timing.get("sendStart", 0)
            send_end = timing.get("sendEnd", 0)
            receive_start = timing.get("receiveHeadersEnd", 0)

            entry["timings"]["dns"] = max(0, timing.get("dnsEnd", 0) - timing.get("dnsStart", -1))
            entry["timings"]["connect"] = max(0, timing.get("connectEnd", 0) - timing.get("connectStart", -1))
            entry["timings"]["ssl"] = max(0, timing.get("sslEnd", 0) - timing.get("sslStart", -1))
            entry["timings"]["send"] = max(0, send_end - send_start)
            entry["timings"]["wait"] = max(0, receive_start - send_end)
            entry["_responseTimestamp"] = ts

        entry["_responseReceived"] = True

    def _on_response_extra(self, params: Dict):
        """Supplement response with extra headers from CDP."""
        request_id = params.get("requestId", "")
        if request_id not in self._entries:
            return
        extra_headers = params.get("headers", {})
        if extra_headers:
            existing = {
                h["name"].lower(): h for h in self._entries[request_id]["response"]["headers"]
            }
            for name, value in extra_headers.items():
                existing[name.lower()] = {"name": name, "value": value}
            self._entries[request_id]["response"]["headers"] = list(existing.values())
            merged = {h["name"]: h["value"] for h in self._entries[request_id]["response"]["headers"]}
            self._entries[request_id]["response"]["cookies"] = _parse_cookies(
                merged, is_request=False
            )
        # Header sizes
        headers_text = params.get("headersText", "")
        if headers_text:
            self._entries[request_id]["response"]["headersSize"] = len(
                headers_text.encode("utf-8")
            )

    def _on_loading_finished(self, params: Dict):
        request_id = params.get("requestId", "")
        if request_id not in self._entries:
            return
        entry = self._entries[request_id]
        ts = params.get("timestamp", 0.0)
        encoded_data_length = params.get("encodedDataLength", 0)

        entry["response"]["bodySize"] = encoded_data_length
        entry["response"]["content"]["size"] = params.get("dataLength", encoded_data_length)
        entry["_loadingFinishedTimestamp"] = ts
        entry["_finished"] = True

        # Compute total time
        start_ts = entry.get("_timestamp", 0.0)
        if start_ts and ts:
            total_ms = (ts - start_ts) * 1000
            entry["time"] = round(total_ms, 3)
            # Fill wait timing if not set
            if entry["timings"]["wait"] < 0:
                entry["timings"]["wait"] = max(0, total_ms - max(0, entry["timings"]["send"]))
            if entry["timings"]["receive"] < 0:
                resp_ts = entry.get("_responseTimestamp", ts)
                entry["timings"]["receive"] = max(0, (ts - resp_ts) * 1000)

    def _on_loading_failed(self, params: Dict):
        request_id = params.get("requestId", "")
        if request_id not in self._entries:
            return
        self._entries[request_id]["_failed"] = True
        self._entries[request_id]["_error"] = params.get("errorText", "Unknown error")

    async def _fetch_body(self, request_id: str) -> Optional[str]:
        """Attempt to fetch response body via CDP."""
        if not self._cdp:
            return None
        try:
            result = await self._cdp.send(
                "Network.getResponseBody", {"requestId": request_id}
            )
            body = result.get("body", "")
            is_base64 = result.get("base64Encoded", False)
            if is_base64:
                return body  # Keep as base64
            return body
        except Exception:
            return None

    async def build_har(self, page_url: str = "", page_title: str = "") -> Dict:
        """
        Build and return the complete HAR data structure.
        Optionally fetches response bodies.
        """
        entries = []

        for request_id, entry in self._entries.items():
            # Fetch response body if enabled
            if self._capture_bodies and entry.get("_responseReceived"):
                body = await self._fetch_body(request_id)
                if body is not None:
                    entry["response"]["content"]["text"] = body

            # Build final HAR entry
            timings = entry.get("timings", {})
            # Ensure all timing values are >= 0 or -1
            for key in ["blocked", "dns", "connect", "send", "wait", "receive", "ssl"]:
                if timings.get(key, -1) < -1:
                    timings[key] = -1

            har_entry = {
                "startedDateTime": entry.get("startedDateTime", _now_iso()),
                "time": max(0, entry.get("time", 0)),
                "request": entry["request"],
                "response": entry["response"],
                "cache": {},
                "timings": timings,
                "_resourceType": entry.get("_resourceType", "other").lower(),
            }
            entries.append(har_entry)

            # Add redirect chain entries
            for redirect in entry.get("_redirects", []):
                redirect_entry = {
                    "startedDateTime": redirect.get("startedDateTime", _now_iso()),
                    "time": max(0, redirect.get("time", 0)),
                    "request": redirect.get("request", {}),
                    "response": redirect.get("response", {}),
                    "cache": {},
                    "timings": redirect.get("timings", {"send": 0, "wait": 0, "receive": 0}),
                    "_resourceType": "redirect",
                }
                entries.append(redirect_entry)

        # Sort by startedDateTime
        entries.sort(key=lambda e: e.get("startedDateTime", ""))

        page_start_ms = 0.0
        if entries:
            pass  # Could compute relative timing

        har = {
            "log": {
                "version": "1.2",
                "creator": {
                    "name": "Web Scraper (Chrome DevTools Protocol)",
                    "version": self._creator_version,
                    "comment": "Captured via CDP - mirrors Chrome DevTools HAR export",
                },
                "browser": {
                    "name": "Chrome",
                    "version": "Unknown",
                },
                "pages": [
                    {
                        "startedDateTime": self._page_start_dt,
                        "id": "page_1",
                        "title": page_title or page_url,
                        "pageTimings": {
                            "onContentLoad": -1,
                            "onLoad": -1,
                        },
                    }
                ],
                "entries": entries,
            }
        }
        return har

    async def save(self, output_path: Path, page_url: str = "", page_title: str = ""):
        """Build and write the HAR file to disk."""
        har = await self.build_har(page_url=page_url, page_title=page_title)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(har, f, ensure_ascii=False, indent=2)
        return output_path

    async def stop(self):
        """Detach CDP session."""
        if self._cdp:
            try:
                await self._cdp.detach()
            except Exception:
                pass
            self._cdp = None
