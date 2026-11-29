// Shared desk helpers for EventHive (loaded on every desk page through app_include_js): status colours,
// formatting, and the dialogs used by the forms and the Event Hub / Check-in pages (take a payment, cancel a
// booking, pass a ticket on, review a talk proposal), plus desk pop-ups for EventHive notifications.
frappe.provide("hive");

hive.STATUS_COLORS = {
	Draft: "gray",
	Published: "green",
	"Sales Closed": "orange",
	Live: "blue",
	Completed: "gray",
	Cancelled: "red",
	"Pending Approval": "purple",
	"Pending Payment": "orange",
	Confirmed: "green",
	Expired: "gray",
	"Not Required": "gray",
	Unpaid: "orange",
	"Partly Paid": "yellow",
	Paid: "green",
	"Partly Refunded": "yellow",
	Refunded: "gray",
	Valid: "green",
	Scheduled: "blue",
	Submitted: "blue",
	"Under Review": "orange",
	Accepted: "green",
	Waitlisted: "yellow",
	Rejected: "red",
	Withdrawn: "gray",
	Prospect: "gray",
	"Proposal Sent": "blue",
	Waiting: "orange",
	Offered: "blue",
	Booked: "green",
	Attended: "green",
	"No Show": "red",
	Admitted: "green",
	"Re-entry": "blue",
	Available: "green",
	Reserved: "orange",
	Taken: "gray",
	Hot: "red",
	Warm: "orange",
	Cold: "blue",
	Sent: "green",
	Receive: "green",
	Refund: "red",
};

hive.indicator = (status, field = "status") => [__(status), hive.STATUS_COLORS[status] || "gray", `${field},=,${status}`];
hive.pill = (text, color) =>
	`<span class="indicator-pill ${color || hive.STATUS_COLORS[text] || "gray"}">${hive.escape(__(text || ""))}</span>`;
