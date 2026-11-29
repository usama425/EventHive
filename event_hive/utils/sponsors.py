"""Sponsors and exhibitors.

A sponsorship is a deal for one of the event's packages (Platinum, Gold...). A package can be limited to a
number of sponsors: confirming locks the package so two deals can't take its last slot. Confirming also
copies the package's benefits into a checklist, takes the booth (if one is assigned), issues the free
passes as complimentary tickets (sent to the sponsor's contact, who passes them on to their staff) and
puts the logo on the event page, tier by tier.

At the event, booth staff (website users listed on the sponsor) scan attendees' badges at /exhibitor to
collect leads."""

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate

from event_hive.utils import calculations as calc
from event_hive.utils import notify
from event_hive.utils.settings import tax_rules

ACTIVE = ("Prospect", "Proposal Sent", "Confirmed")


def validate_package(doc):
	if cint(doc.level) < 1:
		doc.level = 1
	if (
		doc.pass_ticket_type
		and frappe.db.get_value("Hive Ticket Type", doc.pass_ticket_type, "event") != doc.event
	):
		frappe.throw(_("The pass ticket type must belong to the same event."))
	if cint(doc.complimentary_passes) < 0:
		frappe.throw(_("Free passes can't be negative."))


def validate_booth(doc):
	if frappe.db.exists(
		"Hive Booth", {"event": doc.event, "booth_number": doc.booth_number, "name": ("!=", doc.name or "")}
	):
		frappe.throw(_("Booth {0} already exists for this event.").format(doc.booth_number))


def validate_sponsorship(doc):
	package = frappe.get_cached_doc("Hive Sponsorship Package", doc.package)
	if package.event != doc.event:
		frappe.throw(_("Package {0} belongs to another event.").format(package.package_name))
	doc.currency = frappe.get_cached_value("Hive Event", doc.event, "currency")
	if not flt(doc.amount):
		doc.amount = package.price
	if flt(doc.discount_amount) < 0 or flt(doc.discount_amount) > flt(doc.amount):
		frappe.throw(_("The discount must be between zero and the package price."))
	net = calc.money(flt(doc.amount) - flt(doc.discount_amount))
	doc.tax_amount = calc.tax_on(net, tax_rules()[0])
	doc.total = calc.money(net + doc.tax_amount)
	doc.passes_included = cint(package.complimentary_passes)
	if not doc.benefits:
		for row in package.benefits:
			doc.append(
				"benefits",
				{"benefit": row.benefit, "benefit_type": row.benefit_type, "quantity": row.quantity},
			)
	for row in doc.benefits:
		if cint(row.delivered) and not row.delivered_on:
			row.delivered_on = nowdate()
		elif not cint(row.delivered):
			row.delivered_on = None
	if doc.booth:
		booth = frappe.db.get_value("Hive Booth", doc.booth, ["event", "booth_number"], as_dict=True)
		if booth.event != doc.event:
			frappe.throw(_("Booth {0} is at another event.").format(booth.booth_number))
		other = frappe.db.get_value(
			"Hive Sponsorship",
			{"booth": doc.booth, "status": ("!=", "Cancelled"), "name": ("!=", doc.name or "")},
			"sponsor",
		)
		if other:
			frappe.throw(_("Booth {0} is already taken by {1}.").format(booth.booth_number, other))
	if not doc.is_new():
		from event_hive.utils import payments

		paid, refunded = payments.totals("Hive Sponsorship", doc.name)
		doc.update(payments.sponsorship_payment_fields(doc.total, paid, refunded, doc.status == "Cancelled"))
	else:
		doc.update({"paid_amount": 0, "outstanding_amount": doc.total, "payment_status": "Unpaid"})


def after_save(doc):
	refresh_booth(doc.booth)
	before = doc.get_doc_before_save()
	if before and before.booth and before.booth != doc.booth:
		refresh_booth(before.booth)


def refresh_booth(booth: str | None):
	if not booth or not frappe.db.exists("Hive Booth", booth):
		return
	active = frappe.get_all(
		"Hive Sponsorship",
		filters={"booth": booth, "status": ("!=", "Cancelled")},
		fields=["name", "sponsor", "status"],
		order_by="creation asc",
		limit=1,
	)
	if active:
		values = {
			"status": "Taken" if active[0].status == "Confirmed" else "Reserved",
			"sponsorship": active[0].name,
			"sponsor": active[0].sponsor,
		}
	else:
		values = {"status": "Available", "sponsorship": None, "sponsor": None}
	frappe.db.set_value("Hive Booth", booth, values, update_modified=False)


