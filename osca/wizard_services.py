"""Draft persistence only. Publishing/revisions/archiving stay in announcements.services."""
import json
import re
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from announcements.forms import store_validation_report
from announcements.models import Announcement, AnnouncementAuditLog, AnnouncementRequirementImage
from announcements.services import BeneficiaryCSVValidationError, validate_beneficiary_csv
from announcements.sms import save_sms_batch
from announcements.uploads import validate_image
from .access import can_access_portal
from .wizard_forms import DraftForm


class DraftConflict(Exception):
    pass


class DraftInvalid(Exception):
    def __init__(self, errors, report_token=""):
        self.errors, self.report_token = errors, report_token


def require_permission(user, codename):
    if not can_access_portal(user) or not user.has_perm('announcements.' + codename):
        raise PermissionDenied


def creation_token(user):
    return signing.dumps({'actor': user.pk, 'key': uuid4().hex}, salt='osca-create')


def requirement_rows(post):
    images = {(r.audience, r.requirement_text): r for r in post.requirement_images.all()} if post.pk else {}
    rows = []
    for audience, text in [('senior', post.required_documents), ('proxy', post.proxy_requirements)]:
        for requirement in text.splitlines():
            if not requirement.strip():
                continue
            image = images.get((audience, requirement.strip()))
            rows.append({'key': uuid4().hex, 'audience': audience, 'text': requirement.strip(),
                         'reference_id': image.pk if image else None})
    return rows


def _requirements(data, files, post, actor):
    try:
        rows = json.loads(data.get('requirements', '[]'))
    except (TypeError, ValueError):
        raise DraftInvalid({'requirements': ['Invalid requirements data.']})
    if not isinstance(rows, list) or len(rows) > 100:
        raise DraftInvalid({'requirements': ['Use no more than 100 requirements.']})
    references = {r.pk: r for r in post.requirement_images.all()} if post.pk else {}
    seen, keys, result = set(), set(), []
    for row in rows:
        if not isinstance(row, dict):
            raise DraftInvalid({'requirements': ['Invalid requirement.']})
        text = str(row.get('text', '')).strip()
        key, audience = str(row.get('key', '')), row.get('audience')
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', key) or key in keys or audience not in ('senior', 'proxy'):
            raise DraftInvalid({'requirements': ['Invalid requirement key or audience.']})
        keys.add(key)
        if not text or len(text) > 300 or '\n' in text or '\r' in text or (audience, text) in seen:
            raise DraftInvalid({'requirements': ['Requirements must be unique, nonempty single lines of up to 300 characters.']})
        seen.add((audience, text))
        ref_id = row.get('reference_id')
        if ref_id is not None and (type(ref_id) is not int or ref_id not in references):
            raise DraftInvalid({'requirements': ['Reference image does not belong to this announcement.']})
        previous = references.get(ref_id)
        image = previous.image.name if previous and not row.get('remove_image') else None
        upload = files.get('reference_' + key)
        if upload:
            require_permission(actor, 'add_announcementrequirementimage' if not previous else 'change_announcementrequirementimage')
            try:
                image = validate_image(upload)
            except ValidationError as error:
                raise DraftInvalid({'requirements': error.messages})
        if previous and (row.get('remove_image') or text != previous.requirement_text or audience != previous.audience):
            require_permission(actor, 'change_announcementrequirementimage')
        result.append({**row, 'text': text, 'image': image, 'previous': previous})
    retained = {r['previous'].pk for r in result if r['previous'] and r['image']}
    if set(references) - retained:
        require_permission(actor, 'delete_announcementrequirementimage')
    return result


