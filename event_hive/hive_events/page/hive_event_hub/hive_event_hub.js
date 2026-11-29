// Event Hub: one event at a glance. Tickets sold against capacity, money in, sales over the last 30 days
// with a sell-out forecast, ticket types, check-ins by hour, sponsors and what needs attention. It refreshes
// itself when a booking is confirmed or someone is checked in.
frappe.pages["hive-event-hub"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Event Hub"), single_column: true });
	wrapper.hub = new hive.EventHub(page);
};

frappe.pages["hive-event-hub"].on_page_show = function (wrapper) {
	if (!wrapper.hub) return;
	if (frappe.route_options && frappe.route_options.event) {
		wrapper.hub.event_field.set_value(frappe.route_options.event);
		frappe.route_options = null;
		return;
	}
	wrapper.hub.load();
};

hive.EventHub = class EventHub {
	constructor(page) {
		this.page = page;
		this.make();
		const refresh = (data) => data && data.event === this.event && frappe.get_route()[0] === "hive-event-hub" && this.refresh_soon();
		frappe.realtime.on("hive_sale", refresh);
		frappe.realtime.on("hive_check_in", refresh);
	}

	make() {
		this.event_field = this.page.add_field({
			fieldtype: "Link",
			fieldname: "event",
			options: "Hive Event",
			label: __("Event"),
			default: localStorage.getItem("hive_hub_event") || "",
			change: () => {
				this.event = this.event_field.get_value();
				localStorage.setItem("hive_hub_event", this.event || "");
				this.load();
			},
		});
		this.event = this.event_field.get_value();
		this.page.set_primary_action(__("Refresh"), () => this.load());
		const go = (route) => {
			if (!this.event) return;
			frappe.route_options = { event: this.event };
			frappe.set_route(route);
		};
		this.page.add_inner_button(__("Check-in"), () => go("hive-check-in"));
		this.page.add_inner_button(__("Agenda Builder"), () => go("hive-agenda-builder"));
		this.page.add_inner_button(__("Open Event"), () => this.event && frappe.set_route("Form", "Hive Event", this.event));
		this.$body = $(`<div class="hive-hub"></div>`).appendTo(this.page.body);
		this.$body.on("click", "[data-route]", (e) => {
			const route = $(e.currentTarget).data("route");
			if (route[0] === "List") frappe.set_route("List", route[1], route[2] || {});
			else {
				frappe.route_options = route[1] || null;
				frappe.set_route(route[0]);
			}
		});
	}

	refresh_soon() {
		clearTimeout(this.timer);
		this.timer = setTimeout(() => this.load(), 1500);
	}

	load() {
		if (!this.event) {
			this.$body.html(`<div class="hive-empty">${__("Choose an event above.")}</div>`);
			return;
		}
		frappe.xcall("event_hive.api.hub", { event: this.event }).then((data) => this.render(data));
	}

	render(data) {
		const ev = data.event;
		const k = data.kpis;
		const cur = ev.currency;
		this.page.set_title(`${__("Event Hub")} · ${ev.title}`);
		const fill = k.capacity ? Math.min(100, Math.round((100 * k.sold) / k.capacity)) : null;
		const countdown = ev.started ? __("Under way or over") : ev.days_to_go === 0 ? __("Today") : __("{0} days to go", [ev.days_to_go]);
		const sellout = k.sellout_days != null && k.left ? __("At this pace sold out in about {0} days", [k.sellout_days]) : "";
		const kpi = (value, label, note) =>
			`<div class="hive-kpi"><div class="hive-kpi__value">${value}</div><div class="hive-kpi__label">${label}</div>${note ? `<div class="hive-kpi__note">${note}</div>` : ""}</div>`;
		const alerts = data.alerts.length
			? data.alerts.map((a) => `<li><a data-route='${hive.escape(JSON.stringify(a.route))}'>${hive.escape(a.text)}</a></li>`).join("")
			: `<li class="text-muted">${__("Nothing needs your attention.")}</li>`;
		const types = data.types
			.map((t) => {
				const pct = t.quantity ? Math.min(100, Math.round((100 * t.sold) / t.quantity)) : null;
				return `<tr>
					<td>${hive.escape(t.ticket_name)} ${t.state ? `<span class="text-muted small">· ${hive.escape(__(t.state.replace("_", " ")))}</span>` : ""}</td>
					<td class="text-right">${t.sold}${t.quantity ? ` / ${t.quantity}` : ""}</td>
					<td class="text-right">${t.held || ""}</td>
					<td>${pct == null ? "" : `<div class="hive-bar"><div class="hive-bar__fill" style="width:${pct}%"></div></div>`}</td>
					<td class="text-right">${hive.money(t.revenue, cur)}</td>
				</tr>`;
			})
			.join("");
		const recent = data.recent
			.map(
				(r) => `<tr>
					<td><a href="/desk/hive-registration/${encodeURIComponent(r.name)}">${hive.escape(r.buyer_name)}</a><div class="text-muted small">${hive.escape(r.company || "")} · ${hive.escape(__(r.source))}</div></td>
					<td class="text-right">${r.total_tickets}</td>
					<td class="text-right">${hive.money(r.grand_total, cur)}</td>
					<td>${hive.pill(r.status)}</td>
				</tr>`
			)
			.join("");
		const packages = data.packages
			.map(
				(p) => `<tr><td>${hive.escape(p.package_name)}</td><td class="text-right">${p.taken}${p.slots ? ` / ${p.slots}` : ""}</td><td class="text-right">${hive.money(p.price, cur)}</td></tr>`
			)
			.join("");
		this.$body.html(`
			<div class="hive-hub__head">
				<div><div class="hive-hub__title">${hive.escape(ev.title)}</div>
				<div class="text-muted">${hive.escape(ev.when)} · ${hive.escape(ev.venue || __(ev.format))} · ${countdown}</div></div>
				<div>${hive.pill(ev.status)} ${ev.published && ev.route ? `<a class="btn btn-xs btn-default" href="/${ev.route}" target="_blank">${__("Event Page")}</a>` : ""}</div>
			</div>
			<div class="hive-kpis">
				${kpi(k.capacity ? `${k.sold} / ${k.capacity}` : k.sold, __("Tickets sold"), fill != null ? `<div class="hive-bar"><div class="hive-bar__fill" style="width:${fill}%"></div></div>` : sellout)}
				${kpi(hive.money(k.ticket_money, cur), __("Ticket money in"), k.awaiting_count ? __("{0} awaited from {1} booking(s)", [hive.money(k.awaiting_payment, cur), k.awaiting_count]) : "")}
				${kpi(hive.money(k.sponsorship_total, cur), __("Sponsorship"), k.sponsorship_outstanding ? __("{0} still to come in", [hive.money(k.sponsorship_outstanding, cur)]) : __("{0} sponsor(s)", [k.sponsors]))}
				${kpi(k.checked_in, __("Checked in"), k.sold ? __("{0}% of tickets", [Math.round((100 * k.checked_in) / k.sold)]) : "")}
				${kpi(k.waitlist, __("On the waitlist"))}
				${kpi(k.sessions, __("Sessions on the agenda"), k.rating ? __("Rated {0} / 5 · NPS {1}", [flt(k.rating, 1), flt(k.nps, 0)]) : "")}
			</div>
			${sellout && fill != null ? `<div class="hive-hub__forecast">${sellout}</div>` : ""}
			<div class="hive-hub__grid">
				<div class="hive-card hive-card--wide"><div class="hive-card__title">${__("Sales, last 30 days")}</div><div class="hive-hub__sales"></div></div>
				<div class="hive-card"><div class="hive-card__title">${__("Needs attention")}</div><ul class="hive-alerts">${alerts}</ul></div>
				<div class="hive-card hive-card--wide"><div class="hive-card__title">${__("Ticket types")}</div>
					<table class="table table-sm"><thead><tr><th>${__("Ticket")}</th><th class="text-right">${__("Sold")}</th><th class="text-right">${__("Held")}</th><th></th><th class="text-right">${__("Revenue")}</th></tr></thead>
					<tbody>${types || `<tr><td colspan="5" class="text-muted">${__("No ticket types yet.")}</td></tr>`}</tbody></table></div>
				<div class="hive-card"><div class="hive-card__title">${__("Sponsorship packages")}</div>
					<table class="table table-sm"><tbody>${packages || `<tr><td class="text-muted">${__("No packages yet.")}</td></tr>`}</tbody></table></div>
				<div class="hive-card hive-card--wide"><div class="hive-card__title">${__("Latest bookings")}</div>
					<table class="table table-sm"><tbody>${recent || `<tr><td class="text-muted">${__("No bookings yet.")}</td></tr>`}</tbody></table></div>
				<div class="hive-card"><div class="hive-card__title">${__("Check-ins by hour")}</div><div class="hive-hub__checkins"></div></div>
			</div>`);
		new frappe.Chart(this.$body.find(".hive-hub__sales")[0], {
			type: "axis-mixed",
			height: 220,
			data: {
				labels: data.sales.labels,
				datasets: [
					{ name: __("Tickets"), type: "bar", values: data.sales.tickets },
					{ name: __("Money in"), type: "line", values: data.sales.money },
				],
			},
			colors: ["#4f46e5", "#16a34a"],
			axisOptions: { xIsSeries: 1, xAxisMode: "tick" },
			barOptions: { spaceRatio: 0.3 },
		});
		const $checkins = this.$body.find(".hive-hub__checkins");
		if (data.checkins.length) {
			new frappe.Chart($checkins[0], {
				type: "bar",
				height: 200,
				data: { labels: data.checkins.map((c) => c.hour.slice(5)), datasets: [{ name: __("Admitted"), values: data.checkins.map((c) => c.admitted) }] },
				colors: ["#0891b2"],
			});
		} else {
			$checkins.html(`<div class="text-muted">${__("No one has been checked in yet.")}</div>`);
		}
	}
};
