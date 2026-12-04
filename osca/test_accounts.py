from datetime import timedelta
from importlib import import_module
from uuid import uuid4
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from accounts.models import (
    AdministrativeAudit,
    ChangeLog,
    CorrectionRequest,
    PendingContactChange,
    Proxy,
    Senior,
)
from accounts.administration import ensure_administrator, account_state, change_status
from announcements.models import (
    Announcement,
    AnnouncementAuditLog,
    AnnouncementRead,
    AnnouncementSMSBatch,
    AnnouncementSMSRecipient,
    InclusionRecord,
)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AccountManagementTests(TestCase):
    def setUp(self):
        self.group=ensure_administrator()
        self.admin=get_user_model().objects.create_user('administrator',password='OriginalPassword123!',is_staff=True)
        self.admin.groups.add(self.group)
        self.senior=Senior.objects.create(user=get_user_model().objects.create_user('existing_senior',password='OriginalPassword123!'),senior_id='10001',full_name='Fictional Senior',date_of_birth='1950-01-01',barangay='Demo',address_details='Demo address')
        self.client.force_login(self.admin)

    def payload(self,**kwargs):
        data={'senior_id':'10002','full_name':'New Fictional Senior','date_of_birth':'1955-01-01','barangay':'Demo barangay','address_details':'Fictional address','email':'demo@example.test','mobile_number':'09123456789','confirm':'yes'}
        data.update(kwargs);return data

    def create(self,**kwargs):
        token=self.client.get(reverse('osca:senior_create')).context['creation_token']
        return self.client.post(reverse('osca:senior_create'),self.payload(**{'creation_token':token,**kwargs}))

    def action(self, action, target=None,kind='senior',**kwargs):
        return self.client.post(reverse('osca:account_action',args=[kind,target or self.senior.pk,action]),{'confirm':'yes',**kwargs})

    def delete_account(self, kind, pk, confirmation):
        return self.client.post(
            reverse('osca:account_delete', args=[kind, pk]),
            {'confirmation': confirmation},
        )

    def test_all_pages_render_and_mutations_are_post_only(self):
        for name in ['seniors','senior_create','staff','staff_create','activity']:
            response=self.client.get(reverse('osca:'+name));self.assertEqual(response.status_code,200,(name,response.content[:200]))
        for tab in ['overview','inclusions','reads','activity']:
            self.assertEqual(self.client.get(reverse('osca:senior_detail',args=[self.senior.pk]),{'tab':tab}).status_code,200)
        for kind in ['inclusions','reads']:
            self.assertEqual(self.client.get(reverse('osca:records',args=[kind])).status_code,200)
        self.assertEqual(self.client.post(reverse('osca:activity')).status_code,405)
        self.assertEqual(self.client.post(reverse('osca:administrative_history')).status_code,405)

    def test_registration_hashes_password_and_initializes_onboarding(self):
        response=self.create();self.assertEqual(response.status_code,200,response.content)
        senior=Senior.objects.get(senior_id='10002'); password=response.context['password']
        self.assertTrue(senior.user.check_password(password));self.assertNotEqual(senior.user.password,password)
        self.assertTrue(senior.must_change_password);self.assertIsNone(senior.onboarding_completed_at);self.assertEqual(senior.preferred_language,'en')
        self.assertEqual(senior.user.email,'demo@example.test');self.assertEqual(account_state(senior),'Pending setup')
        self.assertIn('no-store',response['Cache-Control'])
        self.assertNotIn(password,str(list(AdministrativeAudit.objects.values())))
        self.assertNotIn(password,str(list(ChangeLog.objects.values())))
        self.assertNotIn(password,str(dict(self.client.session)))
        self.assertNotContains(self.client.get(reverse('osca:senior_detail',args=[senior.pk])),password)

    def test_invalid_duplicate_and_missing_confirmation_do_not_create_accounts(self):
        for kwargs in [{'senior_id':'123'},{'senior_id':'10001'},{'full_name':''},{'email':'invalid'},{'date_of_birth':'2999-01-01'},{'confirm':''}]:
            with self.subTest(kwargs=kwargs): self.assertEqual(self.create(**kwargs).status_code,422)
        self.assertEqual(Senior.objects.count(),1)

    def test_double_submission_and_tampered_token_are_safe(self):
        token=self.client.get(reverse('osca:senior_create')).context['creation_token']
        data=self.payload(creation_token=token)
        self.assertEqual(self.client.post(reverse('osca:senior_create'),data).status_code,200)
        self.assertEqual(self.client.post(reverse('osca:senior_create'),data).status_code,422)
        self.assertEqual(self.create(creation_token='tampered').status_code,409)
        self.assertEqual(Senior.objects.count(),2)

    def test_edit_keeps_identity_credentials_and_security_flags(self):
        response=self.client.post(reverse('osca:senior_edit',args=[self.senior.pk]),self.payload(senior_id='99999',full_name='Corrected name',is_staff='on',is_active='',must_change_password=''))
        self.assertEqual(response.status_code,302)
        self.senior.refresh_from_db();self.assertEqual(self.senior.senior_id,'10001');self.assertFalse(self.senior.user.is_staff)
        self.assertEqual(self.senior.full_name,'Corrected name');self.assertTrue(self.senior.must_change_password)
        self.assertTrue(AdministrativeAudit.objects.filter(action='profile_updated').exists())

    def test_reset_requires_confirmation_and_preserves_profile_history(self):
        self.assertEqual(self.action('reset',confirm='').status_code,422)
        response=self.action('reset');self.assertEqual(response.status_code,200)
        password=response.context['password'];self.senior.user.refresh_from_db();self.assertTrue(self.senior.user.check_password(password))
        self.assertFalse(self.senior.user.check_password('OriginalPassword123!'));self.assertTrue(ChangeLog.objects.filter(action='staff_password_reset').exists())

    def test_deactivation_ends_sessions_preserves_history_and_reactivation(self):
        senior_client=Client();senior_client.force_login(self.senior.user)
        key=senior_client.session.session_key
        ChangeLog.objects.create(senior=self.senior,action='login')
        self.assertEqual(self.action('deactivate').status_code,302)
        self.senior.user.refresh_from_db();self.assertFalse(self.senior.user.is_active)
        from django.contrib.sessions.models import Session
        self.assertFalse(Session.objects.filter(session_key=key).exists())
        self.assertTrue(ChangeLog.objects.filter(senior=self.senior,action='login').exists())
        activity_page=self.client.get(reverse('osca:activity'))
        self.assertEqual(activity_page.context['page_obj'].paginator.count,1)
        self.assertContains(activity_page,self.senior.full_name)
        self.assertEqual(self.action('activate').status_code,302)
        self.senior.user.refresh_from_db();self.assertTrue(self.senior.user.is_active)

    def test_last_administrator_protected_in_portal_and_admin(self):
        self.assertEqual(self.action('deactivate',self.admin.pk,'staff').status_code,409)
        self.admin.refresh_from_db();self.assertTrue(self.admin.is_active)
        from accounts.admin import ProtectedUserForm
        form=ProtectedUserForm(instance=self.admin);form.cleaned_data={'is_active':False}
        with self.assertRaises(ValidationError):form.clean()
        self.assertEqual(self.client.post(reverse('admin:accounts_user_delete',args=[self.admin.pk]),{'post':'yes'}).status_code,403)
        other=get_user_model().objects.create_user('other',is_staff=True);other.groups.add(self.group)
        change_status(other,self.admin,False);self.admin.refresh_from_db();self.assertFalse(self.admin.is_active)

    def test_new_administrator_is_forced_to_change_temporary_password(self):
        response=self.client.post(reverse('osca:staff_create'),{'username':'new_admin','email':'staff@example.test','confirm':'yes'})
        self.assertEqual(response.status_code,200,response.content)
        user=get_user_model().objects.get(username='new_admin');self.assertTrue(user.must_change_staff_password)
        other=Client();other.force_login(user)
        self.assertRedirects(other.get(reverse('osca:announcements')),reverse('osca:password'))
        self.assertEqual(other.post(reverse('osca:senior_create'),self.payload()).status_code,302)
        self.assertRedirects(other.get(reverse('admin:index')),reverse('osca:password'))
        response=other.post(reverse('osca:password'),{'old_password':response.context['password'],'new_password1':'NewIndividualPassword123!','new_password2':'NewIndividualPassword123!'})
        self.assertEqual(response.status_code,302);user.refresh_from_db();self.assertFalse(user.must_change_staff_password)
        self.assertEqual(other.get(reverse('osca:announcements')).status_code,200)

    def test_unassigned_staff_senior_and_anonymous_cannot_access_accounts(self):
        unassigned=get_user_model().objects.create_user('unassigned',is_staff=True)
        legacy,_=Group.objects.get_or_create(name='OSCA Publisher');unassigned.groups.add(legacy)
        for user in [unassigned,self.senior.user]:
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse('osca:seniors')).status_code,403)
            self.assertEqual(self.client.post(reverse('osca:senior_create'),self.payload()).status_code,403)
            self.assertEqual(self.client.get(reverse('admin:index')).status_code,302)
        self.client.logout();self.assertEqual(self.client.get(reverse('osca:seniors')).status_code,302)

    def test_csrf_enforced(self):
        client=Client(enforce_csrf_checks=True);client.force_login(self.admin)
        self.assertEqual(client.post(reverse('osca:senior_create'),self.payload()).status_code,403)
        self.assertEqual(client.post(reverse('osca:account_action',args=['senior',self.senior.pk,'reset']),{'confirm':'yes'}).status_code,403)
        self.assertEqual(client.post(reverse('osca:account_delete',args=['senior',self.senior.pk]),{'confirmation':self.senior.senior_id}).status_code,403)

    def test_senior_permanent_deletion_anonymizes_history_and_revokes_access(self):
        post=Announcement.objects.create(
            title='Retained benefit',body='History',publish_date=timezone.localdate(),
            created_by=self.admin,is_published=True,
        )
        inclusion=InclusionRecord.objects.create(announcement=post,senior=self.senior,updated_by=self.admin)
        receipt=AnnouncementRead.objects.create(announcement=post,senior=self.senior)
        activity=ChangeLog.objects.create(senior=self.senior,action='login',details={'private':'remove me'})
        batch=AnnouncementSMSBatch.objects.create(
            announcement=post,enabled=True,message='Test',created_by=self.admin,updated_by=self.admin,
        )
        sms=AnnouncementSMSRecipient.objects.create(
            batch=batch,senior=self.senior,senior_id_snapshot=self.senior.senior_id,
            full_name=self.senior.full_name,contact_number='09171234567',normalized_number='+639171234567',
            status=AnnouncementSMSRecipient.Status.READY,
        )
        Proxy.objects.create(senior=self.senior,name='Private proxy')
        PendingContactChange.objects.create(senior=self.senior,field_name='mobile',new_value='09170000000')
        CorrectionRequest.objects.create(senior=self.senior,field_name='barangay',requested_value='Other',reason='Private reason')
        senior_user_id=self.senior.user_id
        senior_pk=self.senior.pk
        senior_client=Client();senior_client.force_login(self.senior.user)
        session_key=senior_client.session.session_key

        response=self.delete_account('senior',senior_pk,self.senior.senior_id)
        self.assertRedirects(response,reverse('osca:seniors'))
        self.assertFalse(Senior.objects.filter(pk=senior_pk).exists())
        self.assertFalse(get_user_model().objects.filter(pk=senior_user_id).exists())
        from django.contrib.sessions.models import Session
        self.assertFalse(Session.objects.filter(session_key=session_key).exists())
        inclusion.refresh_from_db();receipt.refresh_from_db();sms.refresh_from_db()
        self.assertIsNone(inclusion.senior_id);self.assertIsNone(receipt.senior_id)
        self.assertFalse(ChangeLog.objects.filter(pk=activity.pk).exists())
        self.assertIsNone(sms.senior_id);self.assertTrue(sms.is_suppressed)
        self.assertEqual(sms.senior_id_snapshot,'');self.assertEqual(sms.contact_number,'')
        self.assertFalse(Proxy.objects.exists());self.assertFalse(PendingContactChange.objects.exists());self.assertFalse(CorrectionRequest.objects.exists())
        summary=self.client.get(reverse('osca:records',args=['inclusions'])).context['page_obj'][0]
        self.assertEqual(summary.total_records,1)
        detail=self.client.get(reverse('osca:record_detail',args=['inclusions',post.pk]))
        self.assertContains(detail,'Deleted senior');self.assertNotContains(detail,'10001')
        activity_page=self.client.get(reverse('osca:activity'))
        self.assertEqual(activity_page.context['page_obj'].paginator.count,0)
        self.assertNotContains(activity_page,'Deleted senior')
        self.assertEqual(self.client.get(reverse('osca:senior_detail',args=[senior_pk])).status_code,404)
        self.assertTrue(AdministrativeAudit.objects.filter(action='senior_account_permanently_deleted',target__isnull=True).exists())

    def test_targeted_orphan_activity_cleanup_is_irreversible_and_idempotent(self):
        targeted=ChangeLog.objects.create(
            senior=None,
            subject_reference=uuid4(),
            action='login',
            details={'account_anonymized':True},
        )
        unrelated_orphan=ChangeLog.objects.create(
            senior=None,
            subject_reference=uuid4(),
            action='retained_external_event',
            details={'account_anonymized':False},
        )
        active_log=ChangeLog.objects.create(senior=self.senior,action='profile_updated')
        audit_row=AdministrativeAudit.objects.create(
            actor=self.admin,
            target=self.senior.user,
            action='retained_administrative_event',
        )
        cleanup=import_module('accounts.migrations.0009_remove_anonymized_ordinary_activity')

        cleanup.remove_targeted_orphan_activity(apps,None)
        cleanup.remove_targeted_orphan_activity(apps,None)

        self.assertFalse(ChangeLog.objects.filter(pk=targeted.pk).exists())
        self.assertTrue(ChangeLog.objects.filter(pk=unrelated_orphan.pk).exists())
        self.assertTrue(ChangeLog.objects.filter(pk=active_log.pk).exists())
        self.assertTrue(AdministrativeAudit.objects.filter(pk=audit_row.pk).exists())
        page=self.client.get(reverse('osca:activity'))
        self.assertEqual(page.context['page_obj'].paginator.count,1)
        self.assertNotContains(page,'retained_external_event')

    def test_senior_deletion_requires_exact_confirmation_and_is_idempotent(self):
        senior_pk=self.senior.pk
        self.assertEqual(self.delete_account('senior',senior_pk,'wrong').status_code,409)
        self.assertTrue(Senior.objects.filter(pk=senior_pk).exists())
        self.assertEqual(self.delete_account('senior',senior_pk,self.senior.senior_id).status_code,302)
        duplicate=self.delete_account('senior',senior_pk,self.senior.senior_id)
        self.assertRedirects(duplicate,reverse('osca:seniors'))

    def test_administrator_deletion_preserves_authored_records_and_audits(self):
        target=get_user_model().objects.create_user('deletable_admin',password='Password123!',is_staff=True)
        target.groups.add(self.group)
        post=Announcement.objects.create(
            title='Authored history',body='Retain',publish_date=timezone.localdate(),created_by=target,
            published_by=target,is_published=True,
        )
        AnnouncementAuditLog.objects.create(announcement=post,actor=target,action='created')
        target_client=Client();target_client.force_login(target);session_key=target_client.session.session_key

        response=self.delete_account('staff',target.pk,target.username)
        self.assertRedirects(response,reverse('osca:staff'))
        self.assertFalse(get_user_model().objects.filter(pk=target.pk).exists())
        post.refresh_from_db();self.assertIsNone(post.created_by_id);self.assertIsNone(post.published_by_id)
        log=AnnouncementAuditLog.objects.get(announcement=post)
        self.assertIsNone(log.actor_id);self.assertIn('Deleted administrator',log.actor_label)
        from django.contrib.sessions.models import Session
        self.assertFalse(Session.objects.filter(session_key=session_key).exists())
        deletion=AdministrativeAudit.objects.get(action='administrator_account_permanently_deleted')
        self.assertIsNone(deletion.target_id);self.assertIn('Deleted administrator',deletion.target_label)

    def test_administrator_deletion_protects_self_last_admin_and_superuser(self):
        self.assertEqual(self.delete_account('staff',self.admin.pk,self.admin.username).status_code,409)
        other=get_user_model().objects.create_user('other_admin',is_staff=True);other.groups.add(self.group)
        self.assertEqual(self.delete_account('staff',self.admin.pk,self.admin.username).status_code,409)
        superuser=get_user_model().objects.create_superuser('maintenance',password='Password123!')
        self.assertEqual(self.delete_account('staff',superuser.pk,superuser.username).status_code,409)
        self.assertTrue(get_user_model().objects.filter(pk=superuser.pk).exists())

    def test_delete_actions_and_shared_dialog_render_with_protected_reason(self):
        senior_page=self.client.get(reverse('osca:senior_detail',args=[self.senior.pk]))
        self.assertContains(senior_page,'data-account-delete-trigger')
        self.assertContains(senior_page,'id="account-delete-dialog"')
        staff_page=self.client.get(reverse('osca:staff'))
        self.assertContains(staff_page,'data-account-delete-form')
        self.assertContains(staff_page,'You cannot delete your own account.')
        self.assertContains(staff_page,'The last active Administrator cannot be deactivated or removed.')
        self.assertContains(staff_page,'aria-disabled="true"')
        self.assertContains(staff_page,'data-staff-actions-trigger')
        self.assertContains(staff_page,'aria-expanded="false"')
        self.assertContains(staff_page,f'aria-label="Actions for {self.admin.username}"')
        self.assertNotContains(staff_page,'<span>Actions</span>',html=True)
        self.assertContains(staff_page,'staff-add-button')
        self.assertEqual(self.client.get(reverse('osca:account_delete',args=['senior',self.senior.pk])).status_code,405)

    def test_staff_action_menu_orders_available_actions_and_omits_unavailable_permissions(self):
        pending=get_user_model().objects.create_user('pending_staff',is_staff=True,is_active=True)
        response=self.client.get(reverse('osca:staff'))
        menu=response.content.decode().split(f'id="staff-actions-menu-{pending.pk}"',1)[1].split('</div>',1)[0]
        self.assertLess(menu.index('Authorize Administrator'),menu.index('Reset password'))
        self.assertLess(menu.index('Reset password'),menu.index('Deactivate'))

        delete_permission=Permission.objects.get(codename='delete_user',content_type__app_label='accounts')
        self.group.permissions.remove(delete_permission)
        for attribute in ('_perm_cache','_group_perm_cache','_user_perm_cache'):
            self.admin.__dict__.pop(attribute,None)
        response=self.client.get(reverse('osca:staff'))
        self.assertNotContains(response,'class="staff-action-item is-delete"')
        self.assertNotContains(response,'class="staff-actions-divider"')

    def test_states_search_and_pagination(self):
        for n in range(2,24):
            Senior.objects.create(user=get_user_model().objects.create_user('senior'+str(n)),senior_id=str(10000+n),full_name='Fictional '+str(n))
        response=self.client.get(reverse('osca:seniors'));self.assertEqual(response.context['total'],23);self.assertEqual(len(response.context['page_obj']),20)
        self.assertEqual(len(self.client.get(reverse('osca:seniors'),{'page':2}).context['page_obj']),3)
        self.senior.onboarding_completed_at=timezone.now();self.senior.save()
        response=self.client.get(reverse('osca:seniors'),{'state':'active','q':'10001'});self.assertEqual(len(response.context['page_obj']),1)
        self.assertEqual(response.context['active'],1)

    def test_senior_accounts_redesign_and_query_count_are_stable(self):
        response=self.client.get(reverse('osca:seniors'))
        self.assertContains(response,'class="senior-status-grid"')
        self.assertContains(response,'aria-current="true"')
        self.assertContains(response,'data-debounced-search')
        self.assertContains(response,'>FS<')
        self.assertContains(response,'Pending setup')
        self.assertNotContains(response,'<select name="state"')
        self.assertNotContains(response,'>Apply</button>')

        with CaptureQueriesContext(connection) as single_record_queries:
            self.client.get(reverse('osca:seniors'))
        for n in range(2,12):
            Senior.objects.create(
                user=get_user_model().objects.create_user(f'query_senior_{n}'),
                senior_id=str(11000+n),
                full_name=f'Query Senior {n}',
            )
        with CaptureQueriesContext(connection) as multiple_record_queries:
            response=self.client.get(reverse('osca:seniors'))
        self.assertEqual(len(single_record_queries),len(multiple_record_queries))
        self.assertContains(response,'11 accounts')

        response=self.client.get(reverse('osca:seniors'),{'q':'[no-match]','state':'active'})
        self.assertContains(response,'No accounts match your search.')
        self.assertContains(response,'name="state" value="active"')
        self.assertContains(response,'0 accounts')

    def test_shared_back_navigation_and_semantic_name_cell(self):
        listing=self.client.get(reverse('osca:seniors'))
        self.assertContains(listing,'<th class="senior-name-cell"')
        self.assertContains(listing,'class="senior-name-content"')

        detail=self.client.get(reverse('osca:senior_detail',args=[self.senior.pk]))
        self.assertContains(detail,'class="page-back-button"')
        self.assertContains(detail,'aria-label="Back to Senior Accounts"')
        self.assertContains(detail,reverse('osca:seniors'))

        edit=self.client.get(reverse('osca:senior_edit',args=[self.senior.pk]))
        self.assertContains(edit,'aria-label="Back to Senior Account"')
        self.assertContains(edit,reverse('osca:senior_detail',args=[self.senior.pk]))

        activity=self.client.get(reverse('osca:senior_detail',args=[self.senior.pk]),{'tab':'activity'})
        self.assertContains(activity,'aria-label="Back to Activity Logs"')
        self.assertContains(activity,reverse('osca:activity'))

    def test_senior_form_redesign_reuses_accessible_sections_and_fields(self):
        edit=self.client.get(reverse('osca:senior_edit',args=[self.senior.pk]))
        self.assertContains(edit,'class="senior-edit-summary"')
        self.assertContains(edit,'class="senior-form-card"',count=3)
        self.assertContains(edit,'class="senior-form-actions"')
        self.assertContains(edit,'aria-label="Back to Senior Account"')
        self.assertContains(edit,'Senior ID 10001')
        self.assertContains(edit,'Pending setup')
        self.assertContains(edit,'placeholder="name@example.com"')
        self.assertContains(edit,'placeholder="09XX-XXX-XXXX"')
        self.assertContains(edit,'autocomplete="email"')
        self.assertContains(edit,'inputmode="tel"')
        self.assertContains(edit,'required disabled id="id_senior_id"')
        self.assertContains(edit,'class="field-optional"',count=2)
        self.assertNotContains(edit,'aria-hidden="true">*</span>')

        create=self.client.get(reverse('osca:senior_create'))
        self.assertNotContains(create,'class="senior-edit-summary"')
        self.assertContains(create,'aria-label="Back to Senior Accounts"')
        self.assertContains(create,'data-registration')
        self.assertContains(create,'data-submit-label')

    def test_senior_form_error_summary_and_field_relationships(self):
        response=self.client.post(
            reverse('osca:senior_edit',args=[self.senior.pk]),
            self.payload(date_of_birth='2999-01-01',mobile_number='09123456789'),
        )
        self.assertEqual(response.status_code,422)
        self.assertContains(response,'data-error-summary',status_code=422)
        self.assertContains(response,'Please fix the following',status_code=422)
        self.assertContains(response,'href="#id_date_of_birth"',status_code=422)
        self.assertContains(response,'aria-invalid="true"',status_code=422)
        self.assertContains(response,'aria-describedby="id_date_of_birth-error"',status_code=422)
        self.assertContains(response,'id="id_date_of_birth-error"',status_code=422)

    def test_senior_form_summary_uses_saved_status(self):
        self.senior.onboarding_completed_at=timezone.now();self.senior.save(update_fields=['onboarding_completed_at'])
        self.assertContains(self.client.get(reverse('osca:senior_edit',args=[self.senior.pk])),'is-active')
        self.senior.user.is_active=False;self.senior.user.save(update_fields=['is_active'])
        response=self.client.get(reverse('osca:senior_edit',args=[self.senior.pk]))
        self.assertContains(response,'is-inactive')
        self.assertContains(response,'Inactive')

    def test_activity_grouping_filtering_and_complete_history(self):
        old=ChangeLog.objects.create(senior=self.senior,action='login')
        ChangeLog.objects.filter(pk=old.pk).update(created_at=timezone.now()-timedelta(days=4))
        ChangeLog.objects.create(senior=self.senior,action='address_updated')
        response=self.client.get(reverse('osca:activity'));self.assertEqual(response.context['page_obj'][0]['total'],2)
        response=self.client.get(reverse('osca:activity'),{'action':'login','senior':'10001'});self.assertEqual(response.context['page_obj'][0]['total'],1)
        response=self.client.get(reverse('osca:activity'),{'start':timezone.localdate().isoformat()});self.assertEqual(response.context['page_obj'][0]['total'],1)
        response=self.client.get(reverse('osca:activity'),{'start':'invalid'});self.assertEqual(len(response.context['page_obj']),0)
        response=self.client.get(reverse('osca:senior_detail',args=[self.senior.pk]),{'tab':'activity'});self.assertContains(response,'Address updated');self.assertContains(response,'Login')

    def test_activity_search_and_pagination_exclude_anonymized_orphans(self):
        ChangeLog.objects.create(senior=self.senior,action='login')
        ChangeLog.objects.create(
            senior=None,
            subject_reference=uuid4(),
            action='legacy_retained_event',
            details={'account_anonymized':False},
        )
        response=self.client.get(reverse('osca:activity'),{'q':'Fictional'})
        self.assertEqual(response.context['page_obj'].paginator.count,1)
        self.assertContains(response,'Fictional Senior')
        self.assertNotContains(response,'Deleted senior')
        self.assertNotContains(response,'legacy_retained_event')
        no_match=self.client.get(reverse('osca:activity'),{'q':'Deleted senior'})
        self.assertEqual(no_match.context['page_obj'].paginator.count,0)

    def test_readonly_logs_and_historical_records(self):
        log=ChangeLog.objects.create(senior=self.senior,action='login')
        for name,args in [('add',[]),('change',[log.pk]),('delete',[log.pk])]:
            self.assertEqual(self.client.post(reverse('admin:accounts_changelog_'+name,args=args),{'action':'tampered'}).status_code,403)
        self.assertTrue(ChangeLog.objects.filter(pk=log.pk,action='login').exists())
        post=Announcement.objects.create(title='History',body='Details',publish_date=timezone.localdate(),created_by=self.admin,is_published=True)
        InclusionRecord.objects.create(announcement=post,senior=self.senior,updated_by=self.admin)
        AnnouncementRead.objects.create(announcement=post,senior=self.senior)
        self.action('deactivate')
        self.assertEqual(InclusionRecord.objects.count(),1);self.assertEqual(AnnouncementRead.objects.count(),1)
        for kind in ['inclusions','reads']:
            self.assertContains(self.client.get(reverse('osca:records',args=[kind])),'History')

    def test_announcement_record_summaries_details_search_and_revision_identity(self):
        second=Senior.objects.create(
            user=get_user_model().objects.create_user('second_reader'),senior_id='10002',
            full_name='Second Fictional Senior',
        )
        older=Announcement.objects.create(
            title='Shared Benefit Update',body='Older version',publish_date=timezone.localdate()-timedelta(days=1),
            created_by=self.admin,is_published=True,revision_number=1,
        )
        newer=Announcement.objects.create(
            title='Shared Benefit Update',body='Newer version',publish_date=timezone.localdate(),
            created_by=self.admin,is_published=True,revision_of=older,revision_number=2,
        )
        InclusionRecord.objects.create(announcement=older,senior=self.senior,updated_by=self.admin)
        InclusionRecord.objects.create(announcement=newer,senior=self.senior,updated_by=self.admin)
        InclusionRecord.objects.create(announcement=newer,senior=second,updated_by=self.admin)
        AnnouncementRead.objects.create(announcement=older,senior=self.senior)
        AnnouncementRead.objects.create(announcement=newer,senior=self.senior)
        later=AnnouncementRead.objects.create(announcement=newer,senior=second)

        response=self.client.get(reverse('osca:records',args=['inclusions']))
        summaries=list(response.context['page_obj'])
        self.assertEqual([item.pk for item in summaries],[newer.pk,older.pk])
        self.assertEqual([item.total_records for item in summaries],[2,1])
        self.assertContains(response,'v2');self.assertContains(response,'v1')
        response=self.client.get(reverse('osca:records',args=['inclusions']),{'q':'shared BENEFIT','page':1})
        self.assertEqual(len(response.context['page_obj']),2)
        self.assertEqual(len(self.client.get(reverse('osca:records',args=['inclusions']),{'q':'10001'}).context['page_obj']),0)

        detail_url=reverse('osca:record_detail',args=['inclusions',newer.pk])
        response=self.client.get(detail_url,{'q':'second fiction','list_q':'Shared','list_page':'2'})
        self.assertEqual(len(response.context['page_obj']),1)
        self.assertContains(response,'Included')
        self.assertEqual(response.context['back_url'],reverse('osca:records',args=['inclusions'])+'?q=Shared&page=2')
        self.assertContains(response,'Clear search')
        self.assertEqual(len(self.client.get(detail_url,{'q':'0002'}).context['page_obj']),1)
        self.assertEqual(len(self.client.get(detail_url,{'q':'missing'}).context['page_obj']),0)

        response=self.client.get(reverse('osca:records',args=['reads']))
        summaries=list(response.context['page_obj'])
        self.assertEqual([item.pk for item in summaries],[newer.pk,older.pk])
        self.assertEqual([item.total_records for item in summaries],[2,1])
        self.assertEqual(summaries[0].latest_record,later.read_at)
        read_detail=self.client.get(reverse('osca:record_detail',args=['reads',newer.pk]))
        self.assertEqual(len(read_detail.context['page_obj']),2)
        self.assertNotContains(read_detail,'Inclusion Status')
        self.assertEqual(self.client.post(detail_url).status_code,405)

    def test_removed_announcement_inclusion_history_remains_accessible(self):
        removed=Announcement.objects.create(
            title='Removed historical inclusion',body='Historical details',
            publish_date=timezone.localdate(),created_by=self.admin,
            removed_at=timezone.now(),removed_by=self.admin,
        )
        InclusionRecord.objects.create(
            announcement=removed,senior=self.senior,updated_by=self.admin,
        )

        listing=self.client.get(reverse('osca:records',args=['inclusions']))
        self.assertContains(listing,removed.title)

        detail=self.client.get(
            reverse('osca:record_detail',args=['inclusions',removed.pk]),
            {'list_q':'Removed','list_page':'1'},
        )
        self.assertEqual(detail.status_code,200)
        self.assertContains(detail,removed.title)
        self.assertContains(detail,self.senior.full_name)
        self.assertEqual(
            detail.context['back_url'],
            reverse('osca:records',args=['inclusions'])+'?q=Removed&page=1',
        )

        self.assertEqual(
            self.client.get(reverse('osca:record_detail',args=['reads',removed.pk])).status_code,
            404,
        )

        hidden=Announcement.objects.create(
            title='Removed without inclusion history',body='No history',
            publish_date=timezone.localdate(),created_by=self.admin,
            removed_at=timezone.now(),removed_by=self.admin,
        )
        self.assertEqual(
            self.client.get(reverse('osca:record_detail',args=['inclusions',hidden.pk])).status_code,
            404,
        )

    def test_announcement_record_summaries_use_server_side_pagination(self):
        for number in range(21):
            post=Announcement.objects.create(
                title=f'Paginated announcement {number:02d}',body='Details',
                publish_date=timezone.localdate()-timedelta(days=number),created_by=self.admin,is_published=True,
            )
            InclusionRecord.objects.create(announcement=post,senior=self.senior,updated_by=self.admin)
        first=self.client.get(reverse('osca:records',args=['inclusions']))
        second=self.client.get(reverse('osca:records',args=['inclusions']),{'page':2})
        self.assertEqual(first.context['page_obj'].paginator.count,21)
        self.assertEqual(len(first.context['page_obj']),20)
        self.assertEqual(len(second.context['page_obj']),1)

    def test_read_cards_include_unread_revisions_and_paginate_twelve_per_page(self):
        unread=Announcement.objects.create(
            title='Unread announcement',body='Details',publish_date=timezone.localdate(),
            created_by=self.admin,revision_number=2,
        )
        removed=Announcement.objects.create(
            title='Removed announcement',body='Details',publish_date=timezone.localdate(),
            created_by=self.admin,removed_at=timezone.now(),removed_by=self.admin,
        )
        for number in range(12):
            Announcement.objects.create(
                title=f'Visible announcement {number:02d}',body='Details',
                publish_date=timezone.localdate()-timedelta(days=number+1),
                created_by=self.admin,
            )
        first=self.client.get(reverse('osca:records',args=['reads']))
        second=self.client.get(reverse('osca:records',args=['reads']),{'page':2})
        self.assertEqual(first.context['page_obj'].paginator.count,13)
        self.assertEqual(len(first.context['page_obj']),12)
        self.assertEqual(len(second.context['page_obj']),1)
        self.assertContains(first,'Unread announcement')
        self.assertContains(first,'No readers yet')
        self.assertContains(first,'aria-disabled="true"')
        self.assertContains(first,'data-read-poster-frame')
        self.assertContains(first,'is-failed')
        self.assertNotContains(first,'--poster-edge')
        self.assertNotContains(first,'read-card-fade')
        self.assertNotContains(first,removed.title)
        self.assertEqual(unread.read_receipts.count(),0)

    def test_read_card_query_count_does_not_grow_with_cards(self):
        Announcement.objects.create(
            title='One card',body='Details',publish_date=timezone.localdate(),
            created_by=self.admin,
        )
        url=reverse('osca:records',args=['reads'])
        with CaptureQueriesContext(connection) as one_card:
            self.client.get(url)
        for number in range(11):
            Announcement.objects.create(
                title=f'Extra card {number}',body='Details',
                publish_date=timezone.localdate()-timedelta(days=number+1),
                created_by=self.admin,
            )
        with CaptureQueriesContext(connection) as twelve_cards:
            self.client.get(url)
        self.assertEqual(len(one_card),len(twelve_cards))
        self.assertLessEqual(len(twelve_cards),8)

    def test_read_card_avatar_states_for_one_three_four_and_seven_readers(self):
        seniors=[self.senior]
        for number in range(2,8):
            senior=Senior.objects.create(
                user=get_user_model().objects.create_user(f'avatar_reader_{number}'),
                senior_id=str(10000+number),
                full_name=f'Avatar Reader {number}',
                profile_picture=(
                    'profile_pictures/10007/avatar.png' if number == 7 else ''
                ),
            )
            seniors.append(senior)
        for reader_count in [1,3,4,7]:
            post=Announcement.objects.create(
                title=f'Avatar state {reader_count}',body='Details',
                publish_date=timezone.localdate(),created_by=self.admin,
            )
            for senior in seniors[:reader_count]:
                AnnouncementRead.objects.create(announcement=post,senior=senior)
            response=self.client.get(
                reverse('osca:records',args=['reads']),
                {'q':f'Avatar state {reader_count}'},
            )
            self.assertContains(
                response,
                f'aria-label="Read by {reader_count} unique senior'
                + ('"' if reader_count == 1 else 's"'),
            )
            self.assertContains(
                response,'class="reader-avatar"',
                count=reader_count if reader_count <= 4 else 3,
            )
            self.assertContains(
                response,'reader-avatar-overflow',
                count=1 if reader_count > 4 else 0,
            )
            if reader_count == 7:
                self.assertContains(response,'+4')
                self.assertContains(response,f'?avatar={seniors[-1].pk}')

    def test_role_migration_preserves_authorship_and_supports_multiple_admins(self):
        old,_=Group.objects.get_or_create(name='OSCA Editor')
        user=get_user_model().objects.create_user('previous_editor',is_staff=True);user.groups.add(old)
        post=Announcement.objects.create(title='Existing record',body='Details',publish_date=timezone.localdate(),created_by=user)
        from types import SimpleNamespace
        migrate=import_module('accounts.migrations.0007_consolidate_administrators').consolidate
        migrate(apps,SimpleNamespace(connection=connection));migrate(apps,SimpleNamespace(connection=connection))
        self.assertTrue(user.groups.filter(name='Administrator').exists());self.assertFalse(user.groups.filter(name='OSCA Editor').exists())
        post.refresh_from_db();self.assertEqual(post.created_by_id,user.pk)
        call_command('setup_osca_roles',verbosity=0)
        self.assertTrue(self.admin.groups.filter(name='Administrator').exists())
