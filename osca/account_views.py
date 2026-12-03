import secrets
import mimetypes
import csv
import io
from django.conf import settings
from collections import defaultdict
from urllib.parse import urlencode
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.db.models import Count, Max, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from accounts.models import Senior, ChangeLog, AdministrativeAudit, BulkSeniorImport, SeniorInvitation
from accounts.registration import create_senior_account
from accounts.administration import (
    account_state,
    audit,
    change_status,
    deletion_eligibility,
    ensure_administrator,
    is_administrator,
    permanently_delete_administrator,
    permanently_delete_senior,
    reset_password,
)
from announcements.models import Announcement, AnnouncementAuditLog, InclusionRecord, AnnouncementRead
from announcements.reporting import poster_presentation
from .access import OSCAMemberRequiredMixin
from .account_forms import SeniorRecordForm, StaffRecordForm, ActivityFilterForm
from .bulk_registration import (
    CSV_COLUMNS,
    BulkRegistrationError,
    create_accounts_from_batch,
    create_validation_batch,
    retry_failed_invitations,
)


def page(request, records):
    return Paginator(records, 20).get_page(request.GET.get('page'))


def action_label(action):
    return action.replace('_',' ').capitalize()


def label_logs(records):
    for record in records:
        record.label = action_label(record.action)
    return records


def present_senior(senior):
    """Attach display-only account state and initials without adding queries."""
    senior.state = account_state(senior)
    senior.state_key = senior.state.lower().replace(' setup', '')
    name_parts = senior.full_name.split()
    if not name_parts:
        senior.display_initials = ''
    elif len(name_parts) == 1:
        senior.display_initials = name_parts[0][:2].upper()
    else:
        senior.display_initials = (name_parts[0][0] + name_parts[-1][0]).upper()
    return senior


@method_decorator(never_cache, name='dispatch')
class AccountView(OSCAMemberRequiredMixin, View):
    pass


class SeniorListView(AccountView):
    def get(self, request):
        all_records = Senior.objects.select_related('user')
        records = all_records
        q = request.GET.get('q','')[:200].strip()
        state = request.GET.get('state','')
        if state not in {'active', 'pending', 'inactive'}:
            state = ''
        if q: records = records.filter(Q(senior_id__icontains=q)|Q(full_name__icontains=q))
        if state == 'inactive': records = records.filter(user__is_active=False)
        elif state == 'active': records = records.filter(user__is_active=True,onboarding_completed_at__isnull=False)
        elif state == 'pending': records = records.filter(user__is_active=True,onboarding_completed_at__isnull=True)
        counts = all_records.aggregate(
            total=Count('pk'),
            active=Count('pk', filter=Q(user__is_active=True, onboarding_completed_at__isnull=False)),
            pending=Count('pk', filter=Q(user__is_active=True, onboarding_completed_at__isnull=True)),
            inactive=Count('pk', filter=Q(user__is_active=False)),
        )
        result = page(request, records)
        for senior in result:
            present_senior(senior)
        total = counts['total']
        shares = {
            key: None if not total else round(counts[key] * 100 / total)
            for key in ('active', 'pending', 'inactive')
        }
        return render(request,'osca/seniors.html', {
            'page_obj': result,
            'q': q,
            'state': state,
            'total': total,
            'active': counts['active'],
            'pending': counts['pending'],
            'inactive': counts['inactive'],
            'shares': shares,
            'result_count': result.paginator.count,
        })


