"""Quick live check of the VRR OpenService: python scripts/live_check.py "Essen Hbf" "Gelsenkirchen Hbf"."""

from __future__ import annotations

import asyncio
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from custom_components.vrr_efa.api import VrrApiClient  # noqa: E402


async def main(start: str, dest: str) -> None:
    async with aiohttp.ClientSession(trust_env=True) as session:
        client = VrrApiClient(session)
        a = (await client.search_stops(start))[0]
        b = (await client.search_stops(dest))[0]
        print(f"Start: {a.name} ({a.id})  Ziel: {b.name} ({b.id})")
        print("\nAbfahrten:")
        for d in await client.departures(a.id, limit=8):
            print(
                f"  {d.time.astimezone():%H:%M} {d.line:>5} → {d.direction:<30} Gl. {d.platform or '-':<6} +{d.delay}  {'AUSFALL' if d.cancelled else ''}"
            )
        when = datetime.now(UTC) + timedelta(minutes=5)
        print("\nVerbindungen (ab +5 min):")
        for j in await client.journeys(a.id, b.id, count=3, when=when):
            print(
                f"  {j.departure.astimezone():%H:%M} → {j.arrival.astimezone():%H:%M}  {j.duration} min, {j.interchanges} Umstiege, {' / '.join(j.lines)}, Verspätung {j.departure_delay}"
            )


if __name__ == "__main__":
    asyncio.run(
        main(
            *(
                sys.argv[1:3]
                if len(sys.argv) > 2
                else ("Essen Hbf", "Gelsenkirchen Buer Rathaus")
            )
        )
    )
