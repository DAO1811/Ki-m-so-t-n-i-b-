from django.apps import AppConfig
from django.db.models.signals import post_migrate


def ensure_groups(sender, **kwargs):
    """Two ready-made groups; an existing group is never changed."""
    if sender.name != "rental":
        return
    from django.contrib.auth.models import Group, Permission

    from .access import MANAGER_GROUP, STAFF_GROUP

    perms = {
        p.codename: p
        for p in Permission.objects.filter(
            content_type__app_label="rental",
            codename__in=["use_rental", "manage_rental"],
        )
    }
    if len(perms) < 2:
        return
    for name, codes in (
        (STAFF_GROUP, ["use_rental"]),
        (MANAGER_GROUP, ["use_rental", "manage_rental"]),
    ):
        group, created = Group.objects.get_or_create(name=name)
        if created:
            group.permissions.set([perms[c] for c in codes])


class RentalConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "rental"
    verbose_name = "Cho thuê đồ"

    def ready(self):
        post_migrate.connect(ensure_groups, sender=self, dispatch_uid="rental.groups")
        try:  # optional: readable rows in the software's activity log
            from activity_log.catalog import register
        except ImportError:
            return
        from .activity import ACTIVITY

        register(**ACTIVITY)
