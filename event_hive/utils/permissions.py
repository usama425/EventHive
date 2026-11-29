"""Who sees which event.

Hive Managers, Hive Finance and System Managers see every event. Everyone else (organisers, check-in staff,
reviewers) only sees the events they created or are on the team of (the Team tab of the event), and
everything that belongs to those events: ticket types, bookings, tickets, check-ins, sessions, proposals,
sponsorships, leads and payments. Attendee records follow their tickets.

The same rule drives list views and reports (``permission_query_conditions``), opening a document
(``has_permission``) and the custom pages and APIs (``require_event_access``)."""

import frappe
from frappe import _

ALL_EVENTS_ROLES = {"System Manager", "Hive Manager", "Hive Finance"}
HIVE_ROLES = {"Hive Manager", "Hive Organizer", "Hive Check-in Staff", "Hive Reviewer", "Hive Finance"}


def sees_all_events(user: str | None = None) -> bool:
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	return bool(ALL_EVENTS_ROLES & set(frappe.get_roles(user)))


def _team_events_sql(user: str) -> str:
	user = frappe.db.escape(user)
	return (
		f"(select tm.parent from `tabHive Event Team Member` tm where tm.parenttype = 'Hive Event' "
		f"and tm.user = {user} union select ev.name from `tabHive Event` ev where ev.owner = {user})"
	)


def team_events(user: str | None = None) -> list[str]:
	user = user or frappe.session.user
	return frappe.db.sql_list(_team_events_sql(user))


def can_access_event(event: str | None, user: str | None = None) -> bool:
	user = user or frappe.session.user
	if sees_all_events(user):
		return True
	if not event:
		return False
	if frappe.db.get_value("Hive Event", event, "owner") == user:
		return True
	return bool(
		frappe.db.exists(
			"Hive Event Team Member", {"parenttype": "Hive Event", "parent": event, "user": user}
		)
	)


def require_event_access(event: str | None, user: str | None = None):
	if not can_access_event(event, user):
		frappe.throw(_("You are not on the team of event {0}.").format(event), frappe.PermissionError)


