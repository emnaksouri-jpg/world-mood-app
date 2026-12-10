import pandas as pd  # pandas : manipulation de tableaux (DataFrame)
import plotly.express as px  # plotly express : graphiques rapides (carte, courbes, barres)
import plotly.graph_objects as go  # plotly graph_objects : graphiques détaillés (traces personnalisées)
import streamlit as st  # streamlit : création de l'application web
from supabase import create_client  # fonction pour se connecter à Supabase

st.set_page_config(page_title="World Mood Monitor", page_icon="🌍", layout="wide")  # titre de l'onglet, icône et mise en page large

# Codes FIPS (GDELT) des pays du Maghreb : Tunisie, Algérie, Maroc, Libye, Mauritanie
MAGHREB = {"TS", "AG", "MO", "LY", "MR"}  # ensemble (set) : test d'appartenance très rapide

# ---------- sidebar + thème ----------
with st.sidebar:  # tout ce qui est dans ce bloc s'affiche dans la barre latérale
    st.title("🌍 World Mood")  # titre de la barre latérale
    st.caption("Humeur médiatique mondiale · GDELT + Spark")  # sous-titre en petit
    dark = st.toggle("🌙 Mode sombre", value=True)  # interrupteur mode sombre (activé par défaut)
    min_art = st.slider("📰 Min articles (thi9a)", 1, 100, 20,  # curseur : seuil minimum d'articles (1 à 100, défaut 20)
                        help="Les pays eli 3andhom articles a9al men hedha yetsakkrou: mood mta3hom bruit")  # aide affichée au survol
    show_maghreb = st.toggle("🌍 Affichi el Maghreb dima (m3a ⚠️ ken data 9lila)", value=True)  # garde le Maghreb visible même sous le seuil
    show_emoji = st.toggle("😀 Emojis 3al map", value=True)  # NOUVEAU : affiche un emoji d'humeur sur chaque pays de la carte

if dark:  # si le mode sombre est activé
    bg, card, text, sub, tpl = "#0e1117", "#1a1f2b", "#fafafa", "#9aa4b2", "plotly_dark"  # couleurs sombres + thème plotly sombre
else:  # sinon (mode clair)
    bg, card, text, sub, tpl = "#f5f7fb", "#ffffff", "#1f2937", "#6b7280", "plotly_white"  # couleurs claires + thème plotly clair

# Bloc CSS injecté dans la page (les lignes à l'intérieur du texte ne peuvent pas porter de commentaire Python)
st.markdown(f"""
<style>
.stApp {{ background:{bg}; }}
[data-testid="stSidebar"] {{ background:{card}; }}
.stApp h1, .stApp h2, .stApp h3, .stApp p, .stApp label,
[data-testid="stMetricValue"], [data-testid="stMetricLabel"] {{ color:{text}; }}
[data-testid="stMetric"] {{ background:{card}; padding:14px 18px; border-radius:14px;
                            box-shadow:0 2px 10px rgba(0,0,0,.18); }}
.stTabs [data-baseweb="tab"] {{ font-size:1.05rem; }}
</style>""", unsafe_allow_html=True)  # unsafe_allow_html=True autorise le HTML/CSS brut

