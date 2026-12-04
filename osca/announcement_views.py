import mimetypes
from pathlib import Path
from django.contrib import messages
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from announcements.forms import REPORT_SESSION_KEY, store_validation_report
from announcements.models import Announcement, AnnouncementAuditLog, AnnouncementSMSRecipient
from announcements.sms import sms_payload
from announcements.dispatch import queue_sms_dispatch
from announcements.services import publication_summary, publish_announcement, create_announcement_revision, archive_announcement, remove_announcement
from .access import OSCAMemberRequiredMixin
from .views import DashboardView
from .wizard_forms import DraftForm
from .wizard_services import require_permission, save_draft, requirement_rows, workflow_step_states, creation_token, DraftConflict, DraftInvalid


def file_urls(post):
    return {name: {'name': Path(getattr(post, name).name).name, 'url': reverse('osca:announcement_file', args=[post.pk, name])}
            for name in ('photo', 'list_file', 'pdf_file') if getattr(post, name)}


def add_reference_urls(post, rows):
    for row in rows:
        row['url'] = reverse('osca:requirement_file', args=[post.pk, row['reference_id']]) if row.get('reference_id') else ''
    return rows


def sms_response(post):
    payload = sms_payload(post)
    payload['recipients_url'] = reverse('osca:announcement_sms_recipients', args=[post.pk]) if post.pk else ''
    return payload


class AnnouncementListView(DashboardView):
    template_name = 'osca/announcement_list.html'


@method_decorator(never_cache, name='dispatch')
class AnnouncementView(OSCAMemberRequiredMixin, View):
    def get_post(self, request, pk, permission='view_announcement', lock=False):
        require_permission(request.user, permission)
        qs = Announcement.objects.select_for_update() if lock else Announcement.objects
        return get_object_or_404(qs, pk=pk)


class WizardView(AnnouncementView):
    def get(self, request, pk=None):
        require_permission(request.user, 'change_announcement' if pk else 'add_announcement')
        post = self.get_post(request, pk) if pk else Announcement(created_by=request.user, publish_date=timezone.localdate())
        if pk and post.workflow_state != 'draft':
            return redirect('osca:announcement_detail', pk=pk)
        rows = add_reference_urls(post, requirement_rows(post)) if pk else []
        initial = {
            'id': post.pk, 'version': post.updated_at.isoformat() if pk else '',
            'save_url': reverse('osca:announcement_save', args=[pk]) if pk else reverse('osca:announcement_create_save'),
            'edit_url': reverse('osca:announcement_edit', args=[pk]) if pk else '',
            'exit_url': reverse('osca:announcements'), 'requirements': rows,
            'files': file_urls(post) if pk else {},
            'creation_token': creation_token(request.user) if not pk else '',
            'sms': sms_response(post),
            'step_states': workflow_step_states(post),
        }
        return render(request, 'osca/wizard.html', {'form': DraftForm(instance=post), 'announcement': post, 'initial': initial,
            'can_add_benefit': request.user.has_perm('benefits.add_benefit'),
            'steps': [(1,'Announcement'),(2,'Payout Details'),(3,'Requirements'),(4,'Beneficiaries List'),(5,'SMS Batch'),(6,'Validation')]})


class SaveDraftView(AnnouncementView):
    def post(self, request, pk=None):
        if request.POST.get('action') not in ('save', 'next', 'validate') or request.POST.get('step') not in ('1','2','3','4','5','6'):
            return JsonResponse({'errors': {'__all__': ['Invalid save action or step.']}}, status=400)
        try:
            post, rows, senior_ids = save_draft(request, pk)
        except Announcement.DoesNotExist:
            raise Http404
        except DraftConflict as error:
            return JsonResponse({'errors': {'__all__': [str(error)]}}, status=409)
        except DraftInvalid as error:
            return JsonResponse({'errors': error.errors, 'report_url': reverse('osca:validation_report', args=[error.report_token]) if error.report_token else ''}, status=422)
        except ValidationError as error:
            return JsonResponse({'errors': getattr(error, 'message_dict', {'__all__': error.messages})}, status=422)
        response = {'id': post.pk, 'version': post.updated_at.isoformat(), 'files': file_urls(post),
                    'requirements': add_reference_urls(post, rows),
                    'save_url': reverse('osca:announcement_save', args=[post.pk]),
                    'edit_url': reverse('osca:announcement_edit', args=[post.pk]),
                    'publish_url': reverse('osca:announcement_publish', args=[post.pk]),
                    'publish_date': post.publish_date.isoformat(),
                    'sms': sms_response(post),
                    'step_states': workflow_step_states(post),
                    'benefit': {'id': post.benefit_id, 'name': post.benefit.name} if post.benefit_id else None}
        if request.POST.get('action') == 'validate':
            context = review_context(request, post)
            AnnouncementAuditLog.objects.create(announcement=post, actor=request.user, action='previewed', revision_number=post.revision_number, metadata={'valid': context['valid'], 'beneficiary_count': context['summary']['beneficiary_count']})
            response.update({'review_html': render_to_string('osca/components/announcement_review.html', context, request=request),
                             'review_token': context['review_token'], 'valid': context['valid']})
        else:
            # Saved lists are rechecked on review/publish; no inclusion records are created by saving.
            response['beneficiary_count'] = len(senior_ids) if senior_ids is not None else None
        return JsonResponse(response)


