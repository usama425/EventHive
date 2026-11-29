frappe.ui.form.on("Hive Sponsorship Package", {
	setup(frm) {
		frm.set_query("pass_ticket_type", () => ({ filters: { event: frm.doc.event, ticket_class: "Complimentary" } }));
	},
});