# ---------- codes FIPS (GDELT) -> (nom, ISO3) ----------
NAMES = {  # dictionnaire : code FIPS -> (nom affiché, code ISO3 pour la carte)
 "US":("USA","USA"),"UK":("Royaume-Uni","GBR"),"CA":("Canada","CAN"),"MX":("Mexique","MEX"),  # Amérique du Nord
 "BR":("Brésil","BRA"),"AR":("Argentine","ARG"),"CI":("Chili","CHL"),"CO":("Colombie","COL"),  # Amérique du Sud (1)
 "VE":("Venezuela","VEN"),"PE":("Pérou","PER"),"CU":("Cuba","CUB"),"EC":("Équateur","ECU"),  # Amérique du Sud (2)
 "FR":("France","FRA"),"GM":("Allemagne","DEU"),"IT":("Italie","ITA"),"SP":("Espagne","ESP"),  # Europe de l'Ouest (1)
 "PO":("Portugal","PRT"),"EI":("Irlande","IRL"),"NL":("Pays-Bas","NLD"),"BE":("Belgique","BEL"),  # Europe de l'Ouest (2)
 "SZ":("Suisse","CHE"),"AU":("Autriche","AUT"),"SW":("Suède","SWE"),"NO":("Norvège","NOR"),  # Europe centrale/nord (1)
 "DA":("Danemark","DNK"),"FI":("Finlande","FIN"),"PL":("Pologne","POL"),"GR":("Grèce","GRC"),  # Europe centrale/nord (2)
 "EZ":("Tchéquie","CZE"),"HU":("Hongrie","HUN"),"RO":("Roumanie","ROU"),"BU":("Bulgarie","BGR"),  # Europe de l'Est (1)
 "HR":("Croatie","HRV"),"RI":("Serbie","SRB"),"RS":("Russie","RUS"),"UP":("Ukraine","UKR"),  # Europe de l'Est (2)
 "BO":("Biélorussie","BLR"),"TU":("Turquie","TUR"),"CY":("Chypre","CYP"),"IS":("Israël","ISR"),  # Biélorussie, Turquie, Chypre, Israël
 "IR":("Iran","IRN"),"IZ":("Irak","IRQ"),"SY":("Syrie","SYR"),"LE":("Liban","LBN"),  # Moyen-Orient (1)
 "JO":("Jordanie","JOR"),"SA":("Arabie saoudite","SAU"),"AE":("Émirats","ARE"),"QA":("Qatar","QAT"),  # Moyen-Orient (2)
 "KU":("Koweït","KWT"),"YM":("Yémen","YEM"),"AF":("Afghanistan","AFG"),"PK":("Pakistan","PAK"),  # Koweït, Yémen, Afghanistan, Pakistan
 "MU":("Oman","OMN"),"BA":("Bahreïn","BHR"),"DJ":("Djibouti","DJI"),  # Oman, Bahreïn, Djibouti
 "IN":("Inde","IND"),"BG":("Bangladesh","BGD"),"CE":("Sri Lanka","LKA"),"NP":("Népal","NPL"),  # Asie du Sud
 "CH":("Chine","CHN"),"JA":("Japon","JPN"),"KS":("Corée du Sud","KOR"),"KN":("Corée du Nord","PRK"),  # Asie de l'Est (1)
 "TW":("Taïwan","TWN"),"ID":("Indonésie","IDN"),"RP":("Philippines","PHL"),"VM":("Vietnam","VNM"),  # Asie de l'Est/Sud-Est (2)
 "TH":("Thaïlande","THA"),"MY":("Malaisie","MYS"),"SN":("Singapour","SGP"),"BM":("Myanmar","MMR"),  # Asie du Sud-Est
 "AS":("Australie","AUS"),"NZ":("Nouvelle-Zélande","NZL"),"KZ":("Kazakhstan","KAZ"),  # Océanie + Kazakhstan
 "AJ":("Azerbaïdjan","AZE"),"AM":("Arménie","ARM"),"GG":("Géorgie","GEO"),  # Caucase
 "EG":("Égypte","EGY"),"LY":("Libye","LBY"),"TS":("Tunisie","TUN"),"AG":("Algérie","DZA"),  # Afrique du Nord (1)
 "MO":("Maroc","MAR"),"MR":("Mauritanie","MRT"),  # Afrique du Nord (2)
 "SU":("Soudan","SDN"),"OD":("Soudan du Sud","SSD"),"ET":("Éthiopie","ETH"),  # Afrique de l'Est (1)
 "SO":("Somalie","SOM"),"KE":("Kenya","KEN"),"UG":("Ouganda","UGA"),"TZ":("Tanzanie","TZA"),  # Afrique de l'Est (2)
 "NI":("Nigeria","NGA"),"GH":("Ghana","GHA"),"SF":("Afrique du Sud","ZAF"),"CG":("RD Congo","COD"),  # Afrique subsaharienne (1)
 "ZI":("Zimbabwe","ZWE"),"ML":("Mali","MLI"),"NG":("Niger","NER"),"CD":("Tchad","TCD"),  # Afrique subsaharienne (2)
 "SG":("Sénégal","SEN"),"IV":("Côte d'Ivoire","CIV"),"CM":("Cameroun","CMR"),"AO":("Angola","AGO"),  # Afrique subsaharienne (3)
}
EVENT_LABELS = {  # dictionnaire : code racine CAMEO -> nom en français
    "01": "Déclarations publiques", "02": "Appels", "03": "Intention de coopérer",  # familles 01 à 03
    "04": "Consultations", "05": "Coopération diplomatique", "06": "Coopération matérielle",  # familles 04 à 06
    "07": "Aide", "08": "Concessions", "09": "Enquêtes", "10": "Exigences",  # familles 07 à 10
    "11": "Désapprobation", "12": "Rejet", "13": "Menaces", "14": "Manifestations",  # familles 11 à 14
    "15": "Démonstration de force", "16": "Réduction des relations", "17": "Coercition",  # familles 15 à 17
    "18": "Agressions", "19": "Combats", "20": "Violence de masse"}  # familles 18 à 20
