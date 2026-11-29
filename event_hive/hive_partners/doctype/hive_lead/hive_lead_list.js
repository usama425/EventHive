frappe.listview_settings["Hive Lead"] = {
	add_fields: ["rating"],
	get_indicator: (doc) => hive.indicator(doc.rating, "rating"),
};
