"""Keep analytics pseudonymous; never send an address to a remote lookup service."""
import asyncio
import csv
import hmac
import logging
import re
from functools import lru_cache
from ipaddress import ip_address, ip_network
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.page_view import PageView

logger = logging.getLogger(__name__)
GEO_FILE = Path(__file__).resolve().parents[3] / "resources" / "geo" / "networks.csv"
_STATIC = frozenset("""
/ /admin/ /admin/admins /admin/ai-providers /admin/announcements /admin/audit-logs
/admin/experiences /admin/feedbacks /admin/interviews /admin/login /admin/media-tasks
/admin/resumes /admin/settings /admin/users /admin/waiting-list /analysis /analysis/history
/analysis/weaknesses /announcements /collections /dashboard /experiences /experiences/submit
/feedbacks /flashcards /forgot-password /image-studio /learning-notes /login /media-tools
/media-tools/audio-convert /media-tools/compress /media-tools/convert /media-tools/extract-audio /media-tools/gif /media-tools/merge /media-tools/redact /media-tools/trim /media-tools/watermark /mistakes /my/experiences /notifications /privacy /profile /register
/resume/upload /terms /waiting-list /waiting-list/verify
""".split())
_DYNAMIC = (
    "/shared/:token", "/interview/:id", "/interview/:id/live", "/interview/:id/report",
    "/experiences/:id", "/my/experiences/:id/edit", "/announcements/:id",
    "/learning-notes/edit/:id", "/learning-notes/:id", "/mistakes/:messageId/practice",
    "/admin/interviews/:id",
)
_PATTERNS = [(re.compile(re.sub(r":\w+", "[^/]+", route)), route) for route in _DYNAMIC]


def route_template(raw: str) -> str:
    path = raw.partition("?")[0].partition("#")[0].rstrip("/") or "/"
    if path == "/admin":
        return "/admin/"
    if path in _STATIC or path == "/learning-notes/edit":
        return path
    for pattern, route in _PATTERNS:
        if pattern.fullmatch(path):
            return route
    return "/unknown"


def _digest(kind: str, value: str) -> str:
    return hmac.digest(settings.SECRET_KEY.encode(), f"pageview:{kind}:{value}".encode(), "sha256").hex()


@lru_cache(maxsize=1)
def _networks(source: Path):
    # One map per prefix length; choose the longest matching prefix.
    index = {4: {}, 6: {}}
    try:
        with source.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                net = ip_network(row["cidr"])
                group = index[net.version].setdefault(int(net.netmask), {})
                group[int(net.network_address)] = (row["country"][:64] or None, row["province"][:128] or None)
    except FileNotFoundError:
        pass  # Offline data is optional. Never fall back to an external API.
    except (OSError, ValueError, KeyError, TypeError, csv.Error):
        logger.warning("Invalid local analytics network data; geo lookup disabled")
        return {4: [], 6: []}
    return {v: sorted(groups.items(), reverse=True) for v, groups in index.items()}


def _lookup(address):
    for mask, entries in _networks(GEO_FILE)[address.version]:
        match = entries.get(int(address) & mask)
        if match:
            return match
    return None, None


class TrackingService:
    async def save_pageview(
        self, db: AsyncSession, *, page_path: str, session_id: str | None, client_ip: str | None,
    ) -> None:
        try:
            address = ip_address(client_ip or "")
            address = getattr(address, "ipv4_mapped", None) or address
        except ValueError:
            address = None
        country = province = None
        if address and address.is_global and not address.is_multicast:
            country, province = await asyncio.to_thread(_lookup, address)
        db.add(PageView(
            page_path=route_template(page_path),
            session_id=_digest("session", session_id) if session_id else None,
            ip=_digest("ip", str(address)) if address else None,
            country=country, province=province,
        ))
        await db.commit()


tracking_service = TrackingService()
