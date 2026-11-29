frappe.listview_settings["Hive Check In"] = {
	add_fields: ["result"],
	get_indicator: (doc) => hive.indicator(doc.result, "result"),
};