def has_any_role(*roles: str, user: str | None = None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(set(roles) & set(frappe.get_roles(user)))


def require_role(*roles: str):
	if not has_any_role("System Manager", "Hive Manager", *roles):
		frappe.throw(_("You are not permitted to do this."), frappe.PermissionError)


def team_role(event: str, user: str | None = None) -> set:
	user = user or frappe.session.user
	return set(
		frappe.get_all(
			"Hive Event Team Member",
			filters={"parenttype": "Hive Event", "parent": event, "user": user},
			pluck="team_role",
		)
	)


def grant_role(user: str | None, role: str):
	"""Give an existing, enabled user a website role (Hive Attendee, Speaker, Exhibitor) so the portal menu
	shows them their pages. The row is added directly: buyers and speakers are often guests at that moment."""
	if not user or user in ("Administrator", "Guest") or not frappe.db.get_value("User", user, "enabled"):
		return
	if frappe.db.exists("Has Role", {"parent": user, "parenttype": "User", "role": role}):
		return
	now = frappe.utils.now_datetime()
	frappe.get_doc(
		{
			"doctype": "Has Role",
			"parent": user,
			"parenttype": "User",
			"parentfield": "roles",
			"role": role,
			"creation": now,
			"modified": now,
			"owner": "Administrator",
			"modified_by": "Administrator",
		}
	).db_insert()
	frappe.clear_cache(user=user)


def has_app_permission() -> bool:
	return has_any_role("System Manager", *HIVE_ROLES)


# ---------------------------------------------------------------- list views and reports


def event_condition(column: str, user: str | None = None) -> str:
	"""For report SQL: '' for users who see every event, otherwise ' and <column> in (their events)'."""
	user = user or frappe.session.user
	if sees_all_events(user):
		return ""
	return f" and {column} in {_team_events_sql(user)}"


def _event_query(doctype: str, user: str | None, field: str = "event", allow_empty: bool = False) -> str:
	user = user or frappe.session.user
	if sees_all_events(user):
		return ""
	column = f"`tab{doctype}`.`{field}`"
	condition = f"{column} in {_team_events_sql(user)}"
	if allow_empty:
		condition = f"({column} is null or {column} = '' or {condition})"
	return condition


def event_query(user=None):
	return _event_query("Hive Event", user, field="name")


def ticket_type_query(user=None):
	return _event_query("Hive Ticket Type", user)


def discount_code_query(user=None):
	return _event_query("Hive Discount Code", user, allow_empty=True)


def announcement_query(user=None):
	return _event_query("Hive Announcement", user)


def expense_query(user=None):
	return _event_query("Hive Event Expense", user)


def registration_query(user=None):
	return _event_query("Hive Registration", user)


def ticket_query(user=None):
	return _event_query("Hive Ticket", user)


def waitlist_query(user=None):
	return _event_query("Hive Waitlist Entry", user)


def check_in_query(user=None):
	return _event_query("Hive Check In", user)


def session_query(user=None):
	return _event_query("Hive Session", user)


def proposal_query(user=None):
	return _event_query("Hive Talk Proposal", user)


def session_booking_query(user=None):
	return _event_query("Hive Session Booking", user)


def feedback_query(user=None):
	return _event_query("Hive Feedback", user)


def package_query(user=None):
	return _event_query("Hive Sponsorship Package", user)


def sponsorship_query(user=None):
	return _event_query("Hive Sponsorship", user)


def booth_query(user=None):
	return _event_query("Hive Booth", user)


def lead_query(user=None):
	return _event_query("Hive Lead", user)


def payment_query(user=None):
	return _event_query("Hive Payment", user)


def attendee_query(user=None):
	user = user or frappe.session.user
	if sees_all_events(user):
		return ""
	return (
		"`tabHive Attendee`.`name` in (select t.attendee from `tabHive Ticket` t "
		f"where t.event in {_team_events_sql(user)})"
	)


# ---------------------------------------------------------------- opening a document


def event_permission(doc, ptype=None, user=None):
	"""Documents that belong to an event. New documents, and discount codes for every event, are allowed
	here; the role permissions still apply."""
	user = user or frappe.session.user
	if sees_all_events(user):
		return True
	if doc.doctype == "Hive Event":
		if doc.get("__islocal") or not doc.name or doc.owner == user:
			return True
		return can_access_event(doc.name, user)
	event = doc.get("event")
	if not event:
		return True
	return can_access_event(event, user)


def attendee_permission(doc, ptype=None, user=None):
	user = user or frappe.session.user
	if sees_all_events(user) or doc.get("__islocal") or not doc.name:
		return True
	events = frappe.get_all("Hive Ticket", filters={"attendee": doc.name}, pluck="event", distinct=True)
	if not events and doc.owner == user:
		return True
	return any(can_access_event(event, user) for event in events)


# ---------------------------------------------------------------- website (print and download)


def _website_access(doc, user) -> bool:
	"""Logged-in buyers and attendees can open and print their own bookings and tickets. (Links with a
	booking's secret key download through portal_api, which checks the key.)"""
	if not user or user == "Guest":
		return False
	if doc.doctype == "Hive Registration":
		return user in (doc.user, doc.buyer_email)
	if user == doc.attendee_email:
		return True
	if doc.attendee and frappe.db.get_value("Hive Attendee", doc.attendee, "user") == user:
		return True
	booking = frappe.db.get_value(
		"Hive Registration", doc.registration, ["user", "buyer_email"], as_dict=True
	)
	return bool(booking) and user in (booking.user, booking.buyer_email)


def registration_website_permission(doc, ptype=None, user=None, verbose=False):
	return _website_access(doc, user or frappe.session.user)


def ticket_website_permission(doc, ptype=None, user=None, verbose=False):
	return _website_access(doc, user or frappe.session.user)