def nm(c):  return NAMES.get(c, (c, None))[0]  # renvoie le nom du pays (ou le code lui-même si inconnu)
def iso(c): return NAMES.get(c, (None, None))[1]  # renvoie le code ISO3 (ou None si inconnu)
def face(t): return "😄" if t > 1 else "🙂" if t > 0 else "😐" if t > -1 else "😟" if t > -3 else "😡"  # emoji selon le ton
def to_date(s): return pd.to_datetime(s, format="%Y%m%d")  # convertit "20261209" en vraie date

# ---------- data (Supabase) ----------
@st.cache_resource  # garde le client en mémoire (créé une seule fois)
def get_client():  # fonction qui crée la connexion Supabase
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])  # URL et clé publique lues dans les secrets Streamlit

@st.cache_data(ttl=300)  # garde le résultat 5 minutes (300 s) pour éviter de relire la base
def fetch(table):  # lit toute une table Supabase qui a les colonnes day et country_code
    c, rows, i = get_client(), [], 0  # client, liste des lignes, position de départ
    while True:  # boucle : Supabase renvoie au maximum 1000 lignes par requête
        r = (c.table(table).select("*").order("day").order("country_code")  # toutes les colonnes, triées par jour puis pays
             .range(i, i + 999).execute().data)  # on demande les lignes i à i+999
        rows += r  # on ajoute ce lot à la liste
        if len(r) < 1000:  # si le lot est incomplet, c'était le dernier
            break  # on sort de la boucle
        i += 1000  # sinon on passe au lot suivant
    return pd.DataFrame(rows)  # on renvoie un DataFrame pandas

@st.cache_data(ttl=120)  # NOUVEAU : cache de 2 minutes seulement, car le mood live change toutes les 15 min
def fetch_live():  # NOUVEAU : lit la table mood_live (une ligne par pays, pas de colonne day)
    r = (get_client().table("mood_live").select("*").order("country_code")  # toutes les colonnes, triées par pays
         .range(0, 999).execute().data)  # 220 pays environ : un seul lot suffit
    return pd.DataFrame(r)  # on renvoie un DataFrame pandas

@st.cache_data(ttl=120)  # cache de 2 minutes, comme le mood live
def fetch_paged(table, order_cols):  # lit une table de plus de 1000 lignes (limite de Supabase par requête)
    try:  # si la table n'existe pas encore, on ne plante pas l'application
        c, rows, i = get_client(), [], 0  # client, liste des lignes, position de départ
        while True:  # boucle sur les lots de 1000 lignes
            q = c.table(table).select("*")  # toutes les colonnes de la table
            for col in order_cols:  # on trie sur la clé complète pour que la pagination reste stable
                q = q.order(col)  # ajoute un tri par colonne
            r = q.range(i, i + 999).execute().data  # lot de 1000 lignes au maximum
            rows += r  # ajoute ce lot à la liste
            if len(r) < 1000:  # si le lot est incomplet, c'était le dernier
                break  # on sort de la boucle
            i += 1000  # sinon on passe au lot suivant
        return pd.DataFrame(rows)  # renvoie un DataFrame pandas
    except Exception:  # table absente ou erreur réseau
        return pd.DataFrame()  # renvoie un tableau vide

mood, pred = fetch("mood_daily"), fetch("predictions")  # table des moods et table des prédictions
live = fetch_live()  # NOUVEAU : table du mood live
causes = fetch_paged("mood_causes", ("scope", "country_code", "event_root"))  # NOUVEAU : causes (familles d'événements) par pays
arts = fetch_paged("mood_articles", ("scope", "country_code", "kind", "rank"))  # NOUVEAU : articles les plus négatifs et positifs
for d in (mood, pred, live):  # même traitement pour les trois tables
    if not d.empty:  # on saute une table vide (par exemple mood_live pas encore remplie)
        d["name"] = d["country_code"].map(nm)  # ajoute le nom du pays
        d["iso3"] = d["country_code"].map(iso)  # ajoute le code ISO3 (pour la carte)
last_day = mood["day"].max()  # dernier jour disponible dans les données

