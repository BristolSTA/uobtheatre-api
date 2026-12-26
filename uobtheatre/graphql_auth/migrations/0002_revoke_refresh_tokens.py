from django.db import migrations
from django.utils import timezone


def revoke_refresh_tokens(apps, schema_editor):
    """
    Log everyone out. Before now, swapped tokens and those of users who had
    logged out were never revoked, and can't be told apart from those in use.
    """
    RefreshToken = apps.get_model("refresh_token", "RefreshToken")
    RefreshToken.objects.filter(revoked__isnull=True).update(
        revoked=timezone.now()
    )


class Migration(migrations.Migration):

    dependencies = [
        ("graphql_auth", "0001_initial"),
        ("refresh_token", "0002_auto_20190130_0900"),
    ]

    operations = [
        migrations.RunPython(revoke_refresh_tokens, migrations.RunPython.noop),
    ]
