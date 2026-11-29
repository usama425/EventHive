"""Data for the Event Hub page: one event's sales, money, attendance, programme and sponsors at a glance."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, getdate, now_datetime, nowdate

from event_hive.utils import agenda, inventory, sponsors
from event_hive.utils import calculations as calc
from event_hive.utils.jinja import hive_when
from event_hive.utils.permissions import require_event_access


def hub(event: str) -> dict:
	require_event_access(event)
	ev = frappe.get_doc("Hive Event", event)
	current = inventory.stock(event)
	today = getdate(nowdate())

	# ticket types: sold, held, left and the revenue they brought in
	revenue_by_type = dict(
		frappe.db.sql(
			"""select l.ticket_type, sum(l.amount) from `tabHive Registration Line` l
			inner join `tabHive Registration` r on r.name = l.parent and l.parenttype = 'Hive Registration'
			where r.event = %s and r.status = 'Confirmed' group by l.ticket_type""",
			event,
		)
	)
	types = [
		{
			"name": t.name,
			"ticket_name": t.ticket_name,
			"ticket_class": t.ticket_class,
			"quantity": cint(t.quantity),
			"sold": t.sold,
			"held": t.held,
			"left": t.left,
			"revenue": flt(revenue_by_type.get(t.name)),
			"state": inventory.sale_state(t, channel="Desk"),
		}
		for t in current.types
	]

	# sales per day for the last 30 days (tickets issued, money in less refunds)
	start = add_days(today, -29)
	tickets_by_day = dict(
		frappe.db.sql(
			"""select date(creation), count(*) from `tabHive Ticket`
			where event = %s and creation >= %s group by date(creation)""",
			(event, start),
		)
	)
	money_by_day = dict(
		frappe.db.sql(
			"""select payment_date, sum(case when payment_type = 'Refund' then -amount else amount end)
			from `tabHive Payment` where event = %s and docstatus = 1 and payment_date >= %s
			group by payment_date""",
			(event, start),
		)
	)
	days = [add_days(start, i) for i in range(30)]
	daily_tickets = [cint(tickets_by_day.get(getdate(d))) for d in days]
	sales = {
		"labels": [getdate(d).strftime("%d %b") for d in days],
		"tickets": daily_tickets,
		"money": [calc.money(money_by_day.get(getdate(d))) for d in days],
	}

	# check-ins by hour on the event's days
	checkins = frappe.db.sql(
		"""select date_format(scanned_at, '%%Y-%%m-%%d %%H:00') as hour, count(*) as admitted
		from `tabHive Check In` where event = %s and result = 'Admitted' and ifnull(session, '') = ''
		group by hour order by hour""",
		event,
		as_dict=True,
	)

	money = frappe.db.sql(
		"""select
			sum(case when payment_type = 'Receive' and docstatus = 1 then amount else 0 end) as received,
			sum(case when payment_type = 'Refund' and docstatus = 1 then amount else 0 end) as refunded,
			sum(case when payment_type = 'Refund' and docstatus = 0 then amount else 0 end) as refunds_waiting
		from `tabHive Payment` where event = %s and against_doctype = 'Hive Registration'""",
		event,
		as_dict=True,
	)[0]
	pending = frappe.db.sql(
		"""select status, count(*) as count, sum(outstanding_amount) as amount from `tabHive Registration`
		where event = %s and status in ('Pending Payment', 'Pending Approval') group by status""",
		event,
		as_dict=True,
	)
	pending = {row.status: row for row in pending}
	sponsorship = frappe.db.sql(
		"""select count(*) as count, sum(total) as total, sum(outstanding_amount) as outstanding
		from `tabHive Sponsorship` where event = %s and status = 'Confirmed'""",
		event,
		as_dict=True,
	)[0]
	sessions = frappe.db.sql(
		"""select status, count(*) as count from `tabHive Session` where event = %s group by status""",
		event,
		as_dict=True,
	)
	sessions = {row.status: row.count for row in sessions}
	recent = frappe.get_all(
		"Hive Registration",
		filters={"event": event, "status": ("!=", "Draft")},
		fields=[
			"name",
			"buyer_name",
			"company",
			"total_tickets",
			"grand_total",
			"status",
			"booked_on",
			"source",
		],
		order_by="booked_on desc",
		limit=8,
	)
	alerts = []
	if pending.get("Pending Approval"):
		alerts.append(
			{
				"text": _("{0} booking(s) waiting for approval").format(pending["Pending Approval"].count),
				"route": ["List", "Hive Registration", {"event": event, "status": "Pending Approval"}],
			}
		)
	if flt(money.refunds_waiting):
		alerts.append(
			{
				"text": _("Refunds waiting to be paid: {0}").format(
					frappe.format(money.refunds_waiting, {"fieldtype": "Currency", "options": ev.currency})
				),
				"route": ["List", "Hive Payment", {"event": event, "payment_type": "Refund", "docstatus": 0}],
			}
		)
	clashes = agenda.clashes(event)
	if clashes:
		alerts.append(
			{
				"text": _("{0} clash(es) on the agenda").format(len(clashes)),
				"route": ["hive-agenda-builder", {"event": event}],
			}
		)
	unscheduled = sessions.get("Draft", 0)
	if unscheduled:
		alerts.append(
			{
				"text": _("{0} session(s) not on the agenda yet").format(unscheduled),
				"route": ["hive-agenda-builder", {"event": event}],
			}
		)
	to_review = frappe.db.count(
		"Hive Talk Proposal", {"event": event, "status": ("in", ("Submitted", "Under Review"))}
	)
	if to_review:
		alerts.append(
			{
				"text": _("{0} talk proposal(s) to review").format(to_review),
				"route": [
					"List",
					"Hive Talk Proposal",
					{"event": event, "status": ["in", ["Submitted", "Under Review"]]},
				],
			}
		)
	waiting = frappe.db.count("Hive Waitlist Entry", {"event": event, "status": "Waiting"})

	return {
		"event": {
			"name": ev.name,
			"title": ev.event_name,
			"status": ev.status,
			"when": hive_when(ev.starts_on, ev.ends_on),
			"venue": ev.venue,
			"format": ev.event_format,
			"published": cint(ev.published),
			"route": ev.route,
			"currency": ev.currency,
			"days_to_go": (getdate(ev.starts_on) - today).days,
			"started": get_datetime(ev.starts_on) <= now_datetime(),
		},
		"kpis": {
			"sold": current.sold,
			"held": current.held,
			"capacity": current.capacity,
			"left": current.event_left,
			"checked_in": frappe.db.count(
				"Hive Ticket", {"event": event, "status": "Valid", "checked_in": 1}
			),
			"ticket_money": calc.money(flt(money.received) - flt(money.refunded)),
			"awaiting_payment": flt(pending.get("Pending Payment").amount)
			if pending.get("Pending Payment")
			else 0,
			"awaiting_count": cint(pending.get("Pending Payment").count)
			if pending.get("Pending Payment")
			else 0,
			"sponsorship_total": flt(sponsorship.total),
			"sponsorship_outstanding": flt(sponsorship.outstanding),
			"sponsors": cint(sponsorship.count),
			"waitlist": waiting,
			"sessions": sessions.get("Scheduled", 0),
			"rating": flt(ev.average_rating),
			"nps": flt(ev.nps),
			"sellout_days": calc.project_sellout(daily_tickets, current.event_left),
		},
		"types": types,
		"sales": sales,
		"checkins": checkins,
		"recent": recent,
		"packages": sponsors.packages_left(event),
		"alerts": alerts,
	}
