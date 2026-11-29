frappe.listview_settings["Hive Registration"] = {
	add_fields: ["status", "payment_status", "grand_total"],
	get_indicator: (doc) => hive.indicator(doc.status),
};
