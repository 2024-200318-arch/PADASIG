import secrets
from urllib.parse import urlencode
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from accounts.models import Senior, ChangeLog, AdministrativeAudit
from accounts.forms import SeniorCreationForm
from accounts.administration import audit, account_state, change_status, reset_password, ensure_administrator, is_administrator
from announcements.models import Announcement, AnnouncementAuditLog, InclusionRecord, AnnouncementRead
from .access import OSCAMemberRequiredMixin
from .account_forms import SeniorRecordForm, StaffRecordForm, ActivityFilterForm


def page(request, records):
    return Paginator(records, 20).get_page(request.GET.get('page'))


def action_label(action):
    return action.replace('_',' ').capitalize()


def label_logs(records):
    for record in records:
        record.label = action_label(record.action)
    return records


@method_decorator(never_cache, name='dispatch')
class AccountView(OSCAMemberRequiredMixin, View):
    pass


class SeniorListView(AccountView):
    def get(self, request):
        all_records = Senior.objects.select_related('user')
        records = all_records
        q = request.GET.get('q','')[:200].strip(); state = request.GET.get('state','')
        if q: records = records.filter(Q(senior_id__icontains=q)|Q(full_name__icontains=q))
        if state == 'inactive': records = records.filter(user__is_active=False)
        elif state == 'active': records = records.filter(user__is_active=True,onboarding_completed_at__isnull=False)
        elif state == 'pending': records = records.filter(user__is_active=True,onboarding_completed_at__isnull=True)
        result = page(request, records)
        for senior in result: senior.state = account_state(senior)
        return render(request,'osca/seniors.html', {'page_obj':result,'q':q,'state':state,'total':all_records.count(),'active':all_records.filter(user__is_active=True,onboarding_completed_at__isnull=False).count(),'pending':all_records.filter(user__is_active=True,onboarding_completed_at__isnull=True).count(),'inactive':all_records.filter(user__is_active=False).count()})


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
                    # Existing creation service sets hashed credentials and required first-login gates.
                    creator = SeniorCreationForm({'initial_password':password})
                    creator.cleaned_data = {'initial_password':password}
                    senior = form.save(commit=False); creator.create_user(senior)
                    senior.user.email = form.cleaned_data['email']; senior.user.save(update_fields=['email'])
                    senior.save()
                    audit(request.user,senior.user,'account_created')
                    log = AdministrativeAudit.objects.filter(actor=request.user,target=senior.user,action='account_created').latest('pk')
                    log.details = {'request_key':token['key']}; log.save(update_fields=['details'])
                return render(request,'osca/credential_result.html',{'password':password,'account':senior.senior_id,'destination':reverse('osca:senior_detail',args=[senior.pk])})
            except (IntegrityError, ValidationError) as error:
                form.add_error(None, 'This Senior ID or account username already exists.' if isinstance(error,IntegrityError) else error)
        return self.show(request,form,token['key'],422)


class SeniorEditView(AccountView):
    def get(self,request,pk):
        senior = get_object_or_404(Senior.objects.select_related('user'),pk=pk)
        return render(request,'osca/senior_form.html',{'form':SeniorRecordForm(instance=senior),'title':'Edit senior','senior':senior})

    def post(self,request,pk):
        with transaction.atomic():
            senior = get_object_or_404(Senior.objects.select_for_update().select_related('user'),pk=pk)
            form = SeniorRecordForm(request.POST,instance=senior)
            if form.is_valid():
                form.save(); senior.user.email = form.cleaned_data['email']; senior.user.save(update_fields=['email'])
                if form.changed_data: audit(request.user,senior.user,'profile_updated',form.changed_data)
                messages.success(request,'Senior information updated.'); return redirect('osca:senior_detail',pk=pk)
        return render(request,'osca/senior_form.html',{'form':form,'title':'Edit senior','senior':senior},status=422)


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
        return render(request,'osca/senior_detail.html',{'senior':senior,'state':account_state(senior),'tab':tab,'page_obj':result})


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
        records=page(request,get_user_model().objects.filter(is_staff=True).order_by('username'))
        for user in records: user.authorized = user.is_superuser or user.groups.filter(name='Administrator').exists()
        return render(request,'osca/staff.html',{'page_obj':records})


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
        form.fields['action'].choices += [(value,action_label(value)) for value in ChangeLog.objects.order_by('action').values_list('action',flat=True).distinct()]
        logs=ChangeLog.objects.all()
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
                total_records=Count('inclusion_records__senior_id',distinct=True),
            )
        else:
            records=Announcement.objects.filter(read_receipts__isnull=False).annotate(
                total_records=Count('read_receipts__senior_id',distinct=True),
                latest_record=Max('read_receipts__read_at'),
            )
        if q: records=records.filter(title__icontains=q)
        records=records.order_by('-publish_date','-pk')
        result=page(request,records)
        return render(request,'osca/records.html',{
            'page_obj':result,'kind':kind,'q':q,'list_page':result.number,
        })


class RecordDetailView(AccountView):
    def get(self,request,kind,announcement_id):
        if kind not in ['inclusions','reads']: raise Http404
        announcement=get_object_or_404(Announcement,pk=announcement_id)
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
        return render(request,'osca/record_detail.html',{
            'announcement':announcement,'page_obj':page(request,records),'kind':kind,'q':q,
            'list_q':list_q,'list_page':list_page,
            'back_url':base+('?' + urlencode(list_params) if list_params else ''),
            'clear_url':detail+('?' + urlencode(detail_params) if detail_params else ''),
        })
