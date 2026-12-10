"""Training-plan tab: reads the coach's plan (fit_raw/training_plan.json) and builds the Dash components.

The JSON file is the single source of truth and is re-read on every render, so edits show up
without restarting the app. Planned days are compared with the real sessions loaded from the .fit files.
"""

import json
import os
from datetime import date, timedelta
from pathlib import Path

import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from dash import dcc, html

from data_loader import FIT_DIR, format_pace

PLAN_FILE = Path(os.environ.get("PLAN_FILE", FIT_DIR / "training_plan.json"))

CARD_BG = "#16213e"
CARD_BORDER = "1px solid #2a2a4a"
ACCENT = "#52b788"
TEXT = "#e8e8e4"
MUTED = "#9aa5bd"

TYPES = {
    "rest": ("Descanso", "#5b6b8c"),
    "recovery": ("Recuperación", "#8ECAE6"),
    "easy": ("Rodaje suave", "#52b788"),
    "long": ("Tirada larga", "#3a86ff"),
    "hills": ("Cuestas", "#E67E22"),
    "tempo": ("Calidad", "#F4D03F"),
    "strength": ("Fuerza", "#b388eb"),
    "activation": ("Activación", "#2ec4b6"),
    "race": ("Carrera", "#E74C3C"),
}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
DOW = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def parse_plan(text: str):
    """Parse the plan JSON and fill in dates and weekly totals. Raises if it is not a valid plan."""
    plan = json.loads(text)
    weeks = plan["weeks"]
    for w in weeks:
        start = date.fromisoformat(w["start"])
        if len(w["days"]) != 7:
            raise ValueError(f"La semana {w['start']} no tiene 7 días")
        for i, d in enumerate(w["days"]):
            d["date"] = (start + timedelta(days=i)).isoformat()
            d.setdefault("km", 0)
            d.setdefault("dp", 0)
            d.setdefault("z", "")
        w["km"] = sum(d["km"] for d in w["days"])
        w["dp"] = sum(d["dp"] for d in w["days"])
        w["runs"] = sum(1 for d in w["days"] if d["km"] > 0)
    plan["days"] = {d["date"]: d for w in weeks for d in w["days"]}
    return plan


def load_plan():
    """Return the plan dict (with dates and weekly totals filled in) or None if missing/invalid."""
    try:
        return parse_plan(PLAN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"[WARNING] No se pudo cargar el plan ({PLAN_FILE}): {exc}")
        return None


def _d(s):
    return date.fromisoformat(s)


def _fmt(d, month=True):
    d = _d(d) if isinstance(d, str) else d
    return f"{d.day} {MESES[d.month - 1][:3]}" if month else str(d.day)


def _km(x):
    return f"{x:.1f}".replace(".", ",").rstrip("0").rstrip(",") if x % 1 else f"{int(x)}"


def week_options(plan):
    return [{"label": f"{_fmt(w['start'])} – {_fmt(_d(w['start']) + timedelta(days=6))} · {w['name']}",
             "value": w["start"]} for w in plan["weeks"]]


def default_week(plan, today=None):
    today = today or date.today()
    for w in plan["weeks"]:
        s = _d(w["start"])
        if s <= today <= s + timedelta(days=6):
            return w["start"]
    for w in plan["weeks"]:
        if _d(w["start"]) > today:
            return w["start"]
    return plan["weeks"][-1]["start"]


def month_keys(plan):
    keys = sorted({d[:7] for d in plan["days"]})
    return keys


def month_options(plan):
    out = []
    for k in month_keys(plan):
        y, m = k.split("-")
        out.append({"label": f"{MESES[int(m) - 1].capitalize()} {y}", "value": k})
    return out


def default_month(plan, today=None):
    today = today or date.today()
    keys = month_keys(plan)
    key = today.strftime("%Y-%m")
    return key if key in keys else (keys[0] if keys else None)


# ---------------------------------------------------------------------------
# Real sessions helpers
# ---------------------------------------------------------------------------

def _real_by_date(sdf):
    out = {}
    if sdf is None or sdf.empty:
        return out
    for _, r in sdf.iterrows():
        out.setdefault(r["date"].isoformat() if hasattr(r["date"], "isoformat") else str(r["date"]), []).append(r)
    return out