# ---------- fonctions de la carte (utilisées par le Live et par le jour choisi) ----------
def prepare(t_all):  # NOUVEAU : sépare les pays fiables, le Maghreb et les pays à données insuffisantes
    fiable = t_all.n_articles >= min_art  # True si le pays a assez d'articles
    maghreb_on = t_all.country_code.isin(MAGHREB) & show_maghreb  # True si pays du Maghreb et option activée
    t = t_all[fiable]  # pays fiables seulement : sert aux métriques et aux tops
    t_map = t_all[fiable | maghreb_on].copy()  # pays colorés sur la carte = fiables + Maghreb
    t_map["fiabilite"] = t_map.n_articles.apply(lambda n: "✅ fiable" if n >= min_art else "⚠️ data 9lila")  # étiquette au survol
    t_low = t_all[~(fiable | maghreb_on)].dropna(subset=["iso3"])  # pays à données insuffisantes, dessinés en gris
    return t, t_map, t_low  # on renvoie les trois tableaux

def build_map(t_map, t_low):  # NOUVEAU : construit la carte du monde (couleurs + gris + emojis)
    fig = px.choropleth(t_map.dropna(subset=["iso3"]), locations="iso3", color="avg_tone",  # carte colorée selon le ton
                        hover_name="name",  # nom du pays en titre du survol
                        hover_data={"n_articles": True, "avg_tone": ":.2f", "fiabilite": True, "iso3": False},  # infos au survol
                        color_continuous_scale="RdYlGn", range_color=(-5, 5),  # échelle rouge-jaune-vert de -5 à +5
                        labels={"avg_tone": "Mood", "n_articles": "Articles", "fiabilite": "Fiabilité"})  # libellés lisibles
    if not t_low.empty:  # s'il y a des pays à données insuffisantes
        fig.add_trace(go.Choropleth(  # on ajoute une couche grise par-dessus
            locations=t_low["iso3"], z=[0] * len(t_low),  # pays concernés, valeur fictive (même couleur pour tous)
            colorscale=[[0, "#6b7280"], [1, "#6b7280"]], showscale=False,  # gris uniforme, sans barre de couleur
            text=t_low["name"], customdata=t_low["n_articles"],  # nom et nombre d'articles pour le survol
            hovertemplate="%{text}<br>⚠️ données insuffisantes (%{customdata} articles)<extra></extra>"))  # texte du survol
    if show_emoji:  # NOUVEAU : si l'option emojis est activée
        e = t_map.dropna(subset=["iso3"])  # pays colorés qui ont un code ISO3
        fig.add_trace(go.Scattergeo(  # couche de texte posée au centre de chaque pays
            locations=e["iso3"], locationmode="ISO-3",  # position donnée par le code ISO3
            text=e["avg_tone"].map(face), mode="text",  # le texte est l'emoji correspondant au ton
            textfont=dict(size=15), hoverinfo="skip", showlegend=False))  # taille, pas de survol propre, pas de légende
    fig.update_layout(template=tpl, height=520, margin=dict(l=0, r=0, t=10, b=0),  # thème, hauteur, marges
                      paper_bgcolor="rgba(0,0,0,0)",  # fond transparent
                      geo=dict(bgcolor="rgba(0,0,0,0)", showframe=False, projection_type="natural earth"))  # options de la carte
    return fig  # on renvoie la figure

def overview(t_all, key):  # NOUVEAU : affiche métriques + carte + tops pour un tableau "un pays par ligne"
    t, t_map, t_low = prepare(t_all)  # sépare fiables / Maghreb / gris
    if t.empty:  # si aucun pays fiable
        st.warning("Ma famech pays b articles kafya. Na9es el slider fel sidebar 👈")  # message d'aide
        return  # on s'arrête ici
    world = (t.avg_tone * t.n_articles).sum() / t.n_articles.sum()  # mood mondial pondéré par le nombre d'articles
    worst, best = t.loc[t.avg_tone.idxmin()], t.loc[t.avg_tone.idxmax()]  # pays le plus négatif et le plus positif
    c1, c2, c3, c4 = st.columns(4)  # quatre colonnes de métriques
    c1.metric(f"{face(world)} Mood 3alami", f"{world:.2f}")  # mood mondial
    c2.metric("🔴 Ab3ad blad", worst["name"], f"{worst.avg_tone:.2f}")  # pays le plus négatif
    c3.metric("🟢 A7sen blad", best["name"], f"{best.avg_tone:.2f}")  # pays le plus positif
    c4.metric("🌐 Pays 3andhom data", len(t))  # nombre de pays fiables
    st.plotly_chart(build_map(t_map, t_low), use_container_width=True, key=f"map_{key}")  # affiche la carte (clé unique par onglet)
    if show_maghreb:  # si l'option Maghreb est activée
        st.caption("🌍 Maghreb affiché même avec peu d'articles : ⚠️ = mood instable. Gris = données insuffisantes.")  # explication
    l, r = st.columns(2)  # deux colonnes pour les tops
    cols = {"name": "Blad", "avg_tone": "Mood", "n_articles": "Articles"}  # renommage des colonnes affichées
    l.subheader("🔴 A5ayeb 5")  # titre des 5 plus négatifs
    l.dataframe(t.nsmallest(5, "avg_tone")[list(cols)].rename(columns=cols), hide_index=True, use_container_width=True)  # tableau des 5 pires
    r.subheader("🟢 A7sen 5")  # titre des 5 plus positifs
    r.dataframe(t.nlargest(5, "avg_tone")[list(cols)].rename(columns=cols), hide_index=True, use_container_width=True)  # tableau des 5 meilleurs