class SeniorCreateView(AccountView):
    def get(self, request):
        return self.show(request, SeniorRecordForm(), secrets.token_urlsafe(20))

    def show(self, request, form, key, status=200):
        token = signing.dumps({'actor':request.user.pk,'key':key},salt='senior-registration')
        return render(request,'osca/senior_form.html', {'form':form,'creation_token':token,'title':'Add senior','creating':True,'steps':[(1,'Personal Information'),(2,'Location'),(3,'Contact Information'),(4,'Account Credentials'),(5,'Review & Create')]},status=status)

    def post(self, request):
        try:
            token = signing.loads(request.POST.get('creation_token',''), salt='senior-registration',max_age=7200)
            if token['actor'] != request.user.pk: raise signing.BadSignature
        except (signing.BadSignature,KeyError):
            return render(request,'osca/account_error.html',{'error':'Registration expired. Reopen Add senior; no account was created.'},status=409)
        form = SeniorRecordForm(request.POST)
        if request.POST.get('confirm') != 'yes':
            form.is_valid(); form.add_error(None,'Review the registration and confirm account creation.')
        if form.is_valid():
            try:
                with transaction.atomic():
                    get_user_model().objects.select_for_update().get(pk=request.user.pk)
                    if AdministrativeAudit.objects.filter(actor=request.user,action='account_created',details__request_key=token['key']).exists():
                        raise ValidationError('This registration was already completed. Find the account in Senior Accounts.')
                    password = secrets.token_urlsafe(18)
                    senior = create_senior_account(
                        actor=request.user,
                        data=form.cleaned_data,
                        password=password,
                        audit_details={"request_key": token["key"], "source": "manual_registration"},
                    )
                return render(request,'osca/credential_result.html',{'password':password,'account':senior.senior_id,'destination':reverse('osca:senior_detail',args=[senior.pk])})
            except (IntegrityError, ValidationError) as error:
                form.add_error(None, 'This Senior ID or account username already exists.' if isinstance(error,IntegrityError) else error)
        return self.show(request,form,token['key'],422)


class BulkSeniorUploadView(AccountView):
    steps = [(1, "Upload CSV"), (2, "Review & Validate"), (3, "Create & Notify")]

    def render_page(self, request, *, batch=None, status=200):
        return render(request, "osca/senior_bulk.html", {
            "steps": self.steps,
            "current_step": 1,
            "batch": batch,
            "max_rows": settings.BULK_REGISTRATION_MAX_ROWS,
        }, status=status)

    def get(self, request):
        BulkSeniorImport.objects.filter(
            created_by=request.user,
            status=BulkSeniorImport.Status.VALIDATED,
            expires_at__lte=timezone.now(),
        ).update(validated_payload=[], status=BulkSeniorImport.Status.INVALID)
        return self.render_page(request)

    def post(self, request):
        upload = request.FILES.get("csv_file")
        if not upload:
            return self.render_page(request, batch={"file_error": "Select a UTF-8 CSV file."}, status=422)
        batch = create_validation_batch(actor=request.user, upload=upload)
        if batch.status == BulkSeniorImport.Status.INVALID:
            return self.render_page(request, batch=batch, status=422)
        return redirect("osca:senior_bulk_review", batch_id=batch.pk)


