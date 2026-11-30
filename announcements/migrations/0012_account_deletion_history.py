from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


FORWARD_GUARDS = """
CREATE OR REPLACE FUNCTION padasig_validate_inclusion() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE post_kind text;
DECLARE staff_member boolean;
BEGIN
    SELECT post_type INTO post_kind FROM announcements_announcement
        WHERE id = NEW.announcement_id FOR SHARE;
    IF post_kind IS DISTINCT FROM 'main' THEN
        RAISE EXCEPTION 'Inclusion records require a main announcement'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.updated_by_id IS NULL THEN
        IF TG_OP = 'INSERT' THEN
            RAISE EXCEPTION 'Inclusion records require staff confirmation'
                USING ERRCODE = '23514';
        END IF;
    ELSE
        SELECT is_staff INTO staff_member FROM accounts_user WHERE id = NEW.updated_by_id;
        IF staff_member IS DISTINCT FROM TRUE THEN
            RAISE EXCEPTION 'Inclusion records require staff confirmation'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION padasig_validate_announcement() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE staff_member boolean;
BEGIN
    IF NEW.created_by_id IS NULL THEN
        IF TG_OP = 'INSERT' THEN
            RAISE EXCEPTION 'Announcements require a staff author'
                USING ERRCODE = '23514';
        END IF;
    ELSE
        SELECT is_staff INTO staff_member FROM accounts_user WHERE id = NEW.created_by_id;
        IF staff_member IS DISTINCT FROM TRUE THEN
            RAISE EXCEPTION 'Announcements require a staff author'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    IF NEW.post_type <> 'main' AND EXISTS (
        SELECT 1 FROM announcements_inclusionrecord WHERE announcement_id = NEW.id
    ) THEN
        RAISE EXCEPTION 'Posts with inclusion records cannot become reminders'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

REVERSE_GUARDS = """
CREATE OR REPLACE FUNCTION padasig_validate_inclusion() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE post_kind text;
DECLARE staff_member boolean;
BEGIN
    SELECT post_type INTO post_kind FROM announcements_announcement WHERE id = NEW.announcement_id FOR SHARE;
    IF post_kind IS DISTINCT FROM 'main' THEN RAISE EXCEPTION 'Inclusion records require a main announcement' USING ERRCODE = '23514'; END IF;
    SELECT is_staff INTO staff_member FROM accounts_user WHERE id = NEW.updated_by_id;
    IF staff_member IS DISTINCT FROM TRUE THEN RAISE EXCEPTION 'Inclusion records require staff confirmation' USING ERRCODE = '23514'; END IF;
    RETURN NEW;
END;
$$;
CREATE OR REPLACE FUNCTION padasig_validate_announcement() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE staff_member boolean;
BEGIN
    SELECT is_staff INTO staff_member FROM accounts_user WHERE id = NEW.created_by_id;
    IF staff_member IS DISTINCT FROM TRUE THEN RAISE EXCEPTION 'Announcements require a staff author' USING ERRCODE = '23514'; END IF;
    IF NEW.post_type <> 'main' AND EXISTS (SELECT 1 FROM announcements_inclusionrecord WHERE announcement_id = NEW.id) THEN
        RAISE EXCEPTION 'Posts with inclusion records cannot become reminders' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""


def user_field(related_name, *, blank=True):
    return models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=blank,
        null=True,
        on_delete=django.db.models.deletion.SET_NULL,
        related_name=related_name,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0008_account_deletion_history"),
        ("announcements", "0011_textbee_sms_outbox"),
    ]

    operations = [
        migrations.AlterField(model_name="announcement", name="created_by", field=user_field("created_announcements")),
        migrations.AlterField(model_name="announcement", name="published_by", field=user_field("published_announcements")),
        migrations.AlterField(model_name="announcement", name="archived_by", field=user_field("archived_announcements")),
        migrations.AlterField(model_name="announcement", name="removed_by", field=user_field("removed_announcements")),
        migrations.AlterField(model_name="inclusionrecord", name="senior", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="inclusion_records", to="accounts.senior")),
        migrations.AlterField(model_name="inclusionrecord", name="updated_by", field=user_field("updated_inclusion_records")),
        migrations.AddField(model_name="inclusionrecord", name="is_anonymized", field=models.BooleanField(db_index=True, default=False)),
        migrations.AddConstraint(model_name="inclusionrecord", constraint=models.CheckConstraint(condition=models.Q(("senior__isnull", False), ("is_anonymized", True), _connector="OR"), name="inclusion_current_or_anonymized")),
        migrations.AlterField(model_name="announcementread", name="senior", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="announcement_reads", to="accounts.senior")),
        migrations.AddField(model_name="announcementread", name="is_anonymized", field=models.BooleanField(db_index=True, default=False)),
        migrations.AddConstraint(model_name="announcementread", constraint=models.CheckConstraint(condition=models.Q(("senior__isnull", False), ("is_anonymized", True), _connector="OR"), name="read_current_or_anonymized")),
        migrations.AlterField(model_name="announcementauditlog", name="actor", field=user_field("announcement_audit_events")),
        migrations.AddField(model_name="announcementauditlog", name="actor_label", field=models.CharField(blank=True, max_length=100)),
        migrations.AlterField(model_name="announcementnotificationdispatch", name="recorded_by", field=user_field("recorded_announcement_dispatches")),
        migrations.AlterField(model_name="announcementsmsbatch", name="created_by", field=user_field("created_sms_simulation_batches")),
        migrations.AlterField(model_name="announcementsmsbatch", name="updated_by", field=user_field("updated_sms_simulation_batches")),
        migrations.AlterField(model_name="announcementsmsrecipient", name="senior", field=models.ForeignKey(blank=True, db_column="senior_record_id", null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="sms_simulation_recipients", to="accounts.senior")),
        migrations.AddField(model_name="announcementsmsrecipient", name="is_suppressed", field=models.BooleanField(db_index=True, default=False)),
        migrations.AddConstraint(model_name="announcementsmsrecipient", constraint=models.CheckConstraint(condition=models.Q(("senior__isnull", False), ("is_suppressed", True), _connector="OR"), name="sms_recipient_current_or_suppressed")),
        migrations.RunSQL(FORWARD_GUARDS, REVERSE_GUARDS),
    ]
