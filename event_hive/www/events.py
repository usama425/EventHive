import frappe
from frappe import _
from frappe.utils import cint

from event_hive.utils.settings import get_settings
from event_hive.utils.website import event_cards

no_cache = 1


def get_context(context):
	settings = get_settings()
	context.no_cache = 1
	context.title = settings.events_page_title or _("Upcoming Events")
	context.events = event_cards()
	context.past_events = event_cards(past=True) if cint(settings.show_past_events) else []
	context.metatags = {
		"title": context.title,
		"description": _("Conferences, workshops and meetups: book your tickets online."),
	}
	return context
