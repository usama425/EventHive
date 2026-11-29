// Hive Sponsorship: confirm the deal (takes a package slot, the booth and issues the free passes), take
// its payments, tick off the benefits.
frappe.ui.form.on("Hive Sponsorship", {
	setup(frm) {
		frm.set_query("package", () => ({ filters: { event: frm.doc.event, is_active: 1 } }));
		frm.set_query("booth", () => ({ filters: { event: frm.doc.event, status: "Available" } }));
	},
	package(frm) {
		if (!frm.doc.package) return;
		frappe.db.get_value("Hive Sponsorship Package", frm.doc.package, "price").then((r) => frm.set_value("amount", (r.message || {}).price));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		const s = frm.doc.status;
		if (["Prospect", "Proposal Sent"].includes(s) && hive.can("Hive Organizer")) {
			frm.add_custom_button(__("Confirm"), () =>
				frappe.xcall("event_hive.api.confirm_sponsorship", { sponsorship: frm.doc.name }).then(() => frm.reload_doc())
			).addClass("btn-primary");
			if (s === "Prospect") {
				frm.add_custom_button(__("Mark Proposal Sent"), () => {
					frm.set_value("status", "Proposal Sent");
					frm.save();
				}, __("Actions"));
			}
		}
		if (s === "Confirmed" && flt(frm.doc.outstanding_amount) > 0) {
			frm.add_custom_button(__("Take Payment"), () =>
				hive.payment_dialog({ doctype: frm.doctype, name: frm.doc.name, amount: frm.doc.outstanding_amount, currency: frm.doc.currency, after: () => frm.reload_doc() })
			);
		}
		if (s === "Confirmed" && cint(frm.doc.passes_issued) < cint(frm.doc.passes_included)) {
			frm.add_custom_button(__("Issue Free Passes"), () =>
				frappe.xcall("event_hive.api.issue_passes", { sponsorship: frm.doc.name }).then(() => frm.reload_doc()), __("Actions"));
		}
		if (s !== "Cancelled" && hive.can("Hive Organizer")) {
			frm.add_custom_button(__("Cancel"), () =>
				frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label: __("Why"), reqd: 1 }, (v) =>
					frappe.xcall("event_hive.api.cancel_sponsorship", { sponsorship: frm.doc.name, reason: v.reason }).then(() => frm.reload_doc()), __("Cancel Sponsorship")), __("Actions"));
		}
		frm.add_custom_button(__("Payments"), () => frappe.set_route("List", "Hive Payment", { against: frm.doc.name }), __("Open"));
		if (frm.doc.passes_issued) {
			frm.add_custom_button(__("Free Passes"), () => frappe.set_route("List", "Hive Ticket", { sponsorship: frm.doc.name }), __("Open"));
		}
		const done = (frm.doc.benefits || []).filter((b) => b.delivered).length;
		if ((frm.doc.benefits || []).length) {
			frm.dashboard.set_headline(__("{0} of {1} benefits delivered", [done, frm.doc.benefits.length]), done === frm.doc.benefits.length ? "green" : "orange");
		}
	},
});