def save_draft(request, post_id=None):
    """Atomic allowlisted save, optimistic version check, and retry-safe creation."""
    actor = request.user
    require_permission(actor, 'change_announcement' if post_id else 'add_announcement')
    written_files = []
    try:
        with transaction.atomic():
            if post_id:
                post = Announcement.objects.select_for_update().get(pk=post_id)
                if post.workflow_state != Announcement.WorkflowState.DRAFT:
                    raise DraftConflict('This announcement is no longer a draft. Create a revision to edit it.')
                if request.POST.get('version') != post.updated_at.isoformat():
                    raise DraftConflict('A newer version was saved. Reload the draft before editing; your changes have not overwritten it.')
                key = None
            else:
                try:
                    token = signing.loads(request.POST.get('creation_token', ''), salt='osca-create', max_age=86400)
                except signing.BadSignature:
                    raise DraftInvalid({'__all__': ['The new-draft session expired. Reload the page.']})
                if token.get('actor') != actor.pk:
                    raise PermissionDenied
                # Serialize retries for this actor without adding a database field.
                get_user_model().objects.select_for_update().get(pk=actor.pk)
                key = token['key']
                existing = AnnouncementAuditLog.objects.filter(actor=actor, action='draft_created', metadata__creation_key=key).first()
                if existing:
                    raise DraftConflict(f'This draft was already saved. Resume it from Announcements (record {existing.announcement_id}).')
                post = Announcement(created_by=actor, publish_date=timezone.localdate())
            data = request.POST.copy()
            if not data.get('publish_date') and not post_id and data.get('action') == 'save':
                data['publish_date'] = timezone.localdate().isoformat()
            complete = data.get('action') == 'validate' or (data.get('action') == 'next' and data.get('step') == '1')
            form = DraftForm(data, request.FILES, instance=post, request=request, complete=complete)
            if not form.is_valid():
                raise DraftInvalid(dict(form.errors), form.validation_report_token)
            rows = _requirements(data, request.FILES, post, actor)
            post = form.save(commit=False)
            post.required_documents = '\n'.join(r['text'] for r in rows if r['audience'] == 'senior')
            post.proxy_requirements = '\n'.join(r['text'] for r in rows if r['audience'] == 'proxy')
            # New file storage names are remembered so rollback cannot leave unreferenced uploads.
            for name in ('photo', 'list_file', 'pdf_file'):
                field = getattr(post, name)
                if field and not field._committed:
                    field.save(field.name, field.file, save=False)
                    written_files.append((field.storage, field.name))
            post.save()
            # Rebuild only the mapping rows; old files are retained because revisions can share them.
            old = list(post.requirement_images.all())
            unchanged = {(r.audience, r.requirement_text, r.image.name) for r in old}
            intended = {(r['audience'], r['text'], r['image']) for r in rows if isinstance(r['image'], str)}
            all_unchanged = len(intended) == len([r for r in rows if r['image']]) and intended == unchanged
            if not all_unchanged:
                require_permission(actor, 'change_announcementrequirementimage')
                post.requirement_images.all().delete()
                for row in rows:
                    if not row['image']:
                        row['reference_id'] = None
                        continue
                    ref = AnnouncementRequirementImage(announcement=post, audience=row['audience'], requirement_text=row['text'], image=row['image'])
                    if not ref.image._committed:
                        ref.image.save(ref.image.name, ref.image.file, save=False)
                        written_files.append((ref.image.storage, ref.image.name))
                    ref.save()
                    row['reference_id'] = ref.pk
            else:
                by_text = {(r.audience, r.requirement_text): r.pk for r in old}
                for row in rows:
                    row['reference_id'] = by_text.get((row['audience'], row['text']))
            if form.senior_ids is None and post.list_file:
                try:
                    with post.list_file.open('rb') as source:
                        form.senior_ids = validate_beneficiary_csv(source)
                except BeneficiaryCSVValidationError as error:
                    raise DraftInvalid(
                        {'list_file': error.messages},
                        store_validation_report(request, error),
                    )
                except OSError:
                    raise DraftInvalid({'list_file': ['The saved beneficiary file is unavailable. Upload it again.']})
            sms_batch = save_sms_batch(post, actor, data, form.senior_ids or [])
            sms_counts = {
                status: sms_batch.recipients.filter(status=status).count()
                for status in ('ready', 'missing', 'invalid', 'duplicate')
            }
            metadata = {
                'step': data.get('step', '1'),
                'sms_simulation_enabled': sms_batch.enabled,
                'sms_simulation_recipients': sum(sms_counts.values()),
            }
            if key:
                metadata['creation_key'] = key
            AnnouncementAuditLog.objects.create(announcement=post, actor=actor, action='draft_created' if key else 'draft_saved', revision_number=post.revision_number, metadata=metadata)
            return post, [{k: r.get(k) for k in ('key', 'text', 'audience', 'reference_id')} for r in rows], form.senior_ids
    except Exception:
        for storage, name in written_files:
            storage.delete(name)
        raise