def review_context(request, post):
    summary = publication_summary(post)
    errors = list(summary['validation_errors'])
    if summary['validation_error']:
        errors.extend(summary['validation_error'].messages)
    if post.list_file and (not post.benefit_id or post.post_type != 'main'):
        errors.append('A beneficiary list requires a main announcement with a benefit.')
    if post.show_list_to_seniors and not post.pdf_file:
        errors.append('Upload a redacted PDF before enabling its visibility.')
    valid = not errors
    token = signing.dumps({'id': post.pk, 'version': post.updated_at.isoformat(), 'actor': request.user.pk}, salt='osca-review') if valid and post.workflow_state == 'draft' else ''
    report = store_validation_report(request, summary['validation_error']) if summary['validation_error'] else ''
    return {'announcement': post, 'summary': summary, 'sms': sms_response(post), 'errors': errors, 'valid': valid, 'review_token': token,
            'files': file_urls(post), 'requirements': add_reference_urls(post, requirement_rows(post)),
            'report_url': reverse('osca:validation_report', args=[report]) if report else '',
            'can_publish': request.user.has_perm('announcements.publish_announcement')}


@method_decorator(never_cache, name='dispatch')
class SMSRecipientListView(AnnouncementView):
    def get(self, request, pk):
        post = self.get_post(request, pk, 'change_announcement')
        query = request.GET.get('q', '')[:100].strip()
        try:
            rows = post.sms_batch.recipients.all()
        except AttributeError:
            rows = AnnouncementSMSRecipient.objects.none()
        if query:
            rows = rows.filter(Q(senior_id_snapshot__icontains=query) | Q(full_name__icontains=query))
        page_obj = Paginator(rows.order_by('senior_id_snapshot'), 25).get_page(request.GET.get('page'))
        return JsonResponse({
            'rows': [{
                'senior_id': row.senior_id_snapshot, 'full_name': row.full_name,
                'contact_number': row.contact_number or 'Not registered',
                'status': row.status, 'status_label': row.get_status_display(),
            } for row in page_obj],
            'query': query, 'page': page_obj.number,
            'pages': page_obj.paginator.num_pages, 'total': page_obj.paginator.count,
        })


class AnnouncementDetailView(AnnouncementView):
    def get(self, request, pk):
        post = self.get_post(request, pk)
        context = review_context(request, post)
        if request.user.has_perm('announcements.view_announcementauditlog'):
            context['history'] = post.audit_logs.select_related('actor')[:30]
        context['revisions'] = post.revisions.all()
        context['version'] = post.updated_at.isoformat()
        return render(request, 'osca/announcement_detail.html', context)


class BulkRemoveView(AnnouncementView):
    """Soft-remove a validated set of announcement versions as one operation."""

    def post(self, request):
        require_permission(request.user, 'remove_announcement')
        raw_ids = request.POST.getlist('announcement_id')
        versions = request.POST.getlist('announcement_version')
        try:
            if request.POST.get('confirm') != 'yes':
                raise ValidationError('Confirm removal of the selected announcements.')
            if not raw_ids or len(raw_ids) != len(versions) or len(raw_ids) > 100:
                raise ValidationError('Select one or more valid announcements to remove.')
            announcement_ids = [int(value) for value in raw_ids]
            if len(set(announcement_ids)) != len(announcement_ids):
                raise ValidationError('Each announcement may only be selected once.')

            with transaction.atomic():
                locked = Announcement.objects.select_for_update().filter(
                    pk__in=announcement_ids
                )
                posts = {post.pk: post for post in locked}
                if len(posts) != len(announcement_ids):
                    raise ValidationError(
                        'One or more selected announcements no longer exist. Refresh and try again.'
                    )
                for announcement_id, version in zip(announcement_ids, versions):
                    post = posts[announcement_id]
                    if post.removed_at:
                        raise ValidationError(
                            'One or more selected announcements were already removed. Refresh and try again.'
                        )
                    if version != post.updated_at.isoformat():
                        raise ValidationError(
                            'One or more selected announcements changed. Refresh and review your selection.'
                        )
                for announcement_id in announcement_ids:
                    # The service rechecks the permission for every selected record.
                    remove_announcement(posts[announcement_id], request.user)
        except (TypeError, ValueError, ValidationError) as error:
            message = (
                error.messages[0]
                if isinstance(error, ValidationError)
                else 'Select one or more valid announcements to remove.'
            )
            messages.error(request, message)
            return redirect('osca:announcements')

        count = len(announcement_ids)
        messages.success(
            request,
            'Announcement successfully removed.'
            if count == 1
            else f'{count} announcements successfully removed.',
        )
        return redirect('osca:announcements')