def show_articles(container, d):  # NOUVEAU : affiche un tableau d'articles avec lien cliquable
    d = d.sort_values("rank").copy()  # classe les articles par rang (1 = le plus extrême)
    d["famille"] = d["event_root"].map(lambda r: EVENT_LABELS.get(r, "Autre"))  # nom lisible de la famille dominante
    d["acteurs"] = d["actor1"].fillna("?") + " → " + d["actor2"].fillna("?")  # acteurs de l'article, "?" si inconnu
    d = d[["tone", "famille", "acteurs", "url"]].rename(columns={"tone": "Ton", "famille": "Famille", "acteurs": "Acteurs", "url": "Lien"})  # noms lisibles
    container.dataframe(d.round(2), hide_index=True, use_container_width=True,  # affiche le tableau
                        column_config={"Lien": st.column_config.LinkColumn("Lien")})  # la colonne Lien devient cliquable

st.title("🌍 World Mood Monitor")  # grand titre de la page
st.caption(f"📅 Dernier nhar complet: {to_date(last_day):%d %B %Y} · 🗂️ {len(mood):,} lignes · "  # première partie de la légende
           f"🌐 {mood['country_code'].nunique()} pays")  # nombre de pays distincts

tab0, tab1, tab2, tab3, tab4 = st.tabs(["🔴 Live", "🌍 El 3alem", "🔎 Blad wa7ed", "🔮 Prédiction", "🚨 Alertes"])  # création des 5 onglets

