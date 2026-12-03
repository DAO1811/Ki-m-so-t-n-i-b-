"""Read-only storage measurements; never infer a cloud plan from database size."""

import hashlib
from collections import defaultdict

from django.conf import settings
from django.core.cache import caches
from django.db import DatabaseError, connection, transaction
from django.db.models import Count, Sum
from django.utils import timezone

from inventory.models import StoredFile

cache = caches["storage"]


def cache_key():
    identity = repr(
        tuple(
            connection.settings_dict.get(k) for k in ("ENGINE", "HOST", "PORT", "NAME")
        )
    )
    return "storage-audit-v2:" + hashlib.sha256(identity.encode()).hexdigest()


def battery(used, limit):
    """Battery-style gauge (owner request 01/12/2026): share of a quota used."""
    if used is None or not limit:
        return None
    percent = min(used * 100 / limit, 100)
    return {
        "used_bytes": used,
        "remaining_bytes": max(limit - used, 0),
        "percent": round(percent, 1),
        "value": f"{percent:.1f}",
        "width": f"{max(percent, 1.5):.1f}",  # CSS needs a dot, keep it visible
        "level": "high" if percent >= 90 else "warn" if percent >= 70 else "ok",
    }


def measure_storage():
    """Return sizes and counts, without credentials, filenames, or business rows."""
    with transaction.atomic():
        tables = []
        total = None
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                # Use transaction-local settings so a pool never inherits them.
                cursor.execute("SET LOCAL statement_timeout = '8s'")
                cursor.execute("SELECT pg_database_size(current_database())")
                total = cursor.fetchone()[0]
                # Every database on this branch, templates included: Neon's
                # logical size counts them all (checked 01/12/2026: 44.29 MB
                # here vs 44.90 MB reported by Neon for the production branch).
                branch_total = None
                cursor.execute("SAVEPOINT storage_branch")
                try:
                    cursor.execute(
                        "SELECT COALESCE(sum(pg_database_size(oid)),0)::bigint, count(*) "
                        "FROM pg_database"
                    )
                    branch_total, database_count = cursor.fetchone()
                    cursor.execute("RELEASE SAVEPOINT storage_branch")
                except DatabaseError:
                    cursor.execute("ROLLBACK TO SAVEPOINT storage_branch")
                    branch_total, database_count = None, None
                cursor.execute("""
                    SELECT n.nspname, c.relname, pg_total_relation_size(c.oid),
                           pg_indexes_size(c.oid), GREATEST(c.reltuples,0)::bigint
                    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                    WHERE c.relkind='r' AND n.nspname NOT LIKE 'pg_%'
                      AND n.nspname <> 'information_schema'
                    ORDER BY pg_total_relation_size(c.oid) DESC, n.nspname,c.relname
                """)
                tables = [
                    dict(
                        zip(
                            (
                                "schema",
                                "table",
                                "bytes",
                                "index_bytes",
                                "estimated_rows",
                            ),
                            row,
                        )
                    )
                    for row in cursor.fetchall()
                ]
                cursor.execute(
                    "SELECT count(*), COALESCE(sum(octet_length(data)),0) FROM inventory_storedfile WHERE data IS NOT NULL"
                )
                blob_count, blob_bytes = cursor.fetchone()
        else:
            branch_total, database_count = None, None
            # Do not present a local SQLite file as a production PostgreSQL measurement.
            blob_count = StoredFile.objects.filter(data__isnull=False).count()
            blob_bytes = sum(
                len(value)
                for value in StoredFile.objects.filter(data__isnull=False).values_list(
                    "data", flat=True
                )
            )
        files = list(
            StoredFile.objects.values("provider")
            .annotate(count=Count("id"), bytes=Sum("size"))
            .order_by("provider")
        )
    schemas = defaultdict(int)
    for table in tables:
        schemas[table["schema"]] += table["bytes"]
    # Pre-upgrade snapshots of every module (inventory, chat, deviations...).
    snapshot_schemas = [name for name in schemas if name.startswith("dhd_backup_")]
    snapshot_bytes = sum(schemas[name] for name in snapshot_schemas)
    configured_mb = getattr(settings, "DATABASE_STORAGE_LIMIT_MB", None)
    limit = int(configured_mb) * 1024 * 1024 if configured_mb else None
    profile = (
        getattr(settings, "CONFIRMED_DATABASE_STORAGE_PROFILE", None)
        if limit is None
        else None
    )
    project_limit = profile["limit_bytes"] if profile else None
    result = {
        "limit_bytes": limit or project_limit,
        "limit_scope": "database_budget"
        if limit
        else "project"
        if profile
        else "unknown",
        "limit_label": profile["limit_label"] if profile else None,
        "limit_profile": profile,
        "measured_at": timezone.now().isoformat(),
        "engine": connection.vendor,
        "database_bytes": total,
        "configured_limit_bytes": limit,
        "remaining_bytes": max(limit - total, 0)
        if limit is not None and total is not None
        else None,
        "percent": min(round(total * 100 / limit, 1), 100)
        if total is not None and limit
        else None,
        "snapshot_bytes": snapshot_bytes,
        "snapshot_count": len(snapshot_schemas),
        "branch_bytes": branch_total,
        "database_count": database_count,
        "system_bytes": max(branch_total - total, 0)
        if branch_total is not None and total is not None
        else None,
        # A Neon project quota counts the whole branch; a configured budget
        # is for this database only.
        "battery": battery(
            branch_total if not limit and branch_total is not None else total,
            limit or project_limit,
        ),
        "blob_count": blob_count,
        "blob_bytes": blob_bytes,
        "files": files,
        "schemas": [
            {"name": name, "bytes": size}
            for name, size in sorted(schemas.items(), key=lambda item: -item[1])
        ],
        "tables": tables[:50],
        "tables_count": len(tables),
    }
    cache.set(cache_key(), result, 600)
    return result
