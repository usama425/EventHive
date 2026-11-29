frappe.ui.form.on("Hive Session Booking", {
	setup(frm) {
		frm.set_query("session", () => ({ filters: { requires_booking: 1, status: "Scheduled" } }));
		frm.set_query("ticket", () => ({ filters: { event: frm.doc.event || "", status: "Valid" } }));
	},
});