def confirm(doc):
	if doc.status == "Confirmed":
		return doc
	if doc.status == "Cancelled":
		frappe.throw(_("This sponsorship is cancelled."))
	package = frappe.db.sql(
		"select name, package_name, slots, includes_booth from `tabHive Sponsorship Package` where name = %s for update",
		doc.package,
		as_dict=True,
	)[0]
	if cint(package.slots):
		taken = frappe.db.count(
			"Hive Sponsorship", {"package": doc.package, "status": "Confirmed", "name": ("!=", doc.name)}
		)
		if taken >= cint(package.slots):
			frappe.throw(
				_("All {0} {1} slots are taken.").format(package.slots, package.package_name),
				title=_("Package Full"),
			)
	if cint(package.includes_booth) and not doc.booth:
		frappe.msgprint(
			_("This package includes a booth: assign one when you can."), indicator="orange", alert=True
		)
	doc.status = "Confirmed"
	doc.confirmed_on = nowdate()
	doc.flags.ignore_permissions = True
	doc.save()
	issue_passes(doc)
	from event_hive.utils import emails, stats

	stats.refresh_sponsor(doc.sponsor)
	stats.refresh_event(doc.event)
	emails.sponsorship_confirmed(doc)
	notify.notify(
		notify.users_with_role("Hive Finance"),
		_("{0} confirmed a {1} sponsorship: invoice {2}").format(doc.sponsor, package.package_name, doc.name),
		doctype="Hive Sponsorship",
		name=doc.name,
	)
	return doc


def passes_issued(sponsorship: str) -> int:
	return frappe.db.count("Hive Ticket", {"sponsorship": sponsorship, "status": "Valid"})


def issue_passes(doc):
	"""The package's free passes as complimentary tickets in one booking for the sponsor's contact person,
	who passes each one on to a colleague from the booking page (which gives it their name and email)."""
	from event_hive.utils import registrations

	missing = cint(doc.passes_included) - passes_issued(doc.name)
	if missing <= 0:
		return None
	if (
		frappe.utils.get_datetime(frappe.get_cached_value("Hive Event", doc.event, "ends_on"))
		< frappe.utils.now_datetime()
	):
		return None  # the event is over
	ticket_type = frappe.get_cached_value("Hive Sponsorship Package", doc.package, "pass_ticket_type")
	if not ticket_type:
		frappe.msgprint(_("Set the package's pass ticket type to issue its free passes."), indicator="orange")
		return None
	contact_email = doc.contact_email or frappe.get_cached_value("Hive Sponsor", doc.sponsor, "contact_email")
	if not contact_email:
		frappe.msgprint(_("Add the sponsor's contact email to issue the free passes."), indicator="orange")
		return None
	booking = frappe.get_doc(
		{
			"doctype": "Hive Registration",
			"event": doc.event,
			"source": "Sponsor Pass",
			"buyer_name": doc.contact_name or doc.sponsor,
			"buyer_email": contact_email,
			"company": doc.sponsor,
			"notes": _("Free passes of sponsorship {0}").format(doc.name),
			"lines": [
				{
					"ticket_type": ticket_type,
					"attendee_name": _("{0} guest {1}").format(doc.sponsor, i + 1),
					"company": doc.sponsor,
				}
				for i in range(missing)
			],
		}
	)
	booking.flags.ignore_permissions = True
	booking.flags.sponsorship = doc.name
	booking.insert()
	registrations.place(booking, "Desk")
	frappe.db.set_value(
		"Hive Sponsorship", doc.name, "passes_issued", passes_issued(doc.name), update_modified=False
	)
	return booking.name


def cancel(doc, reason: str | None = None):
	from event_hive.utils import registrations, stats

	if doc.status == "Cancelled":
		return doc
	doc.status = "Cancelled"
	if reason:
		doc.notes = ((doc.notes or "") + "\n" + _("Cancelled: {0}").format(reason)).strip()
	doc.flags.ignore_permissions = True
	doc.save()
	bookings = set(
		frappe.get_all(
			"Hive Ticket", filters={"sponsorship": doc.name, "status": "Valid"}, pluck="registration"
		)
	)
	for name in bookings:
		booking = frappe.get_doc("Hive Registration", name)
		if booking.status not in ("Cancelled", "Expired"):
			registrations.cancel_booking(
				booking, _("Sponsorship {0} was cancelled").format(doc.name), refund="None"
			)
	frappe.db.set_value("Hive Sponsorship", doc.name, "passes_issued", 0, update_modified=False)
	refresh_booth(doc.booth)
	stats.refresh_sponsor(doc.sponsor)
	stats.refresh_event(doc.event)
	return doc


def sponsor_wall(event: str) -> list:
	"""Confirmed sponsors for the event page, grouped by tier (top tier first)."""
	rows = frappe.db.sql(
		"""select sp.sponsor, s.logo, s.website, s.description, p.package_name, p.level, p.logo_size
		from `tabHive Sponsorship` sp
		inner join `tabHive Sponsor` s on s.name = sp.sponsor
		inner join `tabHive Sponsorship Package` p on p.name = sp.package
		where sp.event = %s and sp.status = 'Confirmed' and sp.logo_on_website = 1
		order by p.level asc, sp.confirmed_on asc, sp.sponsor asc""",
		event,
		as_dict=True,
	)
	tiers: dict = {}
	for row in rows:
		tier = tiers.setdefault(
			row.package_name, {"package": row.package_name, "logo_size": row.logo_size, "sponsors": []}
		)
		tier["sponsors"].append(row)
	return list(tiers.values())