# ---------- TAB 0: live (dernières 24 heures) ----------
with tab0:  # NOUVEAU : contenu de l'onglet Live
    if live.empty:  # si la table mood_live est vide ou illisible
        st.warning("Ma famech data live lyoum. Lanci el cellule el live fel notebook.")  # message d'aide
    else:  # sinon on affiche le live
        upd = pd.to_datetime(live["updated_at"].max(), utc=True)  # heure de la dernière mise à jour (UTC)
        upd_tn = upd.tz_convert("Africa/Tunis")  # même heure convertie en heure de Tunis
        age = int((pd.Timestamp.now(tz="UTC") - upd).total_seconds() // 60)  # ancienneté de la mise à jour en minutes
        w_end = pd.to_datetime(live["window_end"].iloc[0], format="%Y%m%d%H%M%S")  # fin de la fenêtre de 24 h (UTC)
        h1, h2 = st.columns([4, 1])  # une grande colonne de texte et une petite pour le bouton
        h1.subheader("🔴 Mood live · dernières 24 heures")  # titre de l'onglet
        if h2.button("🔄 Actualiser"):  # bouton pour recharger les données maintenant
            st.cache_data.clear()  # vide le cache pour forcer une nouvelle lecture
            st.rerun()  # relance la page
        st.caption(f"🕒 Mise à jour : {upd_tn:%d/%m %H:%M} (Tunis) · {upd:%H:%M} UTC · il y a {age} min · "  # heure de mise à jour et ancienneté
                   f"fenêtre jusqu'à {w_end:%d/%m %H:%M} UTC")  # fin de la fenêtre
        overview(live, "live")  # affiche métriques, carte et tops du mood live
        st.subheader("🌍 Maghreb · live")  # titre du tableau Maghreb
        mg = live[live.country_code.isin(MAGHREB)].copy()  # lignes live des pays du Maghreb
        mg["emoji"] = mg["avg_tone"].map(face)  # emoji selon le ton
        mg["fiabilite"] = mg["n_articles"].apply(lambda n: "✅ fiable" if n >= min_art else "⚠️ data 9lila")  # fiabilité selon le seuil
        mg = mg.sort_values("avg_tone")[["emoji", "name", "avg_tone", "n_articles", "fiabilite"]]  # colonnes affichées, du plus négatif au plus positif
        mg.columns = ["", "Blad", "Mood live", "Articles", "Fiabilité"]  # noms lisibles des colonnes
        st.dataframe(mg.round(2), hide_index=True, use_container_width=True)  # tableau du Maghreb
        st.caption("Le live est calculé sur une fenêtre glissante de 24 h : il change à chaque mise à jour des données GDELT (toutes les 15 min).")  # explication
        st.subheader("🔎 Chneya sabbeb el mood? · explication")  # NOUVEAU : titre de la section explication
        lc = causes[causes.scope == "live"] if not causes.empty else causes  # causes du périmètre live
        la = arts[arts.scope == "live"] if not arts.empty else arts  # articles du périmètre live
        if lc.empty or la.empty:  # si les tables causes/articles sont vides ou absentes
            st.info("Ma famech explications lyoum. Lanci el cellule eli tahseb el causes fel notebook.")  # message d'aide
        else:  # sinon on affiche l'explication
            moy_live = live.set_index("country_code")["n_articles"]  # nombre d'articles live par pays
            codes = list(live.sort_values("name")["country_code"])  # codes des pays triés par nom
            idx = codes.index("TS") if "TS" in codes else 0  # pays sélectionné par défaut : Tunisie si présente
            cc = st.selectbox("🏳️ Khtar blad", codes, index=idx, key="exp_country",  # menu déroulant des pays
                              format_func=lambda c: nm(c) + (" ⚠️" if moy_live.get(c, 0) < min_art else ""))  # ⚠️ si peu d'articles
            row = live[live.country_code == cc].iloc[0]  # ligne live du pays choisi
            cz = lc[lc.country_code == cc].copy()  # causes de ce pays
            if cz.empty:  # si aucune cause n'est disponible pour ce pays
                st.info("Ma famech causes l hedha el blad.")  # message d'information
            else:  # sinon on affiche les causes et les articles
                dom = cz.loc[cz.contribution.idxmin()] if row.avg_tone < 0 else cz.loc[cz.contribution.idxmax()]  # famille qui pèse le plus dans le sens du mood
                st.markdown(f"**{face(row.avg_tone)} {nm(cc)}** : mood live **{row.avg_tone:.2f}** sur {int(row.n_articles)} articles. "  # phrase de synthèse (début)
                            f"Famille la plus lourde : **{dom.event_label}** ({dom.share:.0%} des articles, ton moyen {dom.avg_tone:.2f}).")  # phrase de synthèse (fin)
                if row.n_articles < min_art:  # si le pays a peu d'articles
                    st.warning(f"⚠️ Seulement {int(row.n_articles)} articles : l'explication est peu fiable (un seul article peut tout changer).")  # avertissement
                cz["sens"] = cz["contribution"].apply(lambda v: "négatif" if v < 0 else "positif")  # signe de la contribution
                top = cz.reindex(cz["contribution"].abs().sort_values(ascending=False).index).head(8)  # les 8 familles qui pèsent le plus
                top = top.sort_values("contribution")  # tri pour l'affichage du graphique
                fb = px.bar(top, x="contribution", y="event_label", orientation="h", color="sens",  # barres horizontales par famille
                            color_discrete_map={"négatif": "#ef4444", "positif": "#22c55e"},  # rouge = négatif, vert = positif
                            hover_data={"n_articles": True, "share": ":.0%", "avg_tone": ":.2f", "sens": False},  # infos au survol
                            labels={"contribution": "Contribution au mood", "event_label": "", "n_articles": "Articles", "share": "Part", "avg_tone": "Ton moyen"})  # libellés
                fb.update_layout(template=tpl, height=340, paper_bgcolor="rgba(0,0,0,0)", margin=dict(l=0, r=0, t=10, b=0), legend_title_text="")  # style du graphique
                st.plotly_chart(fb, use_container_width=True, key="exp_bar")  # affiche le graphique des causes
                cn, cp = st.columns(2)  # deux colonnes : articles négatifs et positifs
                cn.markdown("**🔴 Articles eli yjarrou lel ta7t**")  # titre des articles négatifs
                show_articles(cn, la[(la.country_code == cc) & (la.kind == "neg")])  # tableau des articles les plus négatifs
                cp.markdown("**🟢 Articles eli yjarrou lel fou9**")  # titre des articles positifs
                show_articles(cp, la[(la.country_code == cc) & (la.kind == "pos")])  # tableau des articles les plus positifs
            st.caption("ℹ️ Explication automatique : un article peut parler de plusieurs familles d'événements, donc les parts dépassent 100 % et les contributions sont approximatives. Le ton décrit la presse, pas la réalité. Corrélation mouch causalité.")  # limites à afficher

# ---------- TAB 1: carte d'un jour complet ----------
with tab1:  # contenu de l'onglet 1
    days = sorted(mood["day"].unique(), reverse=True)  # liste des jours, du plus récent au plus ancien
    day = st.selectbox("📅 Nhar", days, format_func=lambda d: f"{to_date(d):%d %b %Y}")  # menu déroulant des dates
    overview(mood[mood.day == day].copy(), "day")  # affiche métriques, carte et tops du jour choisi

# ---------- TAB 2: blad wa7ed ----------
with tab2:  # contenu de l'onglet 2
    moyenne = mood.groupby("country_code")["n_articles"].mean()  # nombre moyen d'articles par pays
    options = sorted(moyenne.index, key=nm)  # TOUS les pays, triés par nom
    def label(c):  # texte affiché dans le menu
        return nm(c) + (" ⚠️" if moyenne[c] < min_art else "")  # ajoute ⚠️ si le pays est peu couvert
    code = st.selectbox("🏳️ Khtar blad", options, format_func=label)  # menu déroulant des pays
    m = mood[mood.country_code == code].sort_values("day")  # lignes du pays choisi, triées par jour
    now = m.iloc[-1]  # dernière ligne = situation la plus récente
    normal = m["avg_tone"].iloc[:-1].tail(30).mean()  # moyenne "habituelle" sur les 30 jours précédents
    st.subheader(f"{face(now.avg_tone)} {nm(code)} · mood {now.avg_tone:.2f} (3adi: {normal:.2f})")  # titre avec le mood du jour
    if moyenne[code] < min_art:  # avertissement basé sur la moyenne d'articles
        st.info(f"⚠️ Data 9lila: {moyenne[code]:.0f} articles par nhar en moyenne ({int(now.n_articles)} lyoum), el mood ynajem ykoun bruit.")  # message
    f = px.line(m, x=to_date(m["day"]), y="avg_tone", markers=True,  # courbe du mood dans le temps
                labels={"x": "", "avg_tone": "Mood"})  # libellés des axes
    f.add_hline(y=normal, line_dash="dash", annotation_text="3adi")  # ligne pointillée : moyenne habituelle
    f.update_layout(template=tpl, height=380, paper_bgcolor="rgba(0,0,0,0)", margin=dict(l=0, r=0, t=10, b=0))  # style de la courbe
    st.plotly_chart(f, use_container_width=True)  # affiche la courbe
    b = px.bar(m, x=to_date(m["day"]), y="n_articles", labels={"x": "", "n_articles": "Articles"})  # barres : articles par jour
    b.update_layout(template=tpl, height=220, paper_bgcolor="rgba(0,0,0,0)", margin=dict(l=0, r=0, t=10, b=0))  # style des barres
    st.plotly_chart(b, use_container_width=True)  # affiche les barres

# ---------- TAB 3: prédiction ----------
with tab3:  # contenu de l'onglet 3
    bt = pred[pred.kind == "backtest"].copy()  # lignes de test (prédiction vs réel)
    fc = pred[pred.kind == "forecast"].copy()  # lignes de prévision future
    mm = mood.sort_values("day").copy()  # copie des moods triée par jour
    mm["prev"] = mm.groupby("country_code")["avg_tone"].shift(1)  # mood de la veille pour chaque pays (référence)
    bt = bt.merge(mm[["day", "country_code", "prev"]], on=["day", "country_code"], how="left").dropna(subset=["prev"])  # ajoute la référence au backtest
    mae_m = (bt.pred_tone - bt.actual_tone).abs().mean()  # erreur moyenne du modèle (MAE)
    mae_b = (bt.prev - bt.actual_tone).abs().mean()  # erreur moyenne de la référence "demain = aujourd'hui"
    c1, c2, c3 = st.columns(3)  # trois colonnes de métriques
    c1.metric("🤖 Erreur el model (MAE)", f"{mae_m:.3f}")  # MAE du modèle
    c2.metric("📏 Baseline (ghodwa = lyoum)", f"{mae_b:.3f}")  # MAE de la référence
    c3.metric("🏆 Ta7assoun", f"{(1 - mae_m / mae_b) * 100:.1f}%")  # amélioration en pourcentage
    st.caption("MAE a9al = a7san. El test: 7 ayem eli el model ma chefhomch fel entraînement.")  # explication

    st.subheader(f"🔮 Tawa99o3 mta3 {to_date(fc['day'].iloc[0]):%d %B %Y}" if len(fc) else "🔮 Tawa99o3")  # titre avec la date prévue
    lastv = mood[mood.day == last_day].set_index("country_code")["avg_tone"]  # mood du dernier jour par pays
    fc["lyoum"] = fc["country_code"].map(lastv)  # mood du dernier jour pour chaque pays prévu
    fc["far9"] = fc["pred_tone"] - fc["lyoum"]  # écart entre prévision et dernier jour
    fc["emoji"] = fc["pred_tone"].map(face)  # emoji selon le mood prévu
    show = fc.sort_values("pred_tone")[["emoji", "name", "lyoum", "pred_tone", "far9"]]  # colonnes à afficher, triées
    show.columns = ["", "Blad", "Mood lyoum", "Mood ghodwa (tawa99o3)", "Far9"]  # noms lisibles des colonnes
    st.dataframe(show.round(2), hide_index=True, use_container_width=True, height=300)  # tableau des prévisions

    absents = sorted([c for c in MAGHREB if c not in set(fc["country_code"])], key=nm)  # pays du Maghreb sans prévision
    if absents:  # s'il y en a
        st.warning("⚠️ Pas de prédiction pour : " + ", ".join(nm(c) for c in absents) +  # liste des pays concernés
                   ". Trop peu d'articles par jour : le mood est du bruit et le modèle ne peut pas l'apprendre.")  # explication honnête

    pc = st.selectbox("📈 Prédiction vs w9e3", sorted(bt.country_code.unique(), key=nm), format_func=nm, key="pc")  # choix du pays pour la courbe
    x = bt[bt.country_code == pc].sort_values("day")  # lignes de test du pays choisi
    g = go.Figure()  # figure plotly vide
    g.add_scatter(x=to_date(x["day"]), y=x["actual_tone"], name="W9e3", mode="lines+markers")  # courbe du mood réel
    g.add_scatter(x=to_date(x["day"]), y=x["pred_tone"], name="Prédiction", mode="lines+markers", line=dict(dash="dash"))  # courbe prédite en pointillés
    g.update_layout(template=tpl, height=340, paper_bgcolor="rgba(0,0,0,0)", margin=dict(l=0, r=0, t=10, b=0))  # style du graphique
    st.plotly_chart(g, use_container_width=True)  # affiche le graphique
    st.info("ℹ️ Hedha tawa99o3 mta3 mood **el média**, mouch el w9e3. Corrélation mouch causalité.")  # rappel : média, pas réalité

# ---------- TAB 4: alertes ----------
with tab4:  # contenu de l'onglet 4
    rows = []  # liste qui va contenir une ligne par pays en alerte potentielle
    for c, g in mood.sort_values("day").groupby("country_code"):  # on parcourt chaque pays
        if g["day"].iloc[-1] != last_day or g["n_articles"].iloc[-1] < min_art or len(g) < 10:  # on saute les pays sans data récente, trop peu couverts ou trop courts
            continue  # passe au pays suivant
        base = g["avg_tone"].iloc[:-1].tail(30).mean()  # moyenne des 30 jours précédents
        rows.append({"Blad": nm(c), "Mood lyoum": g["avg_tone"].iloc[-1], "3adi": base,  # nom, mood du jour, moyenne habituelle
                     "Far9": g["avg_tone"].iloc[-1] - base, "Articles": int(g["n_articles"].iloc[-1])})  # écart et nombre d'articles
    a = pd.DataFrame(rows)  # transforme la liste en tableau
    if a.empty:  # si aucun pays n'est exploitable
        st.info("Ma famech data kafya.")  # message d'information
    else:  # sinon on affiche les alertes
        l, r = st.columns(2)  # deux colonnes : baisses et hausses
        l.subheader("🚨 Hbout fja2i")  # titre des baisses brutales
        l.dataframe(a[a.Far9 <= -1].sort_values("Far9").round(2), hide_index=True, use_container_width=True)  # écart <= -1
        r.subheader("🌞 Tla3 fja2i")  # titre des hausses brutales
        r.dataframe(a[a.Far9 >= 1].sort_values("Far9", ascending=False).round(2), hide_index=True, use_container_width=True)  # écart >= +1
        st.caption("Alerte = mood lyoum b far9 ≥ 1 m3a el moyenne mta3 e5er 30 nhar.")  # explication de la règle