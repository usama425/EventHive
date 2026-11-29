// Check-in: the door of an event (or of a workshop). A USB / Bluetooth scanner types the ticket code and
// presses Enter, the phone or tablet camera reads the QR code, or staff search by name, email or company.
// The screen turns green or red with the reason and clears itself for the next person. Walk-in tickets can
// be sold right here, badges printed on the spot, and a mistaken check-in taken back. Counters update live
// from every gate.
frappe.pages["hive-check-in"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Check-in"), single_column: true });
	wrapper.desk = new hive.CheckIn(page);
};

frappe.pages["hive-check-in"].on_page_show = function (wrapper) {
	if (!wrapper.desk) return;
	const opts = frappe.route_options || {};
	frappe.route_options = null;
	if (opts.session) wrapper.desk.session = opts.session;
	if (opts.event && opts.event !== wrapper.desk.event) {
		wrapper.desk.event_field.set_value(opts.event);
		return;
	}
	wrapper.desk.load();
	wrapper.desk.focus();
};

hive.CheckIn = class CheckIn {
	constructor(page) {
		this.page = page;
		this.gate = localStorage.getItem("hive_gate") || "";
		this.session = null;
		this.make();
		frappe.realtime.on("hive_check_in", (data) => {
			if (data && data.event === this.event && frappe.get_route()[0] === "hive-check-in") this.refresh_soon();
		});
	}

	make() {
		const page = this.page;
		this.event_field = page.add_field({
			fieldtype: "Link",
			fieldname: "event",
			options: "Hive Event",
			label: __("Event"),
			default: localStorage.getItem("hive_checkin_event") || "",
			change: () => {
				this.event = this.event_field.get_value();
				localStorage.setItem("hive_checkin_event", this.event || "");
				this.session = null;
				this.load();
			},
		});
		this.session_field = page.add_field({
			fieldtype: "Select",
			fieldname: "session",
			label: __("Door"),
			change: () => {
				this.session = this.session_field.get_value() || null;
				this.load_stats();
				this.focus();
			},
		});
		this.gate_field = page.add_field({
			fieldtype: "Data",
			fieldname: "gate",
			label: __("Gate / Device"),
			default: this.gate,
			change: () => {
				this.gate = this.gate_field.get_value() || "";
				localStorage.setItem("hive_gate", this.gate);
			},
		});
		this.event = this.event_field.get_value();
		page.set_primary_action(__("Scan with Camera"), () => this.camera());
		page.add_inner_button(__("Sell a Walk-in Ticket"), () => this.walk_in());
		page.add_inner_button(__("Full Screen"), () => document.documentElement.requestFullscreen && document.documentElement.requestFullscreen());
		page.add_inner_button(__("Event Hub"), () => {
			frappe.route_options = { event: this.event };
			frappe.set_route("hive-event-hub");
		});

		this.$body = $(`
			<div class="hive-door">
				<div class="hive-door__main">
					<input class="form-control input-lg hive-door__input" autocomplete="off"
						placeholder="${__("Scan a ticket, or type a name, email, company or ticket code")}">
					<div class="hive-door__matches"></div>
					<div class="hive-door__result hive-door__result--idle"><div class="hive-door__idle">${__("Ready for the next person")}</div></div>
				</div>
				<div class="hive-door__side">
					<div class="hive-door__count"></div>
					<div class="hive-door__types"></div>
					<div class="hive-door__recent-title">${__("Latest scans")}</div>
					<div class="hive-door__recent"></div>
				</div>
			</div>`).appendTo(page.body);
		this.$input = this.$body.find(".hive-door__input");
		this.$matches = this.$body.find(".hive-door__matches");
		this.$result = this.$body.find(".hive-door__result");
		this.$input.on("keydown", (e) => {
			if (e.key !== "Enter") return;
			e.preventDefault();
			const text = this.$input.val().trim();
			if (!text) return;
			// a scanner types a whole code at once; anything else (a name, a code without digits) is searched,
			// and the search finds ticket codes too
			const looks_like_code = /\d/.test(text) && /^[A-Za-z0-9]{0,6}-?[0-9A-Za-z]{4}-?[0-9A-Za-z]{4}$/.test(text);
			if (looks_like_code || /^TKT-/i.test(text)) this.scan(text);
			else this.search(text);
		});
		this.$input.on(
			"input",
			frappe.utils.debounce(() => {
				const text = this.$input.val().trim();
				if (text.length >= 3 && !/\d{3}/.test(text)) this.search(text);
				else if (!text) this.$matches.empty();
			}, 350)
		);
		this.$matches.on("click", "[data-ticket]", (e) => this.manual($(e.currentTarget).data("ticket")));
		this.$body.on("click", "[data-undo]", (e) => {
			e.stopPropagation();
			const log = $(e.currentTarget).data("undo");
			frappe.confirm(__("Take back this check-in?"), () => frappe.xcall("event_hive.api.checkin_undo", { log }).then(() => this.load_stats()));
		});
		this.$body.on("click", "[data-badge]", (e) => {
			e.stopPropagation();
			hive.print_badge($(e.currentTarget).data("badge"));
		});
		this.$body.on("click", (e) => {
			if (!$(e.target).closest("input, button, a, .hive-door__matches").length) this.focus();
		});
	}

	focus() {
		setTimeout(() => this.$input && this.$input.trigger("focus"), 50);
	}

	refresh_soon() {
		clearTimeout(this.timer);
		this.timer = setTimeout(() => this.load_stats(), 1200);
	}

	need_event() {
		if (this.event) return false;
		frappe.msgprint(__("Choose the event first."));
		return true;
	}

	load() {
		if (!this.event) {
			this.$body.find(".hive-door__count").html(`<div class="text-muted">${__("Choose the event above.")}</div>`);
			return;
		}
		frappe.xcall("event_hive.api.checkin_options", { event: this.event }).then((opts) => {
			this.options = opts;
			const doors = [{ value: "", label: __("Main entrance") }].concat(
				opts.sessions.filter((s) => s.requires_booking).map((s) => ({ value: s.name, label: `${s.title} (${frappe.datetime.str_to_user(s.session_date)} ${s.start_time})` }))
			);
			this.session_field.df.options = doors;
			this.session_field.refresh();
			this.session_field.set_value(this.session || "");
			this.load_stats();
		});
	}

	load_stats() {
		if (!this.event) return;
		frappe.xcall("event_hive.api.checkin_stats", { event: this.event, session: this.session }).then((s) => {
			const pct = s.expected ? Math.round((100 * s.checked_in) / s.expected) : 0;
			const head = s.session
				? `<div class="hive-door__big">${s.session.checked_in} / ${s.session.booked}</div><div class="text-muted">${__("in {0}", [hive.escape(s.session.title)])}</div>`
				: `<div class="hive-door__big">${s.checked_in} / ${s.expected}</div><div class="text-muted">${__("checked in")} · ${__("{0} in the last 15 minutes", [s.last_15_min])}</div>
					<div class="hive-bar"><div class="hive-bar__fill" style="width:${pct}%"></div></div>`;
			this.$body.find(".hive-door__count").html(head);
			this.$body.find(".hive-door__types").html(
				s.session
					? ""
					: s.by_type.map((t) => `<div class="hive-door__type"><span>${hive.escape(t.ticket_type)}</span><span>${cint(t.checked_in)} / ${t.expected}</span></div>`).join("")
			);
			this.$body.find(".hive-door__recent").html(
				s.recent
					.map(
						(r) => `<div class="hive-door__scan">
							${hive.pill(r.result)} <b>${hive.escape(r.attendee_name || __("Unknown code"))}</b>
							<span class="text-muted small">${frappe.datetime.str_to_user(r.scanned_at).split(" ").pop()} ${hive.escape(r.gate || "")}</span>
							${r.result === "Admitted" && r.ticket ? `<a class="small" data-undo="${hive.escape(r.name)}">${__("Undo")}</a>` : ""}
							${r.reason ? `<div class="text-muted small">${hive.escape(r.reason)}</div>` : ""}
						</div>`
					)
					.join("") || `<div class="text-muted small">${__("No scans yet.")}</div>`
			);
		});
	}

	scan(code) {
		if (this.need_event()) return;
		this.$input.val("");
		this.$matches.empty();
		frappe
			.xcall("event_hive.api.checkin_scan", { code, event: this.event, gate: this.gate || null, session: this.session })
			.then((r) => this.show(r))
			.finally(() => this.focus());
	}

	manual(ticket) {
		this.$input.val("");
		this.$matches.empty();
		frappe
			.xcall("event_hive.api.checkin_manual", { ticket, event: this.event, gate: this.gate || null })
			.then((r) => this.show(r))
			.finally(() => this.focus());
	}

	search(txt) {
		if (this.need_event()) return;
		frappe.xcall("event_hive.api.checkin_search", { event: this.event, txt }).then((rows) => {
			this.$matches.html(
				rows.length
					? rows
							.map(
								(t) => `<div class="hive-door__match" data-ticket="${hive.escape(t.name)}">
									<div><b>${hive.escape(t.attendee_name)}</b> <span class="text-muted small">${hive.escape(t.company || "")}</span>
									<div class="text-muted small">${hive.escape(t.ticket_type || "")} · ${hive.escape(t.ticket_code)} · ${hive.escape(t.attendee_email || "")}</div></div>
									${t.status !== "Valid" ? hive.pill(t.status) : t.checked_in ? hive.pill(__("Checked In"), "green") : ""}
								</div>`
							)
							.join("")
					: `<div class="hive-door__nomatch">${__("No ticket matches.")}</div>`
			);
		});
	}

	show(r) {
		const ok = r.result !== "Rejected";
		const t = r.ticket || {};
		const answers = (r.badge_answers || []).map((a) => `<span>${hive.escape(a.label)}: <b>${hive.escape(a.value)}</b></span>`).join(" · ");
		this.$result
			.removeClass("hive-door__result--idle hive-door__result--ok hive-door__result--no hive-door__result--again")
			.addClass(ok ? (r.result === "Re-entry" ? "hive-door__result--again" : "hive-door__result--ok") : "hive-door__result--no")
			.html(`
				<div class="hive-door__verdict">${ok ? (r.result === "Re-entry" ? __("Welcome Back") : __("Welcome")) : __("Not Admitted")}</div>
				${t.attendee_name ? `<div class="hive-door__name">${hive.escape(t.attendee_name)}</div>` : ""}
				${t.company ? `<div class="hive-door__company">${hive.escape(t.company)}</div>` : ""}
				${t.badge_label ? `<div class="hive-door__band" style="background:${t.color}">${hive.escape(t.badge_label)}</div>` : ""}
				<div class="hive-door__message">${hive.escape(r.message || "")}</div>
				${answers ? `<div class="hive-door__answers">${answers}</div>` : ""}
				<div class="hive-door__actions">
					${ok && t.name ? `<button class="btn btn-default btn-sm" data-badge="${hive.escape(t.name)}">${t.badge_printed ? __("Print Badge Again") : __("Print Badge")}</button>` : ""}
					${t.name ? `<a class="btn btn-default btn-sm" href="/desk/hive-ticket/${encodeURIComponent(t.name)}">${__("Open Ticket")}</a>` : ""}
				</div>`);
		if (ok && r.print_badge && t.name) hive.print_badge(t.name);
		this.beep(ok);
		clearTimeout(this.reset_timer);
		this.reset_timer = setTimeout(() => this.idle(), ok ? 5000 : 10000);
		this.load_stats();
	}

	idle() {
		this.$result
			.removeClass("hive-door__result--ok hive-door__result--no hive-door__result--again")
			.addClass("hive-door__result--idle")
			.html(`<div class="hive-door__idle">${__("Ready for the next person")}</div>`);
	}

	beep(ok) {
		try {
			const ctx = new (window.AudioContext || window.webkitAudioContext)();
			const osc = ctx.createOscillator();
			osc.frequency.value = ok ? 880 : 220;
			osc.connect(ctx.destination);
			osc.start();
			osc.stop(ctx.currentTime + (ok ? 0.12 : 0.35));
		} catch (e) {
			// no sound on this device
		}
	}

	camera() {
		if (this.need_event()) return;
		new frappe.ui.Scanner({
			dialog: true,
			multiple: false,
			on_scan: (data) => data && data.decodedText && this.scan(data.decodedText),
		});
	}

	walk_in() {
		if (this.need_event() || !this.options) return;
		const types = this.options.types.filter((t) => t.left == null || t.left > 0);
		if (!types.length) {
			frappe.msgprint(__("There are no tickets left to sell."));
			return;
		}
		const d = new frappe.ui.Dialog({
			title: __("Sell a Walk-in Ticket"),
			fields: [
				{ fieldname: "ticket_type", fieldtype: "Select", label: __("Ticket"), reqd: 1, options: types.map((t) => ({ value: t.name, label: `${t.ticket_name} · ${t.price ? format_currency(t.price) : __("Free")}` })) },
				{ fieldname: "attendee_name", fieldtype: "Data", label: __("Name"), reqd: 1 },
				{ fieldname: "email", fieldtype: "Data", options: "Email", label: __("Email"), description: __("To send the ticket and receipt. Optional.") },
				{ fieldname: "company", fieldtype: "Data", label: __("Company") },
				{ fieldname: "sb", fieldtype: "Section Break", label: __("Payment") },
				{ fieldname: "payment_mode", fieldtype: "Select", label: __("Paid By"), options: this.options.modes.map((m) => m.name) },
				{ fieldname: "reference", fieldtype: "Data", label: __("Reference") },
			],
			primary_action_label: __("Sell and Check In"),
			primary_action: (v) => {
				frappe
					.xcall("event_hive.api.walk_in", { event: this.event, gate: this.gate || null, ...v, email: v.email || null, reference: v.reference || null })
					.then((r) => {
						d.hide();
						this.show(r);
						this.load();
					});
			},
		});
		d.show();
	}
};