def _real_line(r):
    pace = format_pace(r["avg_pace_min_km"])
    hr = f" · FC {r['avg_hr']:.0f}" if r.get("avg_hr") == r.get("avg_hr") and r.get("avg_hr") else ""
    dp = r.get("total_ascent_m")
    dps = f" · {dp:.0f} m D+" if dp == dp and dp else ""
    return f"✔ {r['name']} · {r['distance_km']:.1f} km · {pace}/km{hr}{dps}"


def _real_km(real, days):
    return sum(float(r["distance_km"]) for d in days for r in real.get(d, []))


def _badge(text, value=None):
    return html.Span([
        html.B(value, style={"color": ACCENT}) if value is not None else None, f" {text}" if value is not None else text,
    ], style={"background": "#1f2d52", "border": "1px solid #2a3a5f", "borderRadius": "999px",
              "padding": "3px 12px", "fontSize": "0.85rem", "marginRight": "8px", "display": "inline-block",
              "marginBottom": "6px"})


def _type_tag(t):
    label, color = TYPES.get(t, TYPES["rest"])
    return html.Span(label, style={"background": color, "color": "#0b1020", "fontSize": "0.72rem",
                                   "fontWeight": "600", "borderRadius": "5px", "padding": "1px 7px",
                                   "marginRight": "8px"})


def _card(children, **style):
    base = {"backgroundColor": CARD_BG, "border": CARD_BORDER, "borderRadius": "12px", "padding": "14px 16px"}
    base.update(style)
    return html.Div(children, style=base)


def _bullets(items):
    return html.Ul([html.Li(x, style={"marginBottom": "4px"}) for x in items], style={"paddingLeft": "20px", "margin": "6px 0 0"})


# ---------------------------------------------------------------------------
# Header, week view
# ---------------------------------------------------------------------------

def build_header(plan):
    race = plan["race"]
    left = (_d(race["date"]) - date.today()).days
    if left > 0:
        big, small = str(left), f"días para la {race['name']}"
    elif left == 0:
        big, small = "¡HOY!", race["name"]
    else:
        big, small = "✔", f"{race['name']} (hecha)"
    return dbc.Row([
        dbc.Col(html.Div([
            html.Span("Plan de entrenamiento · ", style={"fontWeight": "600"}),
            html.Span(f"{race['name']} → Copa Sevillana de CxM 2027", style={"color": ACCENT, "fontWeight": "600"}),
            html.Div(f"Actualizado {_d(plan['meta']['updated']).strftime('%d/%m/%Y')} · {plan['meta'].get('note', '')}",
                     style={"color": MUTED, "fontSize": "0.82rem"}),
        ]), md=9),
        dbc.Col(html.Div([html.Div(big, style={"fontSize": "1.8rem", "fontWeight": "700", "color": "#E74C3C", "lineHeight": "1.1"}),
                          html.Small(small, style={"color": MUTED})],
                         style={"textAlign": "center", "backgroundColor": CARD_BG, "border": CARD_BORDER,
                                "borderRadius": "12px", "padding": "8px 12px"}), md=3),
    ], className="g-2 align-items-center mb-3")


def _week_chart(plan, sdf, selected_start):
    weeks = plan["weeks"]
    plan_starts = [_d(w["start"]) for w in weeks]
    first = min(plan_starts)
    real_week = {}
    if sdf is not None and not sdf.empty:
        for _, r in sdf.iterrows():
            d = r["date"]
            monday = d - timedelta(days=d.weekday())
            real_week[monday] = real_week.get(monday, 0.0) + float(r["distance_km"])
    real_x = sorted(k for k in real_week if first - timedelta(weeks=6) <= k <= date.today())
    fig = go.Figure()
    fig.add_bar(x=[_fmt(k) for k in real_x], y=[round(real_week[k], 1) for k in real_x], name="Real",
                marker_color=ACCENT, hovertemplate="%{x}: %{y} km (real)<extra></extra>")
    fig.add_bar(x=[_fmt(w["start"]) for w in weeks], y=[round(w["km"], 1) for w in weeks], name="Plan",
                marker_color=["#E74C3C" if w["block"] == "Toleta" else "#3a86ff" for w in weeks],
                marker_line_color=["#ffffff" if w["start"] == selected_start else "rgba(0,0,0,0)" for w in weeks],
                marker_line_width=2, hovertemplate="%{x}: %{y} km (plan)<extra></extra>")
    fig.update_layout(template="plotly_dark", paper_bgcolor=CARD_BG, plot_bgcolor=CARD_BG, barmode="group",
                      margin=dict(l=40, r=10, t=10, b=30), height=230, yaxis_title="km/semana",
                      legend=dict(orientation="h", y=1.15), xaxis=dict(type="category"))
    return fig


