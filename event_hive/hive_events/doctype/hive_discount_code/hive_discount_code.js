frappe.ui.form.on("Hive Discount Code", {
	setup(frm) {
		frm.set_query("ticket_type", "ticket_types", () => (frm.doc.event ? { filters: { event: frm.doc.event } } : {}));
	},
	code(frm) {
		if (frm.doc.code) frm.set_value("code", frm.doc.code.toUpperCase().replace(/\s+/g, ""));
	},
});
