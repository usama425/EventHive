frappe.ui.form.on("Hive Waitlist Entry", {
	setup(frm) {
		frm.set_query("ticket_type", () => ({ filters: { event: frm.doc.event } }));
	},
	refresh(frm) {
		if (!frm.is_new() && frm.doc.status === "Waiting" && hive.can("Hive Organizer")) {
			frm.add_custom_button(__("Offer Freed Tickets Now"), () =>
				frappe.xcall("event_hive.api.process_waitlist", { event: frm.doc.event }).then((r) => {
					frappe.show_alert({ message: __("{0} offer(s) sent", [r.offered.length]), indicator: "green" });
					frm.reload_doc();
				})
			);
		}
	},
});
