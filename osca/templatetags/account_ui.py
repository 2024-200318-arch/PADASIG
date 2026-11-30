from django import template
from django.utils.html import format_html

register=template.Library()

ANNOUNCEMENT_ROUTES = {
    'announcements', 'announcement_create', 'announcement_create_save',
    'announcement_edit', 'announcement_save', 'announcement_detail',
    'announcement_publish', 'announcement_revision', 'announcement_archive',
    'announcement_remove', 'announcement_remove_bulk', 'announcement_file', 'requirement_file',
    'validation_report',
}
SENIOR_ROUTES = {'seniors', 'senior_create', 'senior_detail', 'senior_edit'}
ADMINISTRATOR_ROUTES = {'staff', 'staff_create'}
SETTINGS_ROUTES = {'password', 'password_done'}


def sidebar_section(match):
    """Return exactly one sidebar section for the current OSCA route."""
    if not match:
        return None

    name = match.url_name
    kwargs = match.kwargs or {}
    if name in ANNOUNCEMENT_ROUTES:
        return 'announcements'
    if name in {'records', 'record_detail'}:
        return {'inclusions': 'inclusions', 'reads': 'reads'}.get(kwargs.get('kind'))
    if name in SENIOR_ROUTES:
        return 'seniors'
    if name in ADMINISTRATOR_ROUTES:
        return 'administrators'
    if name == 'account_action':
        return {'senior': 'seniors', 'staff': 'administrators'}.get(kwargs.get('kind'))
    if name == 'activity':
        return 'activity'
    if name in SETTINGS_ROUTES:
        return 'settings'
    return None


@register.simple_tag(takes_context=True)
def sidebar_item_attrs(context, section):
    """Render the active attributes used by every shared sidebar item."""
    request = context.get('request')
    match = getattr(request, 'resolver_match', None)
    if sidebar_section(match) == section:
        return format_html('class="nav-current" aria-current="page"')
    return format_html('class="nav-link"')

@register.simple_tag(takes_context=True)
def page_url(context, number):
    query=context['request'].GET.copy(); query['page']=number
    return '?' + query.urlencode()


@register.filter
def accessible_widget(bound_field):
    """Render a bound field with server-side error/help relationships intact."""
    described_by = []
    if bound_field.help_text:
        described_by.append(f'{bound_field.id_for_label}-help')
    if bound_field.errors:
        described_by.append(f'{bound_field.id_for_label}-error')
    attrs = {}
    if described_by:
        attrs['aria-describedby'] = ' '.join(described_by)
    if bound_field.errors:
        attrs['aria-invalid'] = 'true'
    return bound_field.as_widget(attrs=attrs)
