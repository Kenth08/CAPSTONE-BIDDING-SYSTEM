"""Extend the append-only trigger (0008) to the columns added in 0012.

The trigger lets exactly one UPDATE through: Django clearing user_id when an
account is deleted (on_delete=SET_NULL), and only if nothing else changed. It
compares columns by name, so without this the new user_role, module and status
columns could be rewritten through that one allowed path.
"""

from django.db import migrations

CREATE = """
CREATE OR REPLACE FUNCTION accounts_auditlog_append_only() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'audit log entries cannot be deleted';
    END IF;
    IF NEW.user_id IS NULL
       AND NEW.id = OLD.id AND NEW.action = OLD.action
       AND NEW.entity_type = OLD.entity_type AND NEW.entity_id = OLD.entity_id
       AND NEW.description = OLD.description
       AND NEW.ip_address IS NOT DISTINCT FROM OLD.ip_address
       AND NEW.created_at = OLD.created_at
       AND NEW.user_role = OLD.user_role
       AND NEW.module = OLD.module
       AND NEW.status = OLD.status THEN
        RETURN NEW;   -- the user account was deleted (on_delete=SET_NULL)
    END IF;
    RAISE EXCEPTION 'audit log entries cannot be edited';
END;
$$ LANGUAGE plpgsql;
"""

# The 0008 version of the function, restored on rollback.
PREVIOUS = """
CREATE OR REPLACE FUNCTION accounts_auditlog_append_only() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'audit log entries cannot be deleted';
    END IF;
    IF NEW.user_id IS NULL
       AND NEW.id = OLD.id AND NEW.action = OLD.action
       AND NEW.entity_type = OLD.entity_type AND NEW.entity_id = OLD.entity_id
       AND NEW.description = OLD.description
       AND NEW.ip_address IS NOT DISTINCT FROM OLD.ip_address
       AND NEW.created_at = OLD.created_at THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'audit log entries cannot be edited';
END;
$$ LANGUAGE plpgsql;
"""


def forwards(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(CREATE)


def backwards(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(PREVIOUS)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0012_user_temp_password_auditlog_fields"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
