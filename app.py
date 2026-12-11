import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from supabase import create_client

st.set_page_config(page_title="World Mood Monitor", layout="wide", initial_sidebar_state="expanded")

# FIPS codes (GDELT) of the Maghreb countries: Tunisia, Algeria, Morocco, Libya, Mauritania
MAGHREB = {"TS", "AG", "MO", "LY", "MR"}

# ---------- palette ----------
INK, SEA, CHALK, MIST = "#0d1623", "#142235", "#eef1f6", "#aab6c8"
CORAL, LAGOON, SAND = "#d9826f", "#5fb7aa", "#eadfc8"
NO_DATA = "#2b3649"
# muted diverging scale for the map: coral (negative) -> sand (neutral) -> lagoon (positive)
MOOD_SCALE = [[0.0, "#a63d40"], [0.25, CORAL], [0.5, SAND], [0.75, "#7cc4b8"], [1.0, "#1f8a84"]]

# ---------- style ----------
st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,500;6..72,600&family=Manrope:wght@400;500;600;700&display=swap');
.stApp {{ font-family: 'Manrope', 'Segoe UI', sans-serif; }}
.block-container {{ padding-top: 2.2rem; max-width: 1280px; }}
h1, h2, h3 {{ font-family: 'Newsreader', Georgia, serif !important; font-weight: 600 !important; letter-spacing: -0.01em; }}
.hero h1 {{ font-size: 3rem; margin: 0 0 .2rem 0; padding: 0; line-height: 1.05; }}
.hero .lead {{ color: {MIST}; font-size: 1.05rem; margin: 0 0 .35rem 0; }}
.hero .meta {{ color: {MIST}; font-size: .9rem; margin: 0 0 1.2rem 0; opacity: .85; }}
[data-testid="stSidebar"] {{ border-right: 1px solid #1d2b42; }}
.stat {{ border-top: 2px solid #33415a; padding: 10px 4px 6px 0; min-height: 104px; }}
.stat.neg {{ border-top-color: {CORAL}; }}
.stat.pos {{ border-top-color: {LAGOON}; }}
.stat .lbl {{ font-size: .85rem; color: {MIST}; }}
.stat .val {{ font-family: 'Newsreader', Georgia, serif; font-size: 2rem; font-weight: 600; line-height: 1.15; color: {CHALK}; margin-top: 2px; word-break: break-word; }}
.stat .sub {{ font-size: .9rem; color: {MIST}; margin-top: 2px; }}
.stat.neg .sub {{ color: {CORAL}; }}
.stat.pos .sub {{ color: {LAGOON}; }}
.stTabs [data-baseweb="tab"] {{ font-size: 1.02rem; font-weight: 600; }}
</style>""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("### World Mood")
    st.caption("Global media mood, computed from GDELT with Spark.")
    min_art = st.slider("Minimum articles", 1, 100, 20,
                        help="Countries with fewer articles than this are hidden: their mood is mostly noise.")
    show_maghreb = st.toggle("Always show the Maghreb", value=True,
                             help="Keeps the Maghreb countries on the map and flags them when data is thin.")
    show_emoji = st.toggle("Show faces on the map", value=True)

# ---------- GDELT FIPS code -> (display name, ISO3 for the map) ----------
NAMES = {
 "US":("United States","USA"),"UK":("United Kingdom","GBR"),"CA":("Canada","CAN"),"MX":("Mexico","MEX"),
 "BR":("Brazil","BRA"),"AR":("Argentina","ARG"),"CI":("Chile","CHL"),"CO":("Colombia","COL"),
 "VE":("Venezuela","VEN"),"PE":("Peru","PER"),"CU":("Cuba","CUB"),"EC":("Ecuador","ECU"),
 "FR":("France","FRA"),"GM":("Germany","DEU"),"IT":("Italy","ITA"),"SP":("Spain","ESP"),
 "PO":("Portugal","PRT"),"EI":("Ireland","IRL"),"NL":("Netherlands","NLD"),"BE":("Belgium","BEL"),
 "SZ":("Switzerland","CHE"),"AU":("Austria","AUT"),"SW":("Sweden","SWE"),"NO":("Norway","NOR"),
 "DA":("Denmark","DNK"),"FI":("Finland","FIN"),"PL":("Poland","POL"),"GR":("Greece","GRC"),
 "EZ":("Czechia","CZE"),"HU":("Hungary","HUN"),"RO":("Romania","ROU"),"BU":("Bulgaria","BGR"),
 "HR":("Croatia","HRV"),"RI":("Serbia","SRB"),"RS":("Russia","RUS"),"UP":("Ukraine","UKR"),
 "BO":("Belarus","BLR"),"TU":("Turkey","TUR"),"CY":("Cyprus","CYP"),"IS":("Israel","ISR"),
 "IR":("Iran","IRN"),"IZ":("Iraq","IRQ"),"SY":("Syria","SYR"),"LE":("Lebanon","LBN"),
 "JO":("Jordan","JOR"),"SA":("Saudi Arabia","SAU"),"AE":("UAE","ARE"),"QA":("Qatar","QAT"),
 "KU":("Kuwait","KWT"),"YM":("Yemen","YEM"),"AF":("Afghanistan","AFG"),"PK":("Pakistan","PAK"),
 "MU":("Oman","OMN"),"BA":("Bahrain","BHR"),"DJ":("Djibouti","DJI"),
 "IN":("India","IND"),"BG":("Bangladesh","BGD"),"CE":("Sri Lanka","LKA"),"NP":("Nepal","NPL"),
 "CH":("China","CHN"),"JA":("Japan","JPN"),"KS":("South Korea","KOR"),"KN":("North Korea","PRK"),
 "TW":("Taiwan","TWN"),"ID":("Indonesia","IDN"),"RP":("Philippines","PHL"),"VM":("Vietnam","VNM"),
 "TH":("Thailand","THA"),"MY":("Malaysia","MYS"),"SN":("Singapore","SGP"),"BM":("Myanmar","MMR"),
 "AS":("Australia","AUS"),"NZ":("New Zealand","NZL"),"KZ":("Kazakhstan","KAZ"),
 "AJ":("Azerbaijan","AZE"),"AM":("Armenia","ARM"),"GG":("Georgia","GEO"),
 "EG":("Egypt","EGY"),"LY":("Libya","LBY"),"TS":("Tunisia","TUN"),"AG":("Algeria","DZA"),
 "MO":("Morocco","MAR"),"MR":("Mauritania","MRT"),
 "SU":("Sudan","SDN"),"OD":("South Sudan","SSD"),"ET":("Ethiopia","ETH"),
 "SO":("Somalia","SOM"),"KE":("Kenya","KEN"),"UG":("Uganda","UGA"),"TZ":("Tanzania","TZA"),
 "NI":("Nigeria","NGA"),"GH":("Ghana","GHA"),"SF":("South Africa","ZAF"),"CG":("DR Congo","COD"),
 "ZI":("Zimbabwe","ZWE"),"ML":("Mali","MLI"),"NG":("Niger","NER"),"CD":("Chad","TCD"),
 "SG":("Senegal","SEN"),"IV":("Ivory Coast","CIV"),"CM":("Cameroon","CMR"),"AO":("Angola","AGO"),
}
EVENT_LABELS = {  # CAMEO root code -> label
    "01": "Public statements", "02": "Appeals", "03": "Intent to cooperate",
    "04": "Consultations", "05": "Diplomatic cooperation", "06": "Material cooperation",
    "07": "Aid", "08": "Concessions", "09": "Investigations", "10": "Demands",
    "11": "Disapproval", "12": "Rejection", "13": "Threats", "14": "Protests",
    "15": "Show of force", "16": "Reduced relations", "17": "Coercion",
    "18": "Assaults", "19": "Fighting", "20": "Mass violence"}
def nm(c):  return NAMES.get(c, (c, None))[0]
def iso(c): return NAMES.get(c, (None, None))[1]
def face(t): return "😄" if t > 1 else "🙂" if t > 0 else "😐" if t > -1 else "😟" if t > -3 else "😡"
def mood_word(t): return "Positive" if t > 1 else "Mildly positive" if t > 0 else "Neutral" if t > -1 else "Negative" if t > -3 else "Very negative"
def event_label(r): return EVENT_LABELS.get(str(r), "Other")
def to_date(s): return pd.to_datetime(s, format="%Y%m%d")

def stat(label, value, sub="", kind=""):
    """Plain stat block (HTML) with a thin colored rule on top: coral = negative, lagoon = positive."""
    sub_html = f'<div class="sub">{sub}</div>' if sub else ""
    return f'<div class="stat {kind}"><div class="lbl">{label}</div><div class="val">{value}</div>{sub_html}</div>'

def style(fig, height):
    """Shared look for the line and bar charts."""
    fig.update_layout(template="plotly_dark", height=height, paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", margin=dict(l=0, r=0, t=10, b=0),
                      font=dict(color=MIST), legend_title_text="")
    fig.update_xaxes(gridcolor="#1d2b42", zeroline=False)
    fig.update_yaxes(gridcolor="#1d2b42", zeroline=False)
    return fig

# ---------- data (Supabase) ----------
@st.cache_resource
def get_client():
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])

@st.cache_data(ttl=300)
def fetch(table):  # Supabase returns at most 1000 rows per request, so we page through
    c, rows, i = get_client(), [], 0
    while True:
        r = (c.table(table).select("*").order("day").order("country_code")
             .range(i, i + 999).execute().data)
        rows += r
        if len(r) < 1000:
            break
        i += 1000
    return pd.DataFrame(rows)

@st.cache_data(ttl=120)  # live mood changes every 15 min
def fetch_live():
    r = (get_client().table("mood_live").select("*").order("country_code")
         .range(0, 999).execute().data)
    return pd.DataFrame(r)

@st.cache_data(ttl=120)
def fetch_paged(table, order_cols):
    try:
        c, rows, i = get_client(), [], 0
        while True:
            q = c.table(table).select("*")
            for col in order_cols:
                q = q.order(col)
            r = q.range(i, i + 999).execute().data
            rows += r
            if len(r) < 1000:
                break
            i += 1000
        return pd.DataFrame(rows)
    except Exception:
        return pd.DataFrame()

mood, pred = fetch("mood_daily"), fetch("predictions")
live = fetch_live()
causes = fetch_paged("mood_causes", ("scope", "country_code", "event_root"))
arts = fetch_paged("mood_articles", ("scope", "country_code", "kind", "rank"))
if not causes.empty:  # the table stores French labels: rebuild English ones from the CAMEO code
    causes["event_label"] = causes["event_root"].map(event_label)
for d in (mood, pred, live):
    if not d.empty:
        d["name"] = d["country_code"].map(nm)
        d["iso3"] = d["country_code"].map(iso)
last_day = mood["day"].max()

# ---------- map ----------
def prepare(t_all):
    reliable = t_all.n_articles >= min_art
    maghreb_on = t_all.country_code.isin(MAGHREB) & show_maghreb
    t = t_all[reliable]                              # reliable countries: used for stats and rankings
    t_map = t_all[reliable | maghreb_on].copy()      # colored on the map: reliable + Maghreb
    t_map["reliability"] = t_map.n_articles.apply(lambda n: "Reliable" if n >= min_art else "Low data")
    t_low = t_all[~(reliable | maghreb_on)].dropna(subset=["iso3"])  # drawn in dark grey
    return t, t_map, t_low

def build_map(t_map, t_low):
    fig = px.choropleth(t_map.dropna(subset=["iso3"]), locations="iso3", color="avg_tone",
                        hover_name="name",
                        hover_data={"n_articles": True, "avg_tone": ":.2f", "reliability": True, "iso3": False},
                        color_continuous_scale=MOOD_SCALE, range_color=(-5, 5),
                        labels={"avg_tone": "Mood", "n_articles": "Articles", "reliability": "Reliability"})
    if not t_low.empty:
        fig.add_trace(go.Choropleth(
            locations=t_low["iso3"], z=[0] * len(t_low),
            colorscale=[[0, NO_DATA], [1, NO_DATA]], showscale=False,
            text=t_low["name"], customdata=t_low["n_articles"],
            hovertemplate="%{text}<br>Not enough data (%{customdata} articles)<extra></extra>"))
    fig.update_traces(marker_line_color=INK, marker_line_width=0.6, selector=dict(type="choropleth"))
    if show_emoji:
        e = t_map.dropna(subset=["iso3"])
        fig.add_trace(go.Scattergeo(
            locations=e["iso3"], locationmode="ISO-3",
            text=e["avg_tone"].map(face), mode="text",
            textfont=dict(size=15), hoverinfo="skip", showlegend=False))
    fig.update_layout(template="plotly_dark", height=540, margin=dict(l=0, r=0, t=0, b=0),
                      paper_bgcolor="rgba(0,0,0,0)", font=dict(color=MIST),
                      coloraxis_colorbar=dict(title="Mood", thickness=10, len=0.55, outlinewidth=0,
                                              tickvals=[-5, -2.5, 0, 2.5, 5]),
                      geo=dict(bgcolor="rgba(0,0,0,0)", showframe=False, projection_type="natural earth",
                               showland=True, landcolor="#1a2638", showocean=True, oceancolor="#0a121d",
                               showcountries=True, countrycolor=INK, coastlinecolor=INK, showlakes=False))
    return fig

def overview(t_all, key):
    t, t_map, t_low = prepare(t_all)
    if t.empty:
        st.warning("No country has enough articles. Lower the minimum articles slider in the sidebar.")
        return
    world = (t.avg_tone * t.n_articles).sum() / t.n_articles.sum()  # article-weighted world mood
    worst, best = t.loc[t.avg_tone.idxmin()], t.loc[t.avg_tone.idxmax()]
    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(stat("Global mood", f"{world:.2f}", mood_word(world)), unsafe_allow_html=True)
    c2.markdown(stat("Most negative country", worst["name"], f"{worst.avg_tone:.2f}", "neg"), unsafe_allow_html=True)
    c3.markdown(stat("Most positive country", best["name"], f"+{best.avg_tone:.2f}", "pos"), unsafe_allow_html=True)
    c4.markdown(stat("Countries covered", len(t), f"at least {min_art} articles each"), unsafe_allow_html=True)
    st.plotly_chart(build_map(t_map, t_low), use_container_width=True, key=f"map_{key}")
    if show_maghreb:
        st.caption("The Maghreb is shown even with few articles; \"Low data\" means the mood is unstable. Dark grey means not enough data.")
    l, r = st.columns(2)
    cols = {"name": "Country", "avg_tone": "Mood", "n_articles": "Articles"}
    l.subheader("Five most negative")
    l.dataframe(t.nsmallest(5, "avg_tone")[list(cols)].rename(columns=cols), hide_index=True, use_container_width=True)
    r.subheader("Five most positive")
    r.dataframe(t.nlargest(5, "avg_tone")[list(cols)].rename(columns=cols), hide_index=True, use_container_width=True)

def show_articles(container, d):
    d = d.sort_values("rank").copy()
    d["family"] = d["event_root"].map(event_label)
    d["actors"] = d["actor1"].fillna("?") + " → " + d["actor2"].fillna("?")
    d = d[["tone", "family", "actors", "url"]].rename(
        columns={"tone": "Tone", "family": "Event type", "actors": "Actors", "url": "Link"})
    container.dataframe(d.round(2), hide_index=True, use_container_width=True,
                        column_config={"Link": st.column_config.LinkColumn("Link")})

# ---------- header ----------
st.markdown(f"""
<div class="hero">
  <h1>World Mood Monitor</h1>
  <p class="lead">How the world's news is feeling today, what tomorrow looks like, and what is driving it.</p>
  <p class="meta">Latest full day: {to_date(last_day):%d %B %Y}. {len(mood):,} country-day records from {mood['country_code'].nunique()} countries.</p>
</div>""", unsafe_allow_html=True)

tab0, tab1, tab2, tab3, tab4 = st.tabs(["Live", "World", "Country", "Forecast", "Alerts"])

# ---------- TAB 0: live (last 24 hours) ----------
with tab0:
    if live.empty:
        st.warning("No live data yet. Run the live cell in the notebook to load it.")
    else:
        upd = pd.to_datetime(live["updated_at"].max(), utc=True)
        upd_tn = upd.tz_convert("Africa/Tunis")
        age = int((pd.Timestamp.now(tz="UTC") - upd).total_seconds() // 60)
        w_end = pd.to_datetime(live["window_end"].iloc[0], format="%Y%m%d%H%M%S")
        h1, h2 = st.columns([5, 1])
        h1.subheader("Live mood, last 24 hours")
        if h2.button("Refresh"):
            st.cache_data.clear()
            st.rerun()
        st.caption(f"Updated {upd_tn:%d/%m %H:%M} Tunis time ({upd:%H:%M} UTC), {age} min ago. "
                   f"The window ends {w_end:%d/%m %H:%M} UTC.")
        overview(live, "live")
        st.subheader("Maghreb, live")
        mg = live[live.country_code.isin(MAGHREB)].copy()
        mg["status"] = mg["avg_tone"].map(mood_word)
        mg["reliability"] = mg["n_articles"].apply(lambda n: "Reliable" if n >= min_art else "Low data")
        mg = mg.sort_values("avg_tone")[["name", "avg_tone", "status", "n_articles", "reliability"]]
        mg.columns = ["Country", "Live mood", "Status", "Articles", "Reliability"]
        st.dataframe(mg.round(2), hide_index=True, use_container_width=True)
        st.caption("The live view uses a rolling 24-hour window. It changes whenever GDELT publishes new data, every 15 minutes.")
        st.subheader("What is driving the mood?")
        lc = causes[causes.scope == "live"] if not causes.empty else causes
        la = arts[arts.scope == "live"] if not arts.empty else arts
        if lc.empty or la.empty:
            st.info("No explanations yet. Run the notebook cell that computes the causes.")
        else:
            n_live = live.set_index("country_code")["n_articles"]
            codes = list(live.sort_values("name")["country_code"])
            idx = codes.index("TS") if "TS" in codes else 0
            cc = st.selectbox("Select a country", codes, index=idx, key="exp_country",
                              format_func=lambda c: nm(c) + (" (low data)" if n_live.get(c, 0) < min_art else ""))
            row = live[live.country_code == cc].iloc[0]
            cz = lc[lc.country_code == cc].copy()
            if cz.empty:
                st.info("No causes available for this country.")
            else:
                dom = cz.loc[cz.contribution.idxmin()] if row.avg_tone < 0 else cz.loc[cz.contribution.idxmax()]
                st.markdown(f"**{nm(cc)}** has a live mood of **{row.avg_tone:.2f}** ({mood_word(row.avg_tone).lower()}) "
                            f"across {int(row.n_articles)} articles. The heaviest event type is **{dom.event_label}**: "
                            f"{dom.share:.0%} of articles, average tone {dom.avg_tone:.2f}.")
                if row.n_articles < min_art:
                    st.warning(f"Only {int(row.n_articles)} articles, so this explanation is unreliable. A single article can change it.")
                cz["direction"] = cz["contribution"].apply(lambda v: "Negative" if v < 0 else "Positive")
                top = cz.reindex(cz["contribution"].abs().sort_values(ascending=False).index).head(8)
                top = top.sort_values("contribution")
                fb = px.bar(top, x="contribution", y="event_label", orientation="h", color="direction",
                            color_discrete_map={"Negative": CORAL, "Positive": LAGOON},
                            hover_data={"n_articles": True, "share": ":.0%", "avg_tone": ":.2f", "direction": False},
                            labels={"contribution": "Contribution to mood", "event_label": "",
                                    "n_articles": "Articles", "share": "Share", "avg_tone": "Average tone"})
                st.plotly_chart(style(fb, 340), use_container_width=True, key="exp_bar")
                cn, cp = st.columns(2)
                cn.markdown("**Articles pulling the mood down**")
                show_articles(cn, la[(la.country_code == cc) & (la.kind == "neg")])
                cp.markdown("**Articles pulling the mood up**")
                show_articles(cp, la[(la.country_code == cc) & (la.kind == "pos")])
            st.caption("This explanation is automatic. An article can cover several event types, so shares can add up to more than 100% "
                       "and contributions are approximate. Tone describes the press, not reality, and correlation is not causation.")

# ---------- TAB 1: one full day ----------
with tab1:
    days = sorted(mood["day"].unique(), reverse=True)
    day = st.selectbox("Day", days, format_func=lambda d: f"{to_date(d):%d %b %Y}")
    overview(mood[mood.day == day].copy(), "day")

# ---------- TAB 2: one country ----------
with tab2:
    avg_art = mood.groupby("country_code")["n_articles"].mean()
    options = sorted(avg_art.index, key=nm)
    def label(c):
        return nm(c) + (" (low data)" if avg_art[c] < min_art else "")
    code = st.selectbox("Select a country", options, format_func=label)
    m = mood[mood.country_code == code].sort_values("day")
    now = m.iloc[-1]
    normal = m["avg_tone"].iloc[:-1].tail(30).mean()
    st.subheader(f"{nm(code)}: mood {now.avg_tone:.2f} (usual {normal:.2f})")
    if avg_art[code] < min_art:
        st.info(f"Low data: {avg_art[code]:.0f} articles per day on average ({int(now.n_articles)} on the latest day). The mood may be noise.")
    f = px.line(m, x=to_date(m["day"]), y="avg_tone", markers=True,
                labels={"x": "", "avg_tone": "Mood"}, color_discrete_sequence=[LAGOON])
    f.add_hline(y=normal, line_dash="dash", line_color=MIST, annotation_text="usual level")
    st.plotly_chart(style(f, 380), use_container_width=True)
    b = px.bar(m, x=to_date(m["day"]), y="n_articles", labels={"x": "", "n_articles": "Articles"},
               color_discrete_sequence=["#3f557a"])
    st.plotly_chart(style(b, 220), use_container_width=True)

# ---------- TAB 3: forecast ----------
with tab3:
    bt = pred[pred.kind == "backtest"].copy()
    fc = pred[pred.kind == "forecast"].copy()
    mm = mood.sort_values("day").copy()
    mm["prev"] = mm.groupby("country_code")["avg_tone"].shift(1)  # yesterday's mood = baseline
    bt = bt.merge(mm[["day", "country_code", "prev"]], on=["day", "country_code"], how="left").dropna(subset=["prev"])
    mae_m = (bt.pred_tone - bt.actual_tone).abs().mean()
    mae_b = (bt.prev - bt.actual_tone).abs().mean()
    c1, c2, c3 = st.columns(3)
    c1.markdown(stat("Model error (MAE)", f"{mae_m:.3f}"), unsafe_allow_html=True)
    c2.markdown(stat("Baseline error", f"{mae_b:.3f}", "tomorrow = today"), unsafe_allow_html=True)
    c3.markdown(stat("Improvement over baseline", f"{(1 - mae_m / mae_b) * 100:.1f}%", kind="pos"), unsafe_allow_html=True)
    st.caption("A lower MAE is better. The test covers days the model never saw during training.")

    st.subheader(f"Forecast for {to_date(fc['day'].iloc[0]):%d %B %Y}" if len(fc) else "Forecast")
    lastv = mood[mood.day == last_day].set_index("country_code")["avg_tone"]
    fc["today"] = fc["country_code"].map(lastv)
    fc["change"] = fc["pred_tone"] - fc["today"]
    fc["status"] = fc["pred_tone"].map(mood_word)
    show = fc.sort_values("pred_tone")[["name", "today", "pred_tone", "change", "status"]]
    show.columns = ["Country", "Latest mood", "Forecast mood", "Change", "Status"]
    st.dataframe(show.round(2), hide_index=True, use_container_width=True, height=300)

    missing = sorted([c for c in MAGHREB if c not in set(fc["country_code"])], key=nm)
    if missing:
        st.warning("No forecast for: " + ", ".join(nm(c) for c in missing) +
                   ". There are too few articles per day, so the mood is mostly noise and the model cannot learn it.")

    pc = st.selectbox("Prediction vs actual", sorted(bt.country_code.unique(), key=nm), format_func=nm, key="pc")
    x = bt[bt.country_code == pc].sort_values("day")
    g = go.Figure()
    g.add_scatter(x=to_date(x["day"]), y=x["actual_tone"], name="Actual", mode="lines+markers", line=dict(color=LAGOON))
    g.add_scatter(x=to_date(x["day"]), y=x["pred_tone"], name="Prediction", mode="lines+markers", line=dict(color=CORAL, dash="dash"))
    st.plotly_chart(style(g, 340), use_container_width=True)
    st.info("This forecasts the mood of the media, not what actually happens. Correlation is not causation.")

# ---------- TAB 4: alerts ----------
with tab4:
    rows = []
    for c, g in mood.sort_values("day").groupby("country_code"):
        if g["day"].iloc[-1] != last_day or g["n_articles"].iloc[-1] < min_art or len(g) < 10:
            continue  # skip countries with no recent data, too few articles or too short a history
        base = g["avg_tone"].iloc[:-1].tail(30).mean()
        rows.append({"Country": nm(c), "Latest mood": g["avg_tone"].iloc[-1], "Usual": base,
                     "Change": g["avg_tone"].iloc[-1] - base, "Articles": int(g["n_articles"].iloc[-1])})
    a = pd.DataFrame(rows)
    if a.empty:
        st.info("Not enough data yet.")
    else:
        l, r = st.columns(2)
        l.subheader("Sudden drops")
        l.dataframe(a[a.Change <= -1].sort_values("Change").round(2), hide_index=True, use_container_width=True)
        r.subheader("Sudden rises")
        r.dataframe(a[a.Change >= 1].sort_values("Change", ascending=False).round(2), hide_index=True, use_container_width=True)
        st.caption("An alert means the latest mood differs by at least 1 point from the average of the previous 30 days.")