hive.escape = (value) => frappe.utils.escape_html(value == null ? "" : String(value));
hive.money = (value, currency) => format_currency(value || 0, currency);
hive.date = (value) => (value ? frappe.datetime.str_to_user(value) : "");
hive.can = (...roles) => frappe.user.has_role(["System Manager", "Hive Manager", ...roles]);
hive.minutes = (m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
hive.copy = (text, label) => {
	frappe.utils.copy_to_clipboard(text);
	frappe.show_alert({ message: label || __("Copied"), indicator: "green" });
};

// ---------------------------------------------------------------- payments
hive.payment_dialog = function ({ doctype, name, amount, currency, after }) {
	frappe.db.get_list("Hive Payment Mode", { filters: { is_active: 1 }, fields: ["name", "requires_reference"], order_by: "sort_order asc" }).then((modes) => {
		const needs_ref = {};
		modes.forEach((m) => (needs_ref[m.name] = m.requires_reference));
		const d = new frappe.ui.Dialog({
			title: __("Take a Payment"),
			fields: [
				{ fieldname: "amount", fieldtype: "Currency", label: __("Amount"), options: currency, default: amount, reqd: 1 },
				{ fieldname: "payment_mode", fieldtype: "Select", label: __("Payment Mode"), options: modes.map((m) => m.name), default: modes.length ? modes[0].name : "", reqd: 1 },
				{ fieldname: "reference", fieldtype: "Data", label: __("Reference"), description: __("Card slip, bank reference or transaction number.") },
			],
			primary_action_label: __("Record Payment"),
			primary_action: (v) => {
				if (needs_ref[v.payment_mode] && !v.reference) {
					frappe.msgprint(__("Enter the reference for {0} payments.", [v.payment_mode]));
					return;
				}
				frappe
					.xcall("event_hive.api.take_payment", { target_doctype: doctype, target: name, amount: flt(v.amount), payment_mode: v.payment_mode, reference: v.reference || null })
					.then((payment) => {
						d.hide();
						frappe.show_alert({ message: __("Payment {0} recorded", [payment]), indicator: "green" });
						after && after(payment);
					});
			},
		});
		d.show();
	});
};

// ---------------------------------------------------------------- bookings
hive.cancel_booking_dialog = function (registration, after) {
	frappe.xcall("event_hive.api.refund_preview", { registration }).then((preview) => {
		const d = new frappe.ui.Dialog({
			title: __("Cancel Booking {0}", [registration]),
			fields: [
				{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
				{
					fieldname: "refund",
					fieldtype: "Select",
					label: __("Refund"),
					options: [
						{ value: "Policy", label: __("Refund policy: {0}% = {1}", [flt(preview.percent), format_currency(preview.amount)]) },
						{ value: "Full", label: __("Everything paid: {0}", [format_currency(preview.paid)]) },
						{ value: "None", label: __("No refund") },
					],
					default: "Policy",
					description: __("The refund is left as a draft payment for the finance team to complete."),
				},
			],
			primary_action_label: __("Cancel Booking"),
			primary_action: (v) => {
				frappe.xcall("event_hive.api.cancel_booking", { registration, reason: v.reason, refund: v.refund }).then(() => {
					d.hide();
					after && after();
				});
			},
		});
		d.show();
	});
};

// ---------------------------------------------------------------- tickets
hive.transfer_dialog = function (ticket, after) {
	const d = new frappe.ui.Dialog({
		title: __("Pass the Ticket On"),
		fields: [
			{ fieldname: "full_name", fieldtype: "Data", label: __("New Attendee"), reqd: 1 },
			{ fieldname: "email", fieldtype: "Data", options: "Email", label: __("Email"), reqd: 1 },
			{ fieldname: "col", fieldtype: "Column Break" },
			{ fieldname: "company", fieldtype: "Data", label: __("Company") },
			{ fieldname: "job_title", fieldtype: "Data", label: __("Job Title") },
			{ fieldname: "sb", fieldtype: "Section Break" },
			{ fieldname: "note", fieldtype: "HTML", options: `<div class="text-muted small">${__("The ticket gets a new code and QR code: the old printout stops working at the door.")}</div>` },
		],
		primary_action_label: __("Pass On"),
		primary_action: (v) => {
			frappe.xcall("event_hive.api.transfer_ticket", { ticket, ...v }).then((code) => {
				d.hide();
				frappe.show_alert({ message: __("New ticket code: {0}", [code]), indicator: "green" });
				after && after();
			});
		},
	});
	d.show();
};

hive.print_badge = function (ticket) {
	const url = frappe.urllib.get_full_url(
		`/printview?doctype=${encodeURIComponent("Hive Ticket")}&name=${encodeURIComponent(ticket)}&format=${encodeURIComponent("EventHive Badge")}&no_letterhead=1&trigger_print=1`
	);
	window.open(url, "_blank");
	frappe.xcall("event_hive.api.badge_printed", { ticket });
};

// ---------------------------------------------------------------- talk proposals
hive.review_dialog = function (proposal, after) {
	frappe.xcall("event_hive.api.my_review", { proposal }).then((mine) => {
		mine = mine || {};
		const d = new frappe.ui.Dialog({
			title: __("Review"),
			fields: [
				{ fieldname: "score", fieldtype: "Select", label: __("Score"), options: ["", "1", "2", "3", "4", "5"], default: mine.score ? String(mine.score) : "", reqd: 1, description: __("1 = poor, 5 = excellent") },
				{ fieldname: "recommendation", fieldtype: "Select", label: __("Recommendation"), options: ["", "Strong Accept", "Accept", "Neutral", "Reject", "Strong Reject"], default: mine.recommendation || "", reqd: 1 },
				{ fieldname: "comments", fieldtype: "Small Text", label: __("Comments for the Programme Team"), default: mine.comments || "" },
			],
			primary_action_label: mine.score ? __("Update Review") : __("Save Review"),
			primary_action: (v) => {
				frappe.xcall("event_hive.api.review_proposal", { proposal, score: cint(v.score), recommendation: v.recommendation, comments: v.comments || null }).then(() => {
					d.hide();
					frappe.show_alert({ message: __("Thank you for your review"), indicator: "green" });
					after && after();
				});
			},
		});
		d.show();
	});
};

// ---------------------------------------------------------------- notifications
$(document).on("app_ready", () => {
	frappe.realtime.on("hive_alert", (data) => {
		frappe.show_alert({ message: hive.escape(data.subject), indicator: "blue" }, 8);
	});
});
