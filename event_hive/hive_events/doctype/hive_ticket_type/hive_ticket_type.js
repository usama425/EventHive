frappe.ui.form.on("Hive Ticket Type", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Tickets"), () => frappe.set_route("List", "Hive Ticket", { ticket_type: frm.doc.name }));
		const left = frm.doc.quantity ? Math.max(0, frm.doc.quantity - frm.doc.sold - frm.doc.held) : null;
		frm.dashboard.set_headline(
			`${__("{0} sold", [frm.doc.sold])} · ${__("{0} held", [frm.doc.held])}` + (left == null ? "" : ` · ${__("{0} left", [left])}`)
		);
	},
	ticket_class(frm) {
		if (frm.doc.ticket_class !== "Paid") frm.set_value("price", 0);
		if (frm.doc.ticket_class === "Complimentary") frm.set_value("visibility", "Organisers Only");
	},
});