def build_week(plan, start, sdf):
    week = next((w for w in plan["weeks"] if w["start"] == start), None)
    if week is None:
        return html.Div("Semana no encontrada en el plan.", className="p-3 text-muted")
    today = date.today()
    real = _real_by_date(sdf)
    dates = [d["date"] for d in week["days"]]
    real_km = _real_km(real, dates)

    pills = [_badge(f"Bloque: {week['block']}"), _badge("km planificados", _km(week["km"])),
             _badge("m D+", f"{week['dp']:.0f}"), _badge("salidas", week["runs"])]
    if real_km:
        pills.append(_badge("km reales", _km(round(real_km, 1))))

    cards = []
    for i, d in enumerate(week["days"]):
        color = TYPES.get(d["t"], TYPES["rest"])[1]
        extra = []
        for r in real.get(d["date"], []):
            extra.append(html.Div(_real_line(r), style={"color": ACCENT, "fontSize": "0.85rem", "marginTop": "3px"}))
        if not extra and d["km"] > 0 and _d(d["date"]) < today:
            extra.append(html.Div("Sin registro de esta sesión en los .fit",
                                  style={"color": "#E67E22", "fontSize": "0.85rem", "marginTop": "3px"}))
        meta = " · ".join(x for x in [f"{d['dp']} m D+" if d["dp"] else "", d["z"]] if x)
        cards.append(html.Div([
            html.Div([html.Div(DOW[i], style={"fontWeight": "600"}),
                      html.Small(_fmt(d["date"]), style={"color": MUTED})], style={"minWidth": "70px"}),
            html.Div([html.Div([_type_tag(d["t"]), html.Span(d["title"], style={"fontWeight": "600"})]),
                      html.Div(d["desc"], style={"color": MUTED, "fontSize": "0.9rem", "marginTop": "2px"}),
                      *extra], style={"flex": "1"}),
            html.Div([html.Div(f"{_km(d['km'])} km" if d["km"] else ""), html.Small(meta, style={"color": MUTED})],
                     style={"textAlign": "right", "whiteSpace": "nowrap"}),
        ], style={"display": "flex", "gap": "14px", "backgroundColor": CARD_BG, "border": CARD_BORDER,
                  "borderLeft": f"5px solid {color}", "borderRadius": "10px", "padding": "11px 14px",
                  "marginBottom": "10px",
                  "outline": f"2px solid {ACCENT}" if _d(d["date"]) == today else "none"}))

    return html.Div([
        html.Div(pills, className="mb-2"),
        _card([html.B("Foco: "), week["focus"]], fontSize="0.9rem", marginBottom="12px"),
        *cards,
        _card([html.H6("Carga semanal: real vs plan", style={"marginBottom": "4px"}),
               dcc.Graph(figure=_week_chart(plan, sdf, start), config={"displayModeBar": False})]),
    ])


# ---------------------------------------------------------------------------
# Month view
# ---------------------------------------------------------------------------

