from datetime import timedelta
from importlib import import_module
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from accounts.models import Senior, ChangeLog, AdministrativeAudit
from accounts.administration import ensure_administrator, account_state, change_status
from announcements.models import Announcement, InclusionRecord, AnnouncementRead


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

    def test_states_search_and_pagination(self):
        for n in range(2,24):
            Senior.objects.create(user=get_user_model().objects.create_user('senior'+str(n)),senior_id=str(10000+n),full_name='Fictional '+str(n))
        response=self.client.get(reverse('osca:seniors'));self.assertEqual(response.context['total'],23);self.assertEqual(len(response.context['page_obj']),20)
        self.assertEqual(len(self.client.get(reverse('osca:seniors'),{'page':2}).context['page_obj']),3)
        self.senior.onboarding_completed_at=timezone.now();self.senior.save()
        response=self.client.get(reverse('osca:seniors'),{'state':'active','q':'10001'});self.assertEqual(len(response.context['page_obj']),1)
        self.assertEqual(response.context['active'],1)

    def test_activity_grouping_filtering_and_complete_history(self):
        old=ChangeLog.objects.create(senior=self.senior,action='login')
        ChangeLog.objects.filter(pk=old.pk).update(created_at=timezone.now()-timedelta(days=4))
        ChangeLog.objects.create(senior=self.senior,action='address_updated')
        response=self.client.get(reverse('osca:activity'));self.assertEqual(response.context['page_obj'][0]['total'],2)
        response=self.client.get(reverse('osca:activity'),{'action':'login','senior':'10001'});self.assertEqual(response.context['page_obj'][0]['total'],1)
        response=self.client.get(reverse('osca:activity'),{'start':timezone.localdate().isoformat()});self.assertEqual(response.context['page_obj'][0]['total'],1)
        response=self.client.get(reverse('osca:activity'),{'start':'invalid'});self.assertEqual(len(response.context['page_obj']),0)
        response=self.client.get(reverse('osca:senior_detail',args=[self.senior.pk]),{'tab':'activity'});self.assertContains(response,'Address updated');self.assertContains(response,'Login')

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
