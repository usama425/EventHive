frappe.ui.form.on("Hive Payment", {
	setup(frm) {
		frm.set_query("payment_mode", () => ({ filters: { is_active: 1 } }));
		frm.set_query("against", () =>
			frm.doc.against_doctype === "Hive Registration"
				? { filters: { status: ["in", ["Pending Payment", "Confirmed", "Cancelled"]] } }
				: { filters: { status: ["in", ["Prospect", "Proposal Sent", "Confirmed"]] } }
		);
	},
	against_doctype(frm) {
		frm.set_value("against", null);
	},
});