def build_month(plan, key, sdf):
    if not key:
        return html.Div("Sin datos de plan.", className="p-3 text-muted")
    y, m = map(int, key.split("-"))
    today = date.today()
    real = _real_by_date(sdf)
    first = date(y, m, 1)
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    ndays = (nxt - first).days
    days = [(first + timedelta(days=n)).isoformat() for n in range(ndays)]
    plan_days = [plan["days"][d] for d in days if d in plan["days"]]
    pills = []
    if plan_days:
        pills += [_badge("km planificados", _km(sum(d["km"] for d in plan_days))),
                  _badge("m D+", f"{sum(d['dp'] for d in plan_days):.0f}"),
                  _badge("salidas", sum(1 for d in plan_days if d["km"] > 0)),
                  _badge("sesiones de fuerza", sum(1 for d in plan_days if d["t"] == "strength"))]
    rk = _real_km(real, days)
    if rk:
        pills.append(_badge("km reales", _km(round(rk, 1))))

    cells = [html.Div(x, style={"textAlign": "center", "color": MUTED, "fontSize": "0.78rem"}) for x in DOW]
    cells += [html.Div() for _ in range(first.weekday())]
    for d in days:
        pd_ = plan["days"].get(d)
        rs = real.get(d, [])
        inner = [html.Div(str(int(d[-2:])), style={"color": MUTED, "fontSize": "0.72rem"})]
        if pd_:
            color = TYPES.get(pd_["t"], TYPES["rest"])[1]
            inner.append(html.Div("Descanso" if pd_["t"] == "rest" else pd_["title"],
                                  style={"background": color, "color": "#0b1020", "fontWeight": "600", "borderRadius": "5px",
                                         "padding": "1px 5px", "marginTop": "3px", "whiteSpace": "nowrap",
                                         "overflow": "hidden", "textOverflow": "ellipsis", "fontSize": "0.78rem"}))
            if pd_["km"]:
                inner.append(html.Div(f"{_km(pd_['km'])} km" + (f" · {pd_['dp']} D+" if pd_["dp"] else ""),
                                      style={"color": MUTED, "fontSize": "0.72rem"}))
        if rs:
            inner.append(html.Div(f"✔ {sum(float(r['distance_km']) for r in rs):.1f} km real",
                                  style={"color": ACCENT, "fontSize": "0.74rem", "marginTop": "2px"}))
        style = {"minHeight": "78px", "backgroundColor": CARD_BG, "border": CARD_BORDER, "borderRadius": "8px",
                 "padding": "5px 6px", "overflow": "hidden",
                 "outline": f"2px solid {ACCENT}" if _d(d) == today else "none"}
        if pd_:
            cells.append(html.Div(inner, id={"type": "plan-day", "index": d}, n_clicks=0,
                                  style={**style, "cursor": "pointer"}))
        else:
            cells.append(html.Div(inner, style=style))

    legend = html.Div([html.Span([html.I(style={"display": "inline-block", "width": "10px", "height": "10px",
                                                "borderRadius": "3px", "background": c, "marginRight": "5px"}), n],
                                 style={"fontSize": "0.8rem", "marginRight": "14px"}) for n, c in TYPES.values()],
                      className="mt-2")
    return html.Div([
        html.Div(pills, className="mb-2"),
        _card([html.B("Foco del mes: "), plan.get("month_focus", {}).get(key, "Se definirá cuando se conozca el calendario de la Copa.")],
              fontSize="0.9rem", marginBottom="12px"),
        html.Div(cells, style={"display": "grid", "gridTemplateColumns": "repeat(7, minmax(0, 1fr))", "gap": "6px"}),
        legend,
    ])


def build_day_detail(plan, d, sdf):
    pd_ = plan["days"].get(d)
    if not pd_:
        return html.Span("Pulsa un día para ver el detalle.", className="text-muted")
    real = _real_by_date(sdf).get(d, [])
    dt = _d(d)
    meta = " · ".join(x for x in [f"{_km(pd_['km'])} km" if pd_["km"] else "", f"{pd_['dp']} m D+" if pd_["dp"] else "",
                                  f"Zona {pd_['z']}" if pd_["z"] else ""] if x)
    return _card([
        html.H6([_type_tag(pd_["t"]), f"{DOW[dt.weekday()]} {dt.day} {MESES[dt.month - 1]}"]),
        html.Div(pd_["title"], style={"fontWeight": "600"}),
        html.P(pd_["desc"], style={"margin": "6px 0 0"}),
        html.Small(meta, style={"color": MUTED}),
        *[html.Div(_real_line(r), style={"color": ACCENT, "fontSize": "0.85rem", "marginTop": "4px"}) for r in real],
    ], marginTop="14px")


# ---------------------------------------------------------------------------
# Static tabs
# ---------------------------------------------------------------------------

