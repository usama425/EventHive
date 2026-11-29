# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Bookings, tickets and money in by day, week or month, with the running total of tickets."""

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

from event_hive.utils.permissions import event_condition

# doubled % signs: the query is run with parameters, so a literal % must be written %%
FORMATS = {"Day": "%%Y-%%m-%%d", "Week": "%%x-W%%v", "Month": "%%Y-%%m"}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	filters.from_date = getdate(filters.from_date or add_days(nowdate(), -90))
	filters.to_date = getdate(filters.to_date or nowdate())
	fmt = FORMATS.get(filters.group_by or "Day", FORMATS["Day"])
	event = "and r.event = %(event)s" if filters.event else ""
	sales = frappe.db.sql(
		f"""select date_format(r.booked_on, '{fmt}') as period, count(distinct r.name) as bookings, sum(r.total_tickets) as tickets,
			sum(r.grand_total) as booked_value
		from `tabHive Registration` r
		where r.status = 'Confirmed' and date(r.booked_on) between %(from_date)s and %(to_date)s {event}{event_condition("r.event")}
		group by period""",
		filters,
		as_dict=True,
	)
	pay_event = "and p.event = %(event)s" if filters.event else ""
	money = frappe.db.sql(
		f"""select date_format(p.payment_date, '{fmt}') as period,
			sum(case when p.payment_type = 'Receive' then p.amount else 0 end) as received,
			sum(case when p.payment_type = 'Refund' then p.amount else 0 end) as refunded
		from `tabHive Payment` p
		where p.docstatus = 1 and p.against_doctype = 'Hive Registration' and p.payment_date between %(from_date)s and %(to_date)s
			{pay_event}{event_condition("p.event")}
		group by period""",
		filters,
		as_dict=True,
	)
	rows = {}
	for row in sales:
		rows.setdefault(row.period, frappe._dict(period=row.period)).update(row)
	for row in money:
		rows.setdefault(row.period, frappe._dict(period=row.period)).update(row)
	data, running = [], 0
	for period in sorted(rows):
		row = rows[period]
		running += int(row.get("tickets") or 0)
		data.append(
			{
				"period": period,
				"bookings": int(row.get("bookings") or 0),
				"tickets": int(row.get("tickets") or 0),
				"booked_value": flt(row.get("booked_value")),
				"received": flt(row.get("received")),
				"refunded": flt(row.get("refunded")),
				"net": flt(row.get("received")) - flt(row.get("refunded")),
				"running_tickets": running,
			}
		)
	columns = [
		{"label": _("Period"), "fieldname": "period", "fieldtype": "Data", "width": 120},
		{"label": _("Bookings"), "fieldname": "bookings", "fieldtype": "Int", "width": 90},
		{"label": _("Tickets"), "fieldname": "tickets", "fieldtype": "Int", "width": 90},
		{"label": _("Booked Value"), "fieldname": "booked_value", "fieldtype": "Currency", "width": 130},
		{"label": _("Money In"), "fieldname": "received", "fieldtype": "Currency", "width": 120},
		{"label": _("Refunded"), "fieldname": "refunded", "fieldtype": "Currency", "width": 110},
		{"label": _("Net"), "fieldname": "net", "fieldtype": "Currency", "width": 120},
		{"label": _("Tickets So Far"), "fieldname": "running_tickets", "fieldtype": "Int", "width": 120},
	]
	chart = (
		{
			"data": {
				"labels": [d["period"] for d in data],
				"datasets": [
					{"name": _("Tickets"), "chartType": "bar", "values": [d["tickets"] for d in data]},
					{
						"name": _("Tickets So Far"),
						"chartType": "line",
						"values": [d["running_tickets"] for d in data],
					},
				],
			},
			"type": "axis-mixed",
			"colors": ["#4f46e5", "#16a34a"],
		}
		if data
		else None
	)
	return columns, data, None, chart
