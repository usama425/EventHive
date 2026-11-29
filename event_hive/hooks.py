app_name = "event_hive"
app_title = "EventHive"
app_publisher = "Usama Abdullah"
app_description = "Event, conference and ticketing platform on Frappe: public event pages with online checkout (Frappe Payments gateways), ticket types, discount and access codes, waitlists, QR tickets and badges, on-site check-in, an agenda builder, call for papers with blind review, sponsorship packages, exhibitor lead capture and revenue reports (ERPNext optional)"
app_email = "uabdullah425@gmail.com"
app_license = "MIT"
required_apps = ["frappe"]

add_to_apps_screen = [
	{
		"name": "event_hive",
		"logo": "/assets/event_hive/images/eventhive-logo.svg",
		"title": "EventHive",
		"route": "/desk/eventhive",
		"has_permission": "event_hive.utils.permissions.has_app_permission",
	}
]

# Assets
app_include_css = "/assets/event_hive/css/event_hive.css"
app_include_js = "/assets/event_hive/js/event_hive.js"
web_include_css = "/assets/event_hive/css/event_hive_web.css"

# Installation
after_install = "event_hive.install.after_install"
after_migrate = "event_hive.install.after_migrate"
before_uninstall = "event_hive.install.before_uninstall"
before_tests = "event_hive.install.before_tests"

# Website: attendees land on their tickets, booth staff on lead capture, speakers on their proposals
role_home_page = {
	"Hive Attendee": "my-tickets",
	"Hive Exhibitor": "exhibitor",
	"Hive Speaker": "call-for-papers",
}
portal_menu_items = [
	{"title": "My Tickets", "route": "/my-tickets", "role": "Hive Attendee"},
	{"title": "My Talk Proposals", "route": "/call-for-papers", "role": "Hive Speaker"},
	{"title": "Exhibitor Leads", "route": "/exhibitor", "role": "Hive Exhibitor"},
]

calendars = ["Hive Event", "Hive Session"]

# Organisers, check-in staff and reviewers only see the events they are on the team of
_P = "event_hive.utils.permissions."
permission_query_conditions = {
	"Hive Event": _P + "event_query",
	"Hive Ticket Type": _P + "ticket_type_query",
	"Hive Discount Code": _P + "discount_code_query",
	"Hive Announcement": _P + "announcement_query",
	"Hive Event Expense": _P + "expense_query",
	"Hive Registration": _P + "registration_query",
	"Hive Attendee": _P + "attendee_query",
	"Hive Ticket": _P + "ticket_query",
	"Hive Waitlist Entry": _P + "waitlist_query",
	"Hive Check In": _P + "check_in_query",
	"Hive Payment": _P + "payment_query",
	"Hive Session": _P + "session_query",
	"Hive Talk Proposal": _P + "proposal_query",
	"Hive Session Booking": _P + "session_booking_query",
	"Hive Feedback": _P + "feedback_query",
	"Hive Sponsorship Package": _P + "package_query",
	"Hive Sponsorship": _P + "sponsorship_query",
	"Hive Booth": _P + "booth_query",
	"Hive Lead": _P + "lead_query",
}
has_permission = {
	doctype: _P + ("attendee_permission" if doctype == "Hive Attendee" else "event_permission")
	for doctype in permission_query_conditions
}
# buyers and attendees who log in can open and print their own bookings and tickets
has_website_permission = {
	"Hive Registration": _P + "registration_website_permission",
	"Hive Ticket": _P + "ticket_website_permission",
}

# Optional ERPNext accounting: a cancelled / deleted Journal Entry frees its Hive Payment
doc_events = {
	"Journal Entry": {
		"on_cancel": "event_hive.utils.accounting.on_journal_entry_cancel",
		"on_trash": "event_hive.utils.accounting.on_journal_entry_trash",
	},
}

scheduler_events = {
	"cron": {
		# unpaid holds and waitlist offers that ran out, scheduled announcements
		"*/5 * * * *": ["event_hive.tasks.every_five_minutes"],
	},
	"hourly": [
		# event statuses, feedback requests, certificates, workshop no-shows
		"event_hive.tasks.hourly",
	],
	"daily": [
		# reminders before events, re-count of the ticket figures
		"event_hive.tasks.daily",
	],
}

jinja = {
	"methods": [
		"event_hive.utils.jinja.hive_org",
		"event_hive.utils.jinja.hive_time",
		"event_hive.utils.jinja.hive_when",
		"event_hive.utils.jinja.hive_qr",
		"event_hive.utils.jinja.hive_money_words",
		"event_hive.utils.jinja.hive_event",
		"event_hive.utils.jinja.hive_ticket_type",
		"event_hive.utils.jinja.hive_booking_tickets",
		"event_hive.utils.jinja.hive_badge",
		"event_hive.utils.jinja.hive_agenda",
		"event_hive.utils.jinja.hive_certificate",
		"event_hive.utils.jinja.hive_payment_terms",
		"event_hive.utils.jinja.hive_event_cards",
	],
}