def build_blocks(plan):
    out = []
    for b in plan["blocks"]:
        title = [b["name"]]
        if b.get("prov"):
            title.append(html.Span("Provisional", style={"background": "#F4D03F", "color": "#0b1020", "fontSize": "0.72rem",
                                                         "fontWeight": "600", "borderRadius": "5px", "padding": "1px 7px",
                                                         "marginLeft": "8px"}))
        out.append(_card([html.H6(title, style={"marginBottom": "0"}),
                          html.Div(b["when"], style={"color": MUTED, "fontSize": "0.85rem"}), _bullets(b["goals"])],
                         borderLeft=f"5px {'dashed' if b.get('prov') else 'solid'} {b['color']}", marginBottom="12px"))
    return html.Div(out)


def build_race(plan):
    race = plan["race"]
    prof = race.get("profile_m") or []
    fig = go.Figure()
    if prof:
        fig.add_scatter(x=list(range(len(prof))), y=prof, mode="lines", fill="tozeroy", line=dict(color=ACCENT),
                        hovertemplate="km %{x}: %{y} m<extra></extra>")
    fig.update_layout(template="plotly_dark", paper_bgcolor=CARD_BG, plot_bgcolor=CARD_BG, height=200,
                      margin=dict(l=40, r=10, t=10, b=30), xaxis_title="km", yaxis_title="m",
                      yaxis=dict(range=[min(prof or [0]) - 20, max(prof or [0]) + 40]), showlegend=False)
    return html.Div([
        _card([html.H5(f"{race['name']} · {_d(race['date']).strftime('%d/%m/%Y')}"),
               html.Div(f"Según la organización: ~{race['km']} km y ~{race['dplus']} m D+ "
                        "(el GPX de 2022 mide ~18,3 km / ~950 m D+). Confirma hora de salida, cortes y material obligatorio.",
                        style={"color": MUTED, "fontSize": "0.85rem"}),
               dcc.Graph(figure=fig, config={"displayModeBar": False})], marginBottom="14px"),
        dbc.Row([
            dbc.Col(_card([html.H6("Estrategia por tramos"), _bullets(race["strategy"])]), md=6, className="mb-3"),
            dbc.Col(_card([html.H6("Nutrición e hidratación"), _bullets(race["nutri"])]), md=6, className="mb-3"),
            dbc.Col(_card([html.H6("Objetivos"), _bullets(race["goals"])]), md=6, className="mb-3"),
            dbc.Col(_card([html.H6("Checklist"), _bullets(race["check"])]), md=6, className="mb-3"),
        ]),
    ])


def build_reference(plan):
    zones = [("Z1 Recuperación", "< 130", "Muy fácil, charlando sin esfuerzo"),
             ("Z2 Aeróbico", "130–143", "Fácil, frases completas"),
             ("Z3 Umbral aeróbico", "144–157", "Moderado, «zona gris»"),
             ("Z4 Umbral anaeróbico", "158–170", "Duro, ritmo de carrera"),
             ("Z5 VO2 máx", "> 170", "Muy duro, repeticiones cortas")]
    table = dbc.Table([html.Thead(html.Tr([html.Th(h) for h in ["Zona", "bpm", "Sensación"]])),
                       html.Tbody([html.Tr([html.Td(c) for c in z]) for z in zones])],
                      size="sm", style={"color": TEXT}, borderless=True)
    log = list(reversed(plan.get("changelog", [])))
    return html.Div([
        dbc.Row([
            dbc.Col(_card([html.H6("Zonas de FC (Karvonen, máx 184 / reposo 50)"), table]), md=6, className="mb-3"),
            dbc.Col(_card([html.H6("Tus referencias (datos reales)"), _bullets(plan.get("refs", []))]), md=6, className="mb-3"),
            dbc.Col(_card([html.H6("Sesión de fuerza tipo (35–40')"), _bullets(plan.get("strength", []))]), md=6, className="mb-3"),
            dbc.Col(_card([html.H6("Reglas del plan"), _bullets(plan.get("rules", []))]), md=6, className="mb-3"),
        ]),
        _card([html.H6("Historial de cambios del plan"), _bullets(log)]),
    ])


def no_plan_message():
    return html.Div(f"No se encontró el plan de entrenamiento ({PLAN_FILE.name}) o no es válido.",
                    className="p-4 text-muted")
