from accounts.administration import ensure_administrator
import base64
import json
import tempfile
from pathlib import Path
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from accounts.models import Senior
from benefits.models import Benefit
from announcements.models import (
    Announcement,
    AnnouncementAuditLog,
    AnnouncementNotificationDispatch,
    AnnouncementSMSBatch,
    AnnouncementSMSRecipient,
    InclusionRecord,
)
from announcements.roles import ensure_osca_groups
from announcements.sms import normalize_mobile_number, sms_metrics

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j9ioAAAAASUVORK5CYII=')


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AnnouncementWizardTests(TestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        setting = override_settings(MEDIA_ROOT=self.media.name)
        setting.enable(); self.addCleanup(setting.disable)
        self.groups = ensure_osca_groups()
        User = get_user_model()
        self.publisher = User.objects.create_user('writer', password='TestPassword123!', is_staff=True)
        self.publisher.groups.add(self.groups[1])
        self.admin = User.objects.create_user('maintenance', is_staff=True)
        self.admin.groups.add(self.groups[2])
        self.editor = User.objects.create_user('legacy', is_staff=True)
        self.editor.groups.add(self.groups[0])
        self.senior = Senior.objects.create(user=User.objects.create_user('senior'), senior_id='10001', full_name='Fictional Senior')
        self.benefit = Benefit.objects.create(name='Test pension')
        self.administrator_group = ensure_administrator()
        self.publisher.groups.set([self.administrator_group])
        self.admin.groups.set([self.administrator_group])
        self.client.force_login(self.publisher)

    def data(self, **kwargs):
        values = {'title': 'New advisory', 'body': 'Official details.', 'post_type': 'main', 'publish_date': timezone.localdate().isoformat(), 'step': '1', 'action': 'save', 'requirements': '[]'}
        values.update(kwargs); return values

    def create(self, **kwargs):
        page = self.client.get(reverse('osca:announcement_create'))
        self.assertEqual(page.status_code, 200)
        return self.client.post(reverse('osca:announcement_create_save'), self.data(creation_token=page.context['initial']['creation_token'], **kwargs))

    def update(self, post, **kwargs):
        post.refresh_from_db()
        return self.client.post(reverse('osca:announcement_save', args=[post.pk]), self.data(version=post.updated_at.isoformat(), **kwargs))

    def csv(self, contents='senior_id\n10001\n'):
        return SimpleUploadedFile('beneficiaries.csv', contents.encode(), content_type='text/csv')

    def test_title_only_autosave_is_private_draft_with_no_inclusions_or_dispatch(self):
        response = self.create(body='', publish_date='', workflow_state='published', is_published='on', published_by=self.admin.pk)
        self.assertEqual(response.status_code, 200, response.content)
        post = Announcement.objects.get()
        self.assertEqual(post.workflow_state, 'draft'); self.assertFalse(post.is_published)
        self.assertEqual(post.created_by, self.publisher)
        self.assertEqual(post.body, '')
        self.assertFalse(InclusionRecord.objects.exists()); self.assertFalse(AnnouncementNotificationDispatch.objects.exists())
        self.assertContains(self.client.get(response.json()['edit_url']), 'All changes saved')

    def test_authorized_staff_can_explicitly_add_normalized_benefit_program(self):
        response = self.create(
            benefit='', benefit_new_name='  Barangay   Wellness Program  ',
        )
        self.assertEqual(response.status_code, 200, response.content)
        program = Benefit.objects.get(name='Barangay Wellness Program')
        post = Announcement.objects.get()
        self.assertEqual(post.benefit, program)
        self.assertEqual(response.json()['benefit'], {'id': program.pk, 'name': program.name})

    def test_new_benefit_reuses_case_insensitive_match_and_general_remains_available(self):
        program = Benefit.objects.create(name='Barangay Wellness Program')
        response = self.create(
            benefit='', benefit_new_name=' barangay wellness program ',
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Benefit.objects.filter(name__iexact='Barangay Wellness Program').count(), 1)
        self.assertEqual(Announcement.objects.get().benefit, program)

        general = self.create(benefit='', benefit_new_name='')
        self.assertEqual(general.status_code, 200, general.content)
        self.assertIsNone(Announcement.objects.order_by('pk').last().benefit)

    def test_benefit_creation_requires_permission_on_direct_autosave_request(self):
        self.administrator_group.permissions.remove(
            *self.administrator_group.permissions.filter(
                content_type__app_label='benefits', codename='add_benefit',
            )
        )
        self.publisher = get_user_model().objects.get(pk=self.publisher.pk)
        self.client.force_login(self.publisher)
        page = self.client.get(reverse('osca:announcement_create'))
        self.assertEqual(page.status_code, 200)
        self.assertFalse(page.context['can_add_benefit'])
        response = self.client.post(
            reverse('osca:announcement_create_save'),
            self.data(
                creation_token=page.context['initial']['creation_token'],
                benefit='', benefit_new_name='Unauthorized Program',
            ),
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Benefit.objects.filter(name='Unauthorized Program').exists())
        self.assertFalse(Announcement.objects.exists())

    def test_benefit_combobox_permission_and_saved_selection_are_rendered(self):
        response = self.client.get(reverse('osca:announcement_create'))
        self.assertContains(response, 'data-can-add="true"')
        self.assertContains(response, 'General announcement (no program)')
        created = self.create(benefit=self.benefit.pk)
        post = Announcement.objects.get(pk=created.json()['id'])
        reopened = self.client.get(reverse('osca:announcement_edit', args=[post.pk]))
        self.assertEqual(reopened.context['form']['benefit'].value(), self.benefit.pk)

        self.administrator_group.permissions.remove(
            *self.administrator_group.permissions.filter(
                content_type__app_label='benefits', codename='add_benefit',
            )
        )
        self.publisher = get_user_model().objects.get(pk=self.publisher.pk)
        self.client.force_login(self.publisher)
        restricted = self.client.get(reverse('osca:announcement_create'))
        self.assertContains(restricted, 'data-can-add="false"')

    def test_next_and_validate_require_content_and_title(self):
        for action in ['next', 'validate']:
            response = self.create(body='', action=action)
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.create(title='').status_code, 422)
        self.assertFalse(Announcement.objects.exists())

    def test_invalid_csv_is_atomic_with_session_scoped_error_report(self):
        response = self.create(benefit=self.benefit.pk, list_file=self.csv('senior_id\n10001\n10001\n99999\n'))
        self.assertEqual(response.status_code, 422, response.content)
        report_url = response.json()['report_url']
        self.assertContains(self.client.get(report_url), 'Duplicate Senior ID')
        other = Client(); other.force_login(self.admin)
        self.assertEqual(other.get(report_url).status_code, 404)
        self.assertFalse(Announcement.objects.exists()); self.assertFalse(InclusionRecord.objects.exists())
        self.assertFalse(list(Path(self.media.name).rglob('*.csv')))

    def test_beneficiary_csv_requires_clear_step_one_configuration(self):
        response = self.create(list_file=self.csv(), benefit='', post_type='main', step='4', action='next')
        self.assertEqual(response.status_code, 422)
        self.assertIn('Select a benefit program in Step 1', response.json()['errors']['benefit'][0])
        self.assertFalse(Announcement.objects.exists())
        response = self.create(
            list_file=self.csv(), benefit=self.benefit.pk,
            post_type='reminder', step='4', action='next',
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn('Set Announcement type to Main in Step 1', response.json()['errors']['post_type'][0])
        self.assertFalse(Announcement.objects.exists())

    def test_valid_csv_reaches_sms_step_and_retains_announcement_configuration(self):
        response = self.create(
            benefit=self.benefit.pk, post_type='main', step='1', action='next',
        )
        self.assertEqual(response.status_code, 200, response.content)
        post = Announcement.objects.get()
        for step in ('2', '3'):
            response = self.update(
                post, benefit=self.benefit.pk, post_type='main',
                step=step, action='next',
            )
            self.assertEqual(response.status_code, 200, response.content)
        response = self.update(
            post, benefit=self.benefit.pk, post_type='main',
            list_file=self.csv(), step='4', action='next',
        )
        self.assertEqual(response.status_code, 200, response.content)
        post.refresh_from_db()
        self.assertEqual(post.benefit, self.benefit)
        self.assertEqual(post.post_type, 'main')
        self.assertTrue(post.list_file)
        self.assertEqual(response.json()['beneficiary_count'], 1)
        self.assertEqual(response.json()['sms']['summary']['total'], 1)

    def test_invalid_replacement_preserves_existing_draft_and_file(self):
        self.assertEqual(self.create(benefit=self.benefit.pk, list_file=self.csv()).status_code, 200)
        post = Announcement.objects.get(); name = post.list_file.name
        response = self.update(post, benefit=self.benefit.pk, title='Should roll back', list_file=self.csv('bad\n10001'))
        self.assertEqual(response.status_code, 422)
        post.refresh_from_db(); self.assertEqual(post.title, 'New advisory'); self.assertEqual(post.list_file.name, name)

    def test_files_and_ordered_requirements_survive_saves_and_resume(self):
        rows = [{'key': 'id', 'audience': 'senior', 'text': 'Senior ID'}, {'key': 'letter', 'audience': 'proxy', 'text': 'Authorization letter'}]
        response = self.create(photo=SimpleUploadedFile('poster.png', PNG), reference_id=SimpleUploadedFile('sample.png', PNG), requirements=json.dumps(rows))
        self.assertEqual(response.status_code, 200, response.content)
        post = Announcement.objects.get(); poster = post.photo.name
        result_rows = response.json()['requirements']; self.assertTrue(result_rows[0]['reference_id'])
        result_rows.insert(0, {'key': 'copy', 'audience': 'senior', 'text': 'Photocopy'})
        response = self.update(post, requirements=json.dumps(result_rows))
        self.assertEqual(response.status_code, 200, response.content)
        post.refresh_from_db(); self.assertEqual(post.required_documents, 'Photocopy\nSenior ID'); self.assertEqual(post.photo.name, poster)
        self.assertEqual(post.requirement_images.count(), 1)
        page = self.client.get(reverse('osca:announcement_edit', args=[post.pk]))
        self.assertEqual(page.context['initial']['requirements'][0]['text'], 'Photocopy')
        reference = post.requirement_images.get(); self.assertEqual(reference.requirement_text, 'Senior ID')
        file_response = self.client.get(reverse('osca:requirement_file', args=[post.pk, reference.pk]))
        self.assertEqual(file_response.status_code, 200)
        self.assertEqual(b"".join(file_response.streaming_content), PNG)
        result_rows[1]['remove_image'] = True
        response = self.update(post, requirements=json.dumps(result_rows), **{'photo-clear': 'on'})
        self.assertEqual(response.status_code, 200); post.refresh_from_db(); self.assertFalse(post.photo); self.assertFalse(post.requirement_images.exists())

    def test_cross_announcement_reference_is_rejected(self):
        self.create(requirements=json.dumps([{'key':'id','audience':'senior','text':'ID'}]), reference_id=SimpleUploadedFile('sample.png', PNG))
        reference = Announcement.objects.get().requirement_images.get()
        response = self.create(requirements=json.dumps([{'key':'stolen','audience':'senior','text':'ID','reference_id':reference.pk}]))
        self.assertEqual(response.status_code, 422); self.assertEqual(Announcement.objects.count(), 1)

    def test_invalid_image_and_pdf_rejected(self):
        for name, filename in [('photo','poster.png'), ('pdf_file','list.pdf')]:
            response = self.create(**{name: SimpleUploadedFile(filename, b'<script>invalid</script>')})
            self.assertEqual(response.status_code, 422, response.content)
        self.assertFalse(Announcement.objects.exists())

    def test_stale_version_cannot_overwrite_and_creation_retry_cannot_duplicate(self):
        page = self.client.get(reverse('osca:announcement_create')); token = page.context['initial']['creation_token']
        response = self.client.post(reverse('osca:announcement_create_save'), self.data(creation_token=token))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.post(reverse('osca:announcement_create_save'), self.data(creation_token=token)).status_code, 409)
        post = Announcement.objects.get(); version = response.json()['version']
        self.assertEqual(self.update(post, title='New version').status_code, 200)
        response = self.client.post(reverse('osca:announcement_save', args=[post.pk]), self.data(version=version, title='Stale edit'))
        self.assertEqual(response.status_code, 409); post.refresh_from_db(); self.assertEqual(post.title, 'New version')

    def validated_post(self):
        response = self.create(action='validate', benefit=self.benefit.pk, list_file=self.csv())
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()['valid']); return Announcement.objects.get(), response.json()

    def test_review_confirm_publish_revision_and_archive_workflow(self):
        post, result = self.validated_post()
        self.assertNotIn('10001', result['review_html']); self.assertFalse(InclusionRecord.objects.exists())
        self.assertEqual(self.client.post(result['publish_url'], {'review_token': result['review_token'], 'confirm':'yes'}).status_code, 200)
        post.refresh_from_db(); self.assertTrue(post.is_published); self.assertEqual(post.inclusion_records.count(), 1)
        self.assertEqual(self.client.post(result['publish_url'], {'review_token': result['review_token'], 'confirm':'yes'}).status_code, 409)
        self.assertEqual(AnnouncementAuditLog.objects.filter(action='published').count(), 1)
        self.assertFalse(AnnouncementNotificationDispatch.objects.exists())
        response = self.client.post(reverse('osca:announcement_revision', args=[post.pk])); self.assertEqual(response.status_code, 302)
        revision = post.revisions.get(); post.refresh_from_db(); self.assertTrue(post.is_published)
        response = self.update(revision, action='validate', benefit=self.benefit.pk, title='Revised pension')
        self.assertEqual(response.status_code, 200, response.content); result = response.json()
        self.assertEqual(self.client.post(result['publish_url'], {'review_token':result['review_token'], 'confirm':'yes'}).status_code, 200)
        post.refresh_from_db(); revision.refresh_from_db(); self.assertEqual(post.workflow_state, 'archived'); self.assertTrue(revision.is_published)
        detail = self.client.get(reverse('osca:announcement_detail', args=[revision.pk])); self.assertEqual(detail.status_code, 200)
        response = self.client.post(reverse('osca:announcement_archive', args=[revision.pk]), {'confirm':'yes','version':detail.context['version']})
        self.assertEqual(response.status_code, 302); revision.refresh_from_db(); self.assertEqual(revision.workflow_state, 'archived')
        self.assertTrue(revision.inclusion_records.exists())

    def test_sms_batch_is_simulation_only_and_snapshots_recipient_statuses(self):
        self.senior.mobile_number = '09171234567'
        self.senior.save()
        User = get_user_model()
        recipients = [
            ('10002', 'Duplicate Recipient', '+63 917 123 4567'),
            ('10003', 'Missing Recipient', ''),
            ('10004', 'Invalid Recipient', '12345'),
            ('10005', 'Ready Recipient', '09981234567'),
        ]
        for senior_id, full_name, number in recipients:
            Senior.objects.create(
                user=User.objects.create_user(f'senior-{senior_id}'),
                senior_id=senior_id,
                full_name=full_name,
                mobile_number=number,
            )
        csv_file = self.csv('senior_id\n10001\n10002\n10003\n10004\n10005\n')
        response = self.create(
            action='validate', benefit=self.benefit.pk, list_file=csv_file,
            sms_enabled='on', sms_message='PADASIG: Test payout announcement.', step='5',
        )
        self.assertEqual(response.status_code, 200, response.content)
        post = Announcement.objects.get()
        batch = AnnouncementSMSBatch.objects.get(announcement=post)
        self.assertTrue(batch.enabled)
        self.assertEqual(batch.mode, AnnouncementSMSBatch.MODE_SIMULATION)
        self.assertEqual(batch.recipients.count(), 5)
        self.assertEqual(batch.recipients.filter(status=AnnouncementSMSRecipient.Status.READY).count(), 1)
        self.assertEqual(batch.recipients.filter(status=AnnouncementSMSRecipient.Status.DUPLICATE).count(), 2)
        self.assertEqual(batch.recipients.filter(status=AnnouncementSMSRecipient.Status.MISSING).count(), 1)
        self.assertEqual(batch.recipients.filter(status=AnnouncementSMSRecipient.Status.INVALID).count(), 1)
        result = response.json()
        self.assertContains(response, 'Simulation Mode')
        recipient_response = self.client.get(result['sms']['recipients_url'], {'q': 'Ready Recip'})
        self.assertEqual(recipient_response.status_code, 200)
        self.assertEqual(recipient_response.json()['total'], 1)
        self.assertEqual(recipient_response.json()['rows'][0]['senior_id'], '10005')

        publish = self.client.post(
            result['publish_url'],
            {'review_token': result['review_token'], 'confirm': 'yes'},
        )
        self.assertEqual(publish.status_code, 200, publish.content)
        dispatch = AnnouncementNotificationDispatch.objects.get(announcement=post)
        self.assertEqual(dispatch.mode, AnnouncementNotificationDispatch.MODE_SIMULATION)
        self.assertEqual(dispatch.status, AnnouncementNotificationDispatch.Status.SIMULATED)
        self.assertEqual(dispatch.recipient_count, 1)
        self.assertEqual(batch.recipients.count(), 5)

        revision_response = self.client.post(reverse('osca:announcement_revision', args=[post.pk]))
        self.assertEqual(revision_response.status_code, 302)
        revision = post.revisions.get()
        self.assertFalse(revision.sms_batch.enabled)
        self.assertEqual(revision.sms_batch.message, batch.message)
        self.assertEqual(revision.sms_batch.recipients.count(), 5)
        self.assertEqual(AnnouncementNotificationDispatch.objects.count(), 1)

    def test_sms_message_validation_and_segment_estimates(self):
        response = self.create(sms_enabled='on', sms_message='', step='5')
        self.assertEqual(response.status_code, 422)
        self.assertIn('sms_message', response.json()['errors'])
        self.assertFalse(Announcement.objects.exists())
        self.assertEqual(normalize_mobile_number('0917 123 4567'), '+639171234567')
        self.assertEqual(normalize_mobile_number('0917-ABC-4567'), '')
        self.assertEqual(sms_metrics('a' * 161)['segments'], 2)
        self.assertEqual(sms_metrics('Paanyaya 🎉')['encoding'], 'Unicode')

    @override_settings(SMS_ENABLED=True)
    def test_live_sms_publish_requires_separate_explicit_confirmation(self):
        self.senior.mobile_number = '09171234567'
        self.senior.save()
        response = self.create(
            action='validate', benefit=self.benefit.pk, list_file=self.csv(),
            sms_enabled='on', sms_message='PADASIG live confirmation test.', step='5',
        )
        self.assertEqual(response.status_code, 200, response.content)
        result = response.json()
        post = Announcement.objects.get()
        rejected = self.client.post(result['publish_url'], {
            'review_token': result['review_token'], 'confirm': 'yes',
        })
        self.assertEqual(rejected.status_code, 409)
        post.refresh_from_db()
        self.assertEqual(post.workflow_state, Announcement.WorkflowState.DRAFT)
        self.assertFalse(AnnouncementNotificationDispatch.objects.exists())

        accepted = self.client.post(result['publish_url'], {
            'review_token': result['review_token'], 'confirm': 'yes',
            'sms_confirm': 'yes',
        })
        self.assertEqual(accepted.status_code, 200, accepted.content)
        dispatch = AnnouncementNotificationDispatch.objects.get(announcement=post)
        self.assertEqual(dispatch.mode, AnnouncementNotificationDispatch.MODE_LIVE)
        self.assertEqual(dispatch.status, AnnouncementNotificationDispatch.Status.QUEUED)

    def test_sms_snapshot_survives_navigation_after_uploaded_input_is_cleared(self):
        self.senior.mobile_number = '09171234567'
        self.senior.save()
        first = self.create(benefit=self.benefit.pk, list_file=self.csv(), step='4', action='next')
        self.assertEqual(first.status_code, 200, first.content)
        post = Announcement.objects.get()
        self.assertEqual(post.sms_batch.recipients.count(), 1)
        second = self.update(
            post, benefit=self.benefit.pk, step='5', action='save',
            sms_enabled='on', sms_message='PADASIG: Saved simulation.',
        )
        self.assertEqual(second.status_code, 200, second.content)
        post.refresh_from_db()
        self.assertEqual(post.sms_batch.recipients.count(), 1)
        self.assertEqual(post.sms_batch.recipients.get().status, AnnouncementSMSRecipient.Status.READY)

    def test_confirmation_stale_review_and_cross_actor_review_rejected(self):
        post, result = self.validated_post()
        self.assertEqual(self.client.post(result['publish_url'], {'review_token':result['review_token']}).status_code, 409)
        other = Client(); other.force_login(self.admin)
        self.assertEqual(other.post(result['publish_url'], {'review_token':result['review_token'], 'confirm':'yes'}).status_code, 409)
        self.update(post, benefit=self.benefit.pk, title='Changed since review')
        self.assertEqual(self.client.post(result['publish_url'], {'review_token':result['review_token'], 'confirm':'yes'}).status_code, 409)
        post.refresh_from_db(); self.assertEqual(post.workflow_state,'draft')

    def test_publication_revalidates_saved_csv(self):
        post, result = self.validated_post()
        Path(post.list_file.path).write_text('senior_id\n99999\n')
        self.assertEqual(self.client.post(result['publish_url'], {'review_token':result['review_token'],'confirm':'yes'}).status_code, 409)
        self.assertFalse(InclusionRecord.objects.exists())

    def test_missing_saved_csv_blocks_review(self):
        post, _ = self.validated_post(); Path(post.list_file.path).unlink()
        response = self.client.get(reverse('osca:announcement_detail', args=[post.pk]))
        self.assertContains(response, 'unavailable'); self.assertFalse(response.context['valid'])

    def test_detail_uses_continuous_accessible_announcement_overview(self):
        post, result = self.validated_post()
        response = self.client.get(reverse('osca:announcement_detail', args=[post.pk]))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertLess(content.index('Uploaded files'), content.index('SMS batch'))
        self.assertLess(content.index('SMS batch'), content.index('Senior-side preview'))
        self.assertContains(response, 'aria-label="See private CSV"')
        self.assertContains(response, result['files']['list_file']['url'])
        self.assertContains(response, 'Preview only. Individual inclusion status')
        self.assertContains(response, 'No provider request will be made')

    def test_roles_csrf_and_post_only_mutations(self):
        for user in [self.editor, self.senior.user]:
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse('osca:announcement_create')).status_code, 403)
            self.assertEqual(self.client.post(reverse('osca:announcement_create_save'), self.data()).status_code, 403)
        client = Client(enforce_csrf_checks=True); client.force_login(self.publisher)
        self.assertEqual(client.post(reverse('osca:announcement_create_save'), self.data()).status_code, 403)
        self.client.force_login(self.publisher)
        self.assertEqual(self.client.get(reverse('osca:announcement_create_save')).status_code, 405)

    def test_removed_model_permission_blocks_saves_and_private_file_access(self):
        post, result = self.validated_post()
        self.administrator_group.permissions.remove(*self.administrator_group.permissions.filter(codename__in=['change_announcement','view_inclusionrecord','publish_announcement']))
        self.assertEqual(self.update(post).status_code, 403)
        self.assertEqual(self.client.get(result['files']['list_file']['url']).status_code, 403)
        self.assertEqual(self.client.post(result['publish_url'], {'confirm':'yes','review_token':result['review_token']}).status_code, 403)

    def test_published_record_cannot_be_autosaved(self):
        post, result = self.validated_post()
        self.client.post(result['publish_url'], {'review_token':result['review_token'],'confirm':'yes'})
        self.assertEqual(self.update(post, title='Unauthorized direct edit').status_code, 409)
        post.refresh_from_db(); self.assertEqual(post.title, 'New advisory')

    def test_error_report_escapes_rejected_spreadsheet_formulas(self):
        response = self.create(benefit=self.benefit.pk, list_file=self.csv('senior_id\n=1+1\n'))
        self.assertEqual(response.status_code, 422)
        self.assertContains(self.client.get(response.json()['report_url']), "'=1+1")

    def test_invalid_payout_and_duplicate_requirements_rejected(self):
        self.assertEqual(self.create(amount='-1').status_code, 422)
        partial_time = self.create(payout_start_time='10:00')
        self.assertEqual(partial_time.status_code, 422)
        self.assertEqual(
            partial_time.json()['errors']['payout_end_time'][0],
            'Please enter the payout end time.',
        )
        self.assertNotContains(partial_time, 'announcement_valid_payout_times', status_code=422)
        rows = [{'key':'a','audience':'senior','text':'ID'},{'key':'b','audience':'senior','text':'ID'}]
        self.assertEqual(self.create(requirements=json.dumps(rows)).status_code, 422)
        self.assertFalse(Announcement.objects.exists())

    def test_general_announcement_may_skip_empty_payout_step(self):
        response = self.create(action='next', step='2')
        self.assertEqual(response.status_code, 200, response.content)
        post = Announcement.objects.get()
        self.assertIsNone(post.payout_date)
        self.assertIsNone(post.payout_start_time)
        self.assertIsNone(post.payout_end_time)
        self.assertEqual(post.venue, '')
        self.assertEqual(response.json()['step_states']['2'], 'skipped')

    def test_payout_next_requires_complete_conditional_group(self):
        response = self.create(action='next', step='2', amount='500')
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            set(response.json()['errors']),
            {'payout_date', 'payout_start_time', 'payout_end_time', 'venue'},
        )
        self.assertFalse(Announcement.objects.exists())

    def test_draft_allows_schema_safe_partial_payout_but_not_invalid_times(self):
        response = self.create(action='save', step='2', payout_date=timezone.localdate().isoformat(), venue='City Hall')
        self.assertEqual(response.status_code, 200, response.content)
        post = Announcement.objects.get()
        self.assertEqual(post.venue, 'City Hall')
        invalid = self.update(post, action='save', step='2', payout_start_time='10:00', payout_end_time='10:00')
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(
            invalid.json()['errors']['payout_end_time'][0],
            'Payout end time must be later than the start time.',
        )
        post.refresh_from_db()
        self.assertIsNone(post.payout_start_time)
        self.assertIsNone(post.payout_end_time)

    def test_complete_payout_group_advances_and_amount_remains_optional(self):
        response = self.create(
            action='next', step='2', payout_date=timezone.localdate().isoformat(),
            payout_start_time='08:00', payout_end_time='09:00', venue='City Hall',
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['step_states']['2'], 'completed')
        self.assertIsNone(Announcement.objects.get().amount)