def packages_left(event: str) -> list:
	rows = frappe.get_all(
		"Hive Sponsorship Package",
		filters={"event": event, "is_active": 1},
		fields=["name", "package_name", "level", "price", "slots", "complimentary_passes", "includes_booth"],
		order_by="level asc",
	)
	for row in rows:
		taken = frappe.db.count("Hive Sponsorship", {"package": row.name, "status": "Confirmed"})
		row.taken = taken
		row.left = calc.remaining(row.slots, taken, 0)
	return rows


# ---------------------------------------------------------------- exhibitor leads


def sponsors_of_user(user: str | None = None) -> list[str]:
	user = user or frappe.session.user
	if user == "Guest":
		return []
	return frappe.get_all(
		"Hive Sponsor User",
		filters={"user": user, "parenttype": "Hive Sponsor"},
		pluck="parent",
		distinct=True,
	)


def exhibitor_events(user: str | None = None) -> list:
	"""(sponsor, event) pairs the user can collect leads for: confirmed sponsorships of their sponsors."""
	sponsors = sponsors_of_user(user)
	if not sponsors:
		return []
	return frappe.db.sql(
		"""select sp.sponsor, sp.event, e.event_name, e.starts_on, e.ends_on, e.status
		from `tabHive Sponsorship` sp inner join `tabHive Event` e on e.name = sp.event
		where sp.sponsor in %(sponsors)s and sp.status = 'Confirmed' and e.status != 'Cancelled'
		order by e.starts_on desc""",
		{"sponsors": sponsors},
		as_dict=True,
	)


def _require_exhibitor(sponsor: str, event: str):
	if not any(r.sponsor == sponsor and r.event == event for r in exhibitor_events()):
		frappe.throw(
			_("You are not booth staff of {0} at this event.").format(sponsor), frappe.PermissionError
		)


def capture_lead(sponsor: str, event: str, code: str, rating: str = "Warm", notes: str | None = None) -> dict:
	from event_hive.utils.checkin import find_ticket

	_require_exhibitor(sponsor, event)
	name, why = find_ticket(code)
	if not name:
		frappe.throw(_("That is not a valid badge code.") if why == "typo" else _("No ticket has this code."))
	ticket = frappe.db.get_value(
		"Hive Ticket",
		name,
		["name", "event", "status", "attendee_name", "attendee_email", "company", "job_title"],
		as_dict=True,
	)
	if ticket.event != event or ticket.status != "Valid":
		frappe.throw(_("This badge is not valid for this event."))
	rating = rating if rating in ("Hot", "Warm", "Cold") else "Warm"
	existing = frappe.db.get_value("Hive Lead", {"sponsor": sponsor, "ticket": ticket.name}, "name")
	if existing:
		lead = frappe.get_doc("Hive Lead", existing)
		lead.rating = rating
		if notes:
			lead.notes = notes
		lead.flags.ignore_permissions = True
		lead.save()
		return {
			"name": lead.name,
			"attendee_name": lead.attendee_name,
			"company": lead.company,
			"again": True,
		}
	lead = frappe.get_doc(
		{
			"doctype": "Hive Lead",
			"event": event,
			"sponsor": sponsor,
			"ticket": ticket.name,
			"attendee_name": ticket.attendee_name,
			"attendee_email": ticket.attendee_email,
			"company": ticket.company,
			"job_title": ticket.job_title,
			"rating": rating,
			"notes": notes,
			"scanned_by": frappe.session.user,
			"scanned_on": frappe.utils.now_datetime(),
		}
	)
	lead.insert(ignore_permissions=True)
	return {"name": lead.name, "attendee_name": lead.attendee_name, "company": lead.company, "again": False}


def update_lead(lead: str, rating: str | None = None, notes: str | None = None, follow_up=None) -> dict:
	doc = frappe.get_doc("Hive Lead", lead)
	_require_exhibitor(doc.sponsor, doc.event)
	if rating in ("Hot", "Warm", "Cold"):
		doc.rating = rating
	if notes is not None:
		doc.notes = notes
	if follow_up is not None:
		doc.follow_up = cint(follow_up)
	doc.flags.ignore_permissions = True
	doc.save()
	return {"name": doc.name}


def leads_of(sponsor: str, event: str) -> list:
	_require_exhibitor(sponsor, event)
	return frappe.get_all(
		"Hive Lead",
		filters={"sponsor": sponsor, "event": event},
		fields=[
			"name",
			"attendee_name",
			"attendee_email",
			"company",
			"job_title",
			"rating",
			"notes",
			"follow_up",
			"scanned_on",
			"scanned_by",
		],
		order_by="scanned_on desc",
	)
