/**
 * Small screens: make every Plotly chart fit a narrow column (legend on top, thin margins, no colour
 * bars) and let a finger drag scroll the page instead of zooming the chart.
 */
(function () {
    var narrow = window.matchMedia("(max-width: 767.98px)");

    function adapt(gd) {
        // Charts drawn while their tab was hidden keep Plotly's default width (700 px): fit them
        if (gd.offsetParent && gd._fullLayout && Math.abs(gd._fullLayout.width - gd.clientWidth) > 4) {
            window.Plotly.Plots.resize(gd);
        }
        // A new figure from Dash brings a new data array: adapt each one only once
        if (!gd.data || !gd.layout || gd._mobileData === gd.data) return;
        gd._mobileData = gd.data;

        var layout = {
            "margin.l": 44, "margin.r": 8, "margin.t": 8,
            "legend.orientation": "h", "legend.x": 0, "legend.xanchor": "left",
            "legend.y": 1.02, "legend.yanchor": "bottom", "legend.font.size": 10,
            "font.size": 10
        };
        var isMap = gd.data.some(function (t) { return /map/.test(t.type); });
        if (!isMap) layout.dragmode = false;
        if (gd.data.some(function (t) { return t.type === "pie"; })) {
            layout["legend.y"] = -0.05;
            layout["legend.yanchor"] = "top";
        }
        if (gd.layout.yaxis2) layout["margin.r"] = 44;
        // Zone charts: "Z1" instead of the long zone name and range, which overlap
        var zones = [];
        gd.data.forEach(function (trace) {
            Array.from(trace.x || []).forEach(function (v) {
                if (/^Z\d/.test(String(v)) && zones.indexOf(v) < 0) zones.push(v);
            });
        });
        if (zones.length) {
            layout["xaxis.tickmode"] = "array";
            layout["xaxis.tickvals"] = zones;
            layout["xaxis.ticktext"] = zones.map(function (v) { return String(v).slice(0, 2); });
            layout["xaxis.tickangle"] = 0;
        }
        window.Plotly.relayout(gd, layout);
        gd.data.forEach(function (trace, i) {
            if (trace.marker && trace.marker.showscale) window.Plotly.restyle(gd, { "marker.showscale": false }, [i]);
        });
    }

    var pending;
    function schedule() {
        if (!narrow.matches || pending) return;
        pending = window.setTimeout(function () {
            pending = null;
            if (window.Plotly) document.querySelectorAll(".js-plotly-plot").forEach(adapt);
        }, 150);
    }

    new MutationObserver(schedule).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
    narrow.addEventListener("change", schedule);
})();
