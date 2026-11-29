frappe.listview_settings["Hive Payment"] = {
	add_fields: ["payment_type", "docstatus"],
	get_indicator(doc) {
		if (doc.docstatus === 0) return [__("Draft"), "orange", "docstatus,=,0"];
		if (doc.docstatus === 2) return [__("Cancelled"), "red", "docstatus,=,2"];
		return doc.payment_type === "Refund" ? [__("Refunded"), "gray", "payment_type,=,Refund"] : [__("Received"), "green", "payment_type,=,Receive"];
	},
};
