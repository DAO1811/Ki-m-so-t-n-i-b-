"""Confirmed deployment limits, not automatic Neon plan detection.

The owner identified the production project and Free plan on 2026-10-21.
Neon's plan documentation was checked that day: 1 GB of Postgres per project.
Rechecked 2026-12-01 (docs updated 2026-11-29 and the Neon API): Neon's "1 GB"
is branch_logical_size_limit = 1024 MiB, so the byte value is 1024**3; the
staging project (same Free organization) has the same limit.
A different deployment/database remains unknown until explicitly configured.
"""

NEON_FREE_PROJECT_BYTES = 1024**3

CONFIRMED_PROFILES = {
    "kiemsoatnoibolemon.onrender.com": {
        "project_id": "bold-resonance-26000114",
        "plan": "Neon Free",
        "limit_bytes": NEON_FREE_PROJECT_BYTES,
        "limit_label": "1 GB",
        "confirmed_at": "2026-12-01",
        "source_url": "https://neon.com/docs/introduction/plans",
    },
    "kiemsoatnoibo-thu.onrender.com": {
        "project_id": "lucky-sea-83056004",
        "plan": "Neon Free",
        "limit_bytes": NEON_FREE_PROJECT_BYTES,
        "limit_label": "1 GB",
        "confirmed_at": "2026-12-01",
        "source_url": "https://neon.com/docs/introduction/plans",
    },
}


def storage_profile(hostname, database_host):
    """Apply only to the identified Render deployment using a Neon database."""
    if not str(database_host).lower().endswith(".neon.tech"):
        return None
    profile = CONFIRMED_PROFILES.get(str(hostname).lower())
    return dict(profile) if profile else None
