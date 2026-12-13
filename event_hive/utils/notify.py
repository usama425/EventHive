"""Desk notifications, realtime events for the live pages, and optional email."""

import frappe


def can_send_email() -> bool:
	return bool(frappe.db.exists("Email Account", {"enable_outgoing": 1, "default_outgoing": 1}))


def send_email(
	recipients, subject, template, args, reference=(None, None), attachments=None, reply_to=None
) -> bool:
	"""Queue an email; never lets a mail problem break the action that sends it."""
	recipients = sorted({r for r in recipients or [] if r and r not in ("Administrator", "Guest")})
	if not recipients or frappe.flags.in_hive_demo or not can_send_email():
		return False
	try:
		frappe.sendmail(
			recipients=recipients,
			subject=subject,
			template=template,
			args=args,
			reference_doctype=reference[0],
			reference_name=reference[1],
			attachments=attachments,
			reply_to=reply_to,
		)
	except Exception:
		frappe.log_error(title="EventHive: email failed")
		return False
	else:
		return True


def users_with_role(*role_names: str) -> list[str]:
	users = frappe.get_all(
		"Has Role",
		filters={
			"role": ("in", role_names),
			"parenttype": "User",
			"parent": ("not in", ("Administrator", "Guest")),
		},
		pluck="parent",
		distinct=True,
	)
	return [u for u in users if frappe.db.get_value("User", u, "enabled")]


def notify(
	users, subject: str, message: str | None = None, doctype: str | None = None, name: str | None = None
):
	"""Notification Log entry plus an instant pop-up in the desk (see public/js/event_hive.js)."""
	users = sorted({u for u in users or [] if u and u != "Guest"})
	if not users or frappe.flags.in_hive_demo:
		return
	try:
		from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

		enqueue_create_notification(
			users,
			{
				"type": "Alert",
				"subject": subject,
				"email_content": message or subject,
				"document_type": doctype,
				"document_name": name,
				"from_user": frappe.session.user if frappe.session.user != "Guest" else "Administrator",
			},
		)
	except Exception:
		frappe.log_error(title="EventHive: notification failed")
	for user in users:
		frappe.publish_realtime(
			"hive_alert",
			{"subject": subject, "doctype": doctype, "name": name},
			user=user,
			after_commit=True,
		)


def notify_managers(subject: str, message: str | None = None, doctype=None, name=None):
	notify(users_with_role("Hive Manager"), subject, message, doctype, name)


def event_team(event: str, roles: tuple = (), only_notify: bool = False) -> list[str]:
	"""The users on an event's team (optionally only some roles, or only those who asked to be notified)."""
	filters = {"parenttype": "Hive Event", "parent": event}
	if roles:
		filters["team_role"] = ("in", roles)
	if only_notify:
		filters["notify"] = 1
	return frappe.get_all("Hive Event Team Member", filters=filters, pluck="user", distinct=True)


def broadcast(event_name: str, payload: dict):
	"""Tell every open Event Hub, Check-in or Agenda Builder page to refresh, once the transaction commits."""
	if frappe.flags.in_hive_demo:
		return
	frappe.publish_realtime(event_name, payload, after_commit=True)


def sale_made(event: str, **payload):
	broadcast("hive_sale", {"event": event, **payload})


def checked_in(event: str, **payload):
	broadcast("hive_check_in", {"event": event, **payload})


def agenda_changed(event: str, **payload):
	broadcast("hive_agenda", {"event": event, **payload})