class RemoveView(AnnouncementView):
    def post(self, request, pk):
        with transaction.atomic():
            post = self.get_post(request, pk, 'remove_announcement', lock=True)
            try:
                if (
                    request.POST.get('confirm') != 'yes'
                    or request.POST.get('version') != post.updated_at.isoformat()
                ):
                    raise ValidationError(
                        'Confirm removal of the latest version of this announcement.'
                    )
                remove_announcement(post, request.user)
            except ValidationError as error:
                return render(
                    request,
                    'osca/action_error.html',
                    {'errors': error.messages, 'announcement': post},
                    status=409,
                )
        messages.success(request, 'Announcement successfully removed.')
        return redirect('osca:announcements')


class PublishView(AnnouncementView):
    def post(self, request, pk):
        require_permission(request.user, 'publish_announcement')
        try:
            token = signing.loads(request.POST.get('review_token', ''), salt='osca-review', max_age=3600)
            with transaction.atomic():
                post = self.get_post(request, pk, 'publish_announcement', lock=True)
                if token != {'id': pk, 'version': post.updated_at.isoformat(), 'actor': request.user.pk} or request.POST.get('confirm') != 'yes':
                    raise ValidationError('Review the latest saved version and confirm publication.')
                published = publish_announcement(post, request.user)
                queue_sms_dispatch(
                    published,
                    request.user,
                    confirmed=request.POST.get('sms_confirm') == 'yes',
                )
        except (signing.BadSignature, ValidationError) as error:
            return JsonResponse({'errors': {'__all__': error.messages if isinstance(error, ValidationError) else ['Review expired. Validate the announcement again.']}}, status=409)
        return JsonResponse({'url': reverse('osca:announcement_detail', args=[pk])})


class RevisionView(AnnouncementView):
    def post(self, request, pk):
        post = self.get_post(request, pk, 'create_announcement_revision')
        try:
            revision = create_announcement_revision(post, request.user)
        except ValidationError as error:
            return render(request, 'osca/action_error.html', {'errors': error.messages, 'announcement': post}, status=409)
        return redirect('osca:announcement_edit', pk=revision.pk)


class ArchiveView(AnnouncementView):
    def post(self, request, pk):
        with transaction.atomic():
            post = self.get_post(request, pk, 'archive_announcement', lock=True)
            try:
                if request.POST.get('confirm') != 'yes' or request.POST.get('version') != post.updated_at.isoformat():
                    raise ValidationError('Confirm archiving the latest version of this announcement.')
                archive_announcement(post, request.user)
            except ValidationError as error:
                return render(request, 'osca/action_error.html', {'errors': error.messages, 'announcement': post}, status=409)
        return redirect('osca:announcement_detail', pk=pk)


class AnnouncementFileView(AnnouncementView):
    def get(self, request, pk, field=None, reference_id=None):
        post = self.get_post(request, pk)
        if reference_id:
            file = get_object_or_404(post.requirement_images, pk=reference_id).image
        elif field in ('photo', 'pdf_file', 'list_file'):
            if field == 'list_file':
                require_permission(request.user, 'view_inclusionrecord')
            file = getattr(post, field)
        else:
            raise Http404
        if not file:
            raise Http404
        try:
            response = FileResponse(file.open('rb'), content_type=mimetypes.guess_type(file.name)[0] or 'application/octet-stream', as_attachment=field in ('list_file','pdf_file'), filename=Path(file.name).name)
        except OSError:
            raise Http404
        response['X-Content-Type-Options'] = 'nosniff'
        response['Content-Security-Policy'] = "default-src 'none'; sandbox"
        return response


class ValidationReportView(AnnouncementView):
    def get(self, request, token):
        require_permission(request.user, 'change_announcement')
        report = request.session.get(REPORT_SESSION_KEY, {}).get(token)
        if report is None:
            raise Http404
        response = HttpResponse(report, content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="beneficiary-validation-errors.csv"'
        response['X-Content-Type-Options'] = 'nosniff'
        return response