class BulkSeniorTemplateView(AccountView):
    def get(self, request):
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(CSV_COLUMNS)
        response = HttpResponse("\ufeff" + output.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="padasig-senior-registration-template.csv"'
        return response


class BulkSeniorErrorReportView(AccountView):
    def get(self, request, batch_id):
        batch = get_object_or_404(BulkSeniorImport, pk=batch_id, created_by=request.user)
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["row_number", "affected_field", "validation_message"])
        for error in batch.validation_errors:
            writer.writerow([error.get("row", ""), error.get("field", ""), error.get("message", "")])
        response = HttpResponse("\ufeff" + output.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="bulk-registration-errors-{batch.pk}.csv"'
        return response


class BulkSeniorReviewView(AccountView):
    steps = BulkSeniorUploadView.steps

    def get_batch(self, request, batch_id):
        return get_object_or_404(BulkSeniorImport, pk=batch_id, created_by=request.user)

    def get(self, request, batch_id):
        batch = self.get_batch(request, batch_id)
        if batch.status == BulkSeniorImport.Status.CREATED:
            return redirect("osca:senior_bulk_result", batch_id=batch.pk)
        if batch.status != BulkSeniorImport.Status.VALIDATED or batch.expires_at <= timezone.now():
            messages.error(request, "This import expired or is no longer valid. Upload the CSV again.")
            return redirect("osca:senior_bulk")
        return render(request, "osca/senior_bulk.html", {
            "steps": self.steps, "current_step": 2, "batch": batch,
            "preview_rows": batch.validated_payload,
        })


class BulkSeniorCreateView(BulkSeniorReviewView):
    def post(self, request, batch_id):
        batch = self.get_batch(request, batch_id)
        if request.POST.get("confirm") != "yes":
            return render(request, "osca/senior_bulk.html", {
                "steps": self.steps, "current_step": 2, "batch": batch,
                "preview_rows": batch.validated_payload,
                "confirmation_error": "Confirm that you reviewed the validated records.",
            }, status=422)
        try:
            create_accounts_from_batch(actor=request.user, batch_id=batch.pk)
        except (BulkRegistrationError, IntegrityError) as error:
            messages.error(request, "The import was not created. Account data changed after validation; upload the CSV again.")
            if isinstance(error, BulkRegistrationError) and error.row_errors:
                batch.validation_errors = error.row_errors
            batch.status = BulkSeniorImport.Status.INVALID
            batch.validated_payload = []
            batch.save(update_fields=["validation_errors", "status", "validated_payload"])
            return redirect("osca:senior_bulk")
        return redirect("osca:senior_bulk_result", batch_id=batch.pk)


class BulkSeniorResultView(BulkSeniorReviewView):
    def get(self, request, batch_id):
        batch = self.get_batch(request, batch_id)
        if batch.status != BulkSeniorImport.Status.CREATED:
            return redirect("osca:senior_bulk_review", batch_id=batch.pk)
        counts = batch.invitations.aggregate(
            sent=Count("pk", filter=Q(status=SeniorInvitation.Status.SENT)),
            pending=Count("pk", filter=Q(status__in=[SeniorInvitation.Status.PENDING, SeniorInvitation.Status.PROCESSING])),
            failed=Count("pk", filter=Q(status=SeniorInvitation.Status.FAILED)),
        )
        return render(request, "osca/senior_bulk.html", {
            "steps": self.steps, "current_step": 3, "batch": batch,
            "invitation_counts": counts,
        })


class BulkSeniorRetryView(BulkSeniorReviewView):
    def post(self, request, batch_id):
        batch = self.get_batch(request, batch_id)
        if batch.status != BulkSeniorImport.Status.CREATED:
            raise Http404
        retry_count = retry_failed_invitations(batch)
        AdministrativeAudit.objects.create(
            actor=request.user,
            action="bulk_invitation_retry_requested",
            details={"batch_id": str(batch.pk), "invitations_queued": retry_count},
        )
        messages.success(request, f"{retry_count} failed invitation(s) queued for retry.")
        return redirect("osca:senior_bulk_result", batch_id=batch.pk)


class SeniorEditView(AccountView):
    def get(self,request,pk):
        senior = present_senior(get_object_or_404(Senior.objects.select_related('user'),pk=pk))
        return render(request,'osca/senior_form.html',{'form':SeniorRecordForm(instance=senior),'title':'Edit senior','senior':senior})

    def post(self,request,pk):
        with transaction.atomic():
            senior = get_object_or_404(Senior.objects.select_for_update().select_related('user'),pk=pk)
            form = SeniorRecordForm(request.POST,instance=senior)
            if form.is_valid():
                form.save(); senior.user.email = form.cleaned_data['email']; senior.user.save(update_fields=['email'])
                if form.changed_data: audit(request.user,senior.user,'profile_updated',form.changed_data)
                messages.success(request,'Senior information updated.'); return redirect('osca:senior_detail',pk=pk)
        return render(request,'osca/senior_form.html',{'form':form,'title':'Edit senior','senior':present_senior(senior)},status=422)


class SeniorDetailView(AccountView):
    def get(self,request,pk):
        senior = get_object_or_404(Senior.objects.select_related('user'),pk=pk)
        tab = request.GET.get('tab','overview')
        records = None
        if tab == 'inclusions': records = senior.inclusion_records.select_related('announcement').order_by('-updated_at','-pk')
        elif tab == 'reads': records = AnnouncementRead.objects.filter(senior=senior).select_related('announcement').order_by('-read_at','-pk')
        elif tab == 'activity': records = senior.change_logs.all()
        else: tab = 'overview'
        result = page(request,records) if records is not None else None
        if tab == 'activity': label_logs(result)
        delete_allowed, delete_reason = deletion_eligibility(request.user, senior.user, 'senior')
        return render(request,'osca/senior_detail.html',{
            'senior':senior,'state':account_state(senior),'tab':tab,'page_obj':result,
            'delete_allowed':delete_allowed,'delete_reason':delete_reason,
        })


class AccountActionView(AccountView):
    def target(self,pk,kind):
        if kind == 'senior': return get_object_or_404(Senior.objects.select_related('user'),pk=pk).user
        if kind == 'staff': return get_object_or_404(get_user_model(),pk=pk,is_staff=True)
        raise Http404

    def get(self,request,kind,pk,action):
        if action not in ['activate','deactivate','reset','authorize']: raise Http404
        target = self.target(pk,kind)
        return render(request,'osca/account_confirm.html',{'target':target,'kind':kind,'pk':pk,'action':action,'label':{'activate':'Activate account','deactivate':'Deactivate account','reset':'Reset password','authorize':'Authorize Administrator access'}[action]})

    def post(self,request,kind,pk,action):
        target = self.target(pk,kind)
        destination = reverse('osca:senior_detail',args=[pk]) if kind == 'senior' else reverse('osca:staff')
        if request.POST.get('confirm') != 'yes': return render(request,'osca/account_error.html',{'error':'Confirm this account action before continuing.'},status=422)
        try:
            if action == 'reset':
                password = reset_password(request.user,target)
                return render(request,'osca/credential_result.html',{'password':password,'account':str(getattr(target,'senior',target.username)),'destination':destination})
            elif action == 'authorize' and kind == 'staff':
                with transaction.atomic():
                    target.groups.add(ensure_administrator()); audit(request.user,target,'administrator_authorized')
            elif action in ['activate','deactivate']: change_status(request.user,target,action=='activate')
            else: raise Http404
        except ValidationError as error:
            return render(request,'osca/account_error.html',{'error':' '.join(error.messages)},status=409)
        messages.success(request,'Account status updated.'); return redirect(destination)


class StaffView(AccountView):
    def get(self,request):
        users=get_user_model()
        records=page(request,users.objects.filter(is_staff=True).order_by('username'))
        administrator_filter=Q(is_superuser=True)|Q(groups__name='Administrator')
        authorized_ids=set(users.objects.filter(administrator_filter).values_list('pk',flat=True).distinct())
        active_administrator_ids=set(users.objects.filter(is_active=True,is_staff=True).filter(administrator_filter).values_list('pk',flat=True).distinct())
        for user in records:
            user.authorized = user.pk in authorized_ids
            user.deactivate_allowed, user.deactivate_reason = True, ''
            if user.pk in active_administrator_ids and len(active_administrator_ids) == 1:
                user.deactivate_allowed = False
                user.deactivate_reason = 'The last active Administrator cannot be deactivated or removed.'
            user.delete_allowed, user.delete_reason = True, ''
            if request.user.pk == user.pk:
                user.delete_allowed, user.delete_reason = False, 'You cannot delete your own account.'
            elif user.is_superuser:
                user.delete_allowed, user.delete_reason = False, 'Superuser and system maintenance accounts are protected.'
            elif user.pk in active_administrator_ids and len(active_administrator_ids) == 1:
                user.delete_allowed = False
                user.delete_reason = 'The last active Administrator cannot be deactivated or removed.'
        return render(request,'osca/staff.html',{
            'page_obj':records,
            'can_delete_administrators':request.user.has_perm('accounts.delete_user'),
        })


class AccountDeleteView(AccountView):
    """POST-only permanent deletion; confirmation and policy are server enforced."""
    def post(self, request, kind, pk):
        confirmation = request.POST.get('confirmation', '')
        try:
            if kind == 'senior':
                permanently_delete_senior(request.user, pk, confirmation)
                messages.success(request, 'Senior account deleted successfully.')
                return redirect('osca:seniors')
            if kind == 'staff':
                permanently_delete_administrator(request.user, pk, confirmation)
                messages.success(request, 'Administrator account deleted successfully.')
                return redirect('osca:staff')
            raise Http404
        except (Senior.DoesNotExist, get_user_model().DoesNotExist):
            messages.warning(request, 'This account was already removed or no longer exists.')
            return redirect('osca:seniors' if kind == 'senior' else 'osca:staff')
        except ValidationError as error:
            return render(
                request,
                'osca/account_error.html',
                {'error': ' '.join(error.messages)},
                status=409,
            )
        except ProtectedError:
            return render(
                request,
                'osca/account_error.html',
                {'error': 'This account cannot be deleted because a required retained record cannot yet be anonymized.'},
                status=409,
            )


class StaffCreateView(AccountView):
    def get(self,request):
        return render(request,'osca/staff_form.html',{'form':StaffRecordForm()})

    def post(self,request):
        form = StaffRecordForm(request.POST)
        if form.is_valid() and request.POST.get('confirm') == 'yes':
            try:
                with transaction.atomic():
                    user = form.save(commit=False); user.is_staff=True; user.must_change_staff_password=True
                    password=secrets.token_urlsafe(18); user.set_password(password); user.save()
                    user.groups.add(ensure_administrator()); audit(request.user,user,'administrator_created')
                return render(request,'osca/credential_result.html',{'password':password,'account':user.username,'destination':reverse('osca:staff')})
            except IntegrityError: form.add_error('username','This username already exists.')
        else: form.add_error(None,'Check the account information and confirm Administrator access.')
        return render(request,'osca/staff_form.html',{'form':form},status=422)


class ActivityView(AccountView):
    def get(self,request):
        form=ActivityFilterForm(request.GET)
        # This page is current-account activity, not retained administrative or
        # anonymized operational history. Null-senior records stay off this UI.
        logs=ChangeLog.objects.filter(senior__isnull=False)
        form.fields['action'].choices += [(value,action_label(value)) for value in logs.order_by('action').values_list('action',flat=True).distinct()]
        if form.is_valid():
            data=form.cleaned_data
            if data['q']: logs=logs.filter(Q(senior__senior_id__icontains=data['q'])|Q(senior__full_name__icontains=data['q']))
            if data['senior']: logs=logs.filter(senior__senior_id=data['senior'])
            if data['action']: logs=logs.filter(action=data['action'])
            if data['start']: logs=logs.filter(created_at__date__gte=data['start'])
            if data['end']: logs=logs.filter(created_at__date__lte=data['end'])
        else: logs=logs.none()
        grouped=logs.values('senior_id','senior__senior_id','senior__full_name').annotate(total=Count('pk'),last_activity=Max('created_at')).order_by('-last_activity','senior_id')
        return render(request,'osca/activity.html',{'form':form,'page_obj':page(request,grouped)})


class AdministrativeHistoryView(AccountView):
    def get(self,request):
        kind=request.GET.get('kind','accounts')
        records=AnnouncementAuditLog.objects.select_related('actor','announcement').all() if kind=='announcements' else AdministrativeAudit.objects.select_related('actor','target').all()
        result=page(request,records); label_logs(result)
        return render(request,'osca/administrative_history.html',{'page_obj':result,'kind':kind})


class AdministrativeHistoryRedirect(AccountView):
    """Keep old audit bookmarks working after removing the duplicate portal page."""
    def get(self, request):
        return redirect('osca:activity')


class RecordsView(AccountView):
    def get(self,request,kind):
        if kind not in ['inclusions','reads']: raise Http404
        q=request.GET.get('q','')[:200].strip()
        if kind == 'inclusions':
            records=Announcement.objects.filter(inclusion_records__isnull=False).annotate(
                total_records=Count('inclusion_records',distinct=True),
            )
        else:
            records=Announcement.objects.filter(removed_at__isnull=True).select_related('revision_of').annotate(
                total_records=Count('read_receipts',distinct=True),
                latest_record=Max('read_receipts__read_at'),
            )
        if q: records=records.filter(title__icontains=q)
        records=records.order_by('-publish_date','-pk')
        result=(Paginator(records,12).get_page(request.GET.get('page')) if kind == 'reads' else page(request,records))
        if kind == 'reads':
            announcement_ids=[announcement.pk for announcement in result]
            readers=AnnouncementRead.objects.filter(
                announcement_id__in=announcement_ids,
            ).select_related('senior').order_by('announcement_id','-read_at','-pk')
            readers_by_announcement=defaultdict(list)
            for receipt in readers:
                if receipt.senior is None:
                    continue
                bucket=readers_by_announcement[receipt.announcement_id]
                if len(bucket) >= 4:
                    continue
                senior=receipt.senior
                senior.avatar_url=(
                    reverse('osca:record_detail',args=['reads',receipt.announcement_id])
                    + f'?avatar={senior.pk}'
                    if senior.profile_picture else ''
                )
                bucket.append(senior)
            for announcement in result:
                poster_source=announcement if announcement.photo else announcement.revision_of
                if poster_source and not poster_source.photo:
                    poster_source=None
                announcement.recent_readers=readers_by_announcement[announcement.pk]
                announcement.poster_source=poster_source
                announcement.poster_meta=poster_presentation(poster_source)
                announcement.poster_url=(
                    reverse('osca:announcement_file',args=[poster_source.pk,'photo'])
                    if poster_source else ''
                )
        return render(request,'osca/records.html',{
            'page_obj':result,'kind':kind,'q':q,'list_page':result.number,
            'result_count':result.paginator.count,
        })


class RecordDetailView(AccountView):
    def get(self,request,kind,announcement_id):
        if kind not in ['inclusions','reads']: raise Http404
        announcement_query=Announcement.objects.filter(pk=announcement_id)
        if kind == 'inclusions':
            # Inclusion history is retained when an announcement is soft-removed.
            # Require a real historical record so this route cannot expose an
            # otherwise hidden announcement through a guessed identifier.
            announcement_query=announcement_query.filter(inclusion_records__isnull=False).distinct()
        else:
            announcement_query=announcement_query.filter(removed_at__isnull=True)
        announcement=get_object_or_404(announcement_query)
        avatar=request.GET.get('avatar','')
        if kind == 'reads' and avatar.isdigit():
            senior=get_object_or_404(
                Senior.objects.filter(
                    pk=avatar,
                    announcement_reads__announcement=announcement,
                ).distinct()
            )
            if not senior.profile_picture:
                raise Http404
            response=FileResponse(
                senior.profile_picture.open('rb'),
                content_type=mimetypes.guess_type(senior.profile_picture.name)[0] or 'application/octet-stream',
            )
            response['Cache-Control']='private, max-age=300'
            return response
        q=request.GET.get('q','')[:200].strip()
        list_q=request.GET.get('list_q','')[:200].strip()
        list_page=request.GET.get('list_page','')[:20]
        if not list_page.isdigit(): list_page=''
        list_params={key:value for key,value in [('q',list_q),('page',list_page)] if value}
        detail_params={key:value for key,value in [('list_q',list_q),('list_page',list_page)] if value}
        if kind == 'inclusions':
            records=InclusionRecord.objects.filter(announcement=announcement)
            if q: records=records.filter(Q(senior__senior_id__icontains=q)|Q(senior__full_name__icontains=q))
            records=records.values('senior_id','senior__senior_id','senior__full_name').annotate(
                recorded_at=Max('updated_at'),
            ).order_by('senior__full_name','senior__senior_id')
        else:
            records=AnnouncementRead.objects.filter(announcement=announcement)
            if q: records=records.filter(Q(senior__senior_id__icontains=q)|Q(senior__full_name__icontains=q))
            records=records.values('senior_id','senior__senior_id','senior__full_name').annotate(
                recorded_at=Max('read_at'),
            ).order_by('senior__full_name','senior__senior_id')
        base=reverse('osca:records',args=[kind])
        detail=reverse('osca:record_detail',args=[kind,announcement.pk])
        result=page(request,records)
        return render(request,'osca/record_detail.html',{
            'announcement':announcement,'page_obj':result,'kind':kind,'q':q,
            'result_count':result.paginator.count,
            'list_q':list_q,'list_page':list_page,
            'back_url':base+('?' + urlencode(list_params) if list_params else ''),
            'clear_url':detail+('?' + urlencode(detail_params) if detail_params else ''),
        })
