import os  # accès aux variables d'environnement et aux dossiers
import sys  # permet d'arrêter le script avec un code d'erreur
import time  # pause entre deux essais de téléchargement
import urllib.request  # téléchargement des fichiers GDELT
from datetime import datetime, timedelta, timezone  # dates et heures (GDELT publie en UTC)
from concurrent.futures import ThreadPoolExecutor  # télécharge plusieurs fichiers en même temps

import pandas as pd  # manipulation de tableaux (équivalent du DataFrame Spark)

BASE_URL = os.environ.get("GDELT_BASE_URL", "http://data.gdeltproject.org/gdeltv2")  # adresse des fichiers GDELT 2.0
TMP = os.environ.get("GDELT_TMP", "/tmp/gdelt")  # dossier temporaire du runner GitHub
DRY_RUN = os.environ.get("DRY_RUN") == "1"  # si DRY_RUN=1 : on calcule mais on n'envoie rien à Supabase
N_SLOTS = 96  # 96 fichiers de 15 minutes = fenêtre de 24 heures
MIN_FILES = 80  # en dessous, la fenêtre est trop incomplète : on n'écrase pas les données
os.makedirs(TMP, exist_ok=True)  # crée le dossier temporaire s'il n'existe pas

LABELS = {  # code racine CAMEO -> nom lisible (identique au notebook)
    "01": "Déclarations publiques", "02": "Appels", "03": "Intention de coopérer",
    "04": "Consultations", "05": "Coopération diplomatique", "06": "Coopération matérielle",
    "07": "Aide", "08": "Concessions", "09": "Enquêtes", "10": "Exigences",
    "11": "Désapprobation", "12": "Rejet", "13": "Menaces", "14": "Manifestations",
    "15": "Démonstration de force", "16": "Réduction des relations", "17": "Coercition",
    "18": "Agressions", "19": "Combats", "20": "Violence de masse"}

# ---------- 1) créneaux à télécharger ----------
now_utc = datetime.now(timezone.utc).replace(tzinfo=None)  # heure actuelle UTC sans fuseau
last_slot = now_utc.replace(minute=(now_utc.minute // 15) * 15, second=0, microsecond=0)  # dernier créneau de 15 min déjà commencé
slots = [last_slot - timedelta(minutes=15 * i) for i in range(N_SLOTS + 2)]  # 98 créneaux : 2 de marge car les plus récents peuvent manquer
ids = [s.strftime("%Y%m%d%H%M%S") for s in slots]  # identifiants au format AAAAMMJJHHMMSS

def download(file_id):  # télécharge un fichier zip, renvoie son chemin ou None
    path = f"{TMP}/{file_id}.export.CSV.zip"  # chemin local du zip
    if os.path.exists(path):  # déjà présent
        return path  # rien à refaire
    url = f"{BASE_URL}/{file_id}.export.CSV.zip"  # adresse du fichier chez GDELT
    for attempt in range(2):  # deux essais maximum
        try:  # on essaie sans arrêter le script
            with urllib.request.urlopen(url, timeout=60) as r, open(path, "wb") as f:  # ouvre l'URL et le fichier local
                f.write(r.read())  # écrit le contenu du zip
            return path  # succès
        except Exception:  # fichier absent (pas encore publié) ou erreur réseau
            time.sleep(1)  # petite pause avant le second essai
    return None  # échec

with ThreadPoolExecutor(max_workers=16) as ex:  # 16 téléchargements en parallèle
    paths = list(ex.map(download, ids))  # télécharge tous les créneaux

ok = [(i, p) for i, p in zip(ids, paths) if p]  # créneaux réellement disponibles
if not ok:  # aucun fichier : GDELT inaccessible
    sys.exit("Aucun fichier GDELT disponible")  # arrêt avec erreur
window_end = max(i for i, _ in ok)  # fin de fenêtre = fichier le plus récent disponible
end_dt = datetime.strptime(window_end, "%Y%m%d%H%M%S")  # même chose en objet datetime
window_start = (end_dt - timedelta(minutes=15 * (N_SLOTS - 1))).strftime("%Y%m%d%H%M%S")  # début de fenêtre : 95 créneaux avant la fin
files = [p for i, p in ok if window_start <= i <= window_end]  # fichiers qui tombent dans la fenêtre
print("Fenêtre UTC :", window_start, "->", window_end, "|", len(files), "fichiers")  # résumé
if len(files) < MIN_FILES:  # fenêtre trop incomplète
    sys.exit(f"Seulement {len(files)} fichiers sur {N_SLOTS} : on n'écrase pas les données")  # arrêt avec erreur

# ---------- 2) lecture et nettoyage ----------
COLS = {0: "GLOBALEVENTID", 6: "actor1", 16: "actor2", 26: "EventCode", 34: "AvgTone", 53: "cc", 60: "SOURCEURL"}  # colonnes utiles (index GDELT 2.0)
parts = [pd.read_csv(p, sep="\t", header=None, usecols=list(COLS), dtype=str, compression="zip",  # lit chaque zip sans le décompresser
                     on_bad_lines="skip") for p in files]  # ignore les lignes mal formées
ev = pd.concat(parts, ignore_index=True).rename(columns=COLS)  # un seul tableau avec les bons noms
ev["AvgTone"] = pd.to_numeric(ev["AvgTone"], errors="coerce")  # ton en nombre décimal
ev = ev.dropna(subset=["cc", "AvgTone", "SOURCEURL"]).drop_duplicates("GLOBALEVENTID")  # retire lignes incomplètes et doublons
ev["root"] = ev["EventCode"].str[:2]  # famille d'événement : 2 premiers chiffres du code CAMEO
print(len(ev), "événements après nettoyage")  # taille du tableau

# ---------- 3) mood live ----------
articles = ev.groupby(["cc", "SOURCEURL"], as_index=False)["AvgTone"].mean().rename(columns={"AvgTone": "tone"})  # une ligne par article et par pays
live = articles.groupby("cc").agg(  # une ligne par pays
    n_articles=("tone", "size"),  # nombre d'articles distincts
    avg_tone=("tone", "mean"),  # ton moyen par article
    nb_pos=("tone", lambda s: int((s > 1).sum())),  # articles positifs
    nb_neg=("tone", lambda s: int((s < -1).sum()))).reset_index()  # articles négatifs
live["mood_ratio"] = (live["nb_pos"] - live["nb_neg"]) / live["n_articles"]  # ratio entre -1 et +1

# ---------- 4) causes : famille d'événements par pays ----------
ev_root = ev[ev["root"].str.fullmatch(r"[0-9]{2}", na=False)]  # garde les familles valides (deux chiffres)
art_root = ev_root.groupby(["cc", "SOURCEURL", "root"], as_index=False).agg(  # une ligne par article, pays et famille
    tone=("AvgTone", "mean"), n_ev=("AvgTone", "size"))  # ton et nombre d'événements
total = articles.groupby("cc").size().rename("total").reset_index()  # nombre total d'articles par pays
causes = art_root.groupby(["cc", "root"], as_index=False).agg(  # une ligne par pays et famille
    n_articles=("tone", "size"), avg_tone=("tone", "mean")).merge(total, on="cc")  # articles, ton moyen, total du pays
causes["share"] = causes["n_articles"] / causes["total"]  # part des articles du pays
causes["contribution"] = causes["share"] * causes["avg_tone"]  # contribution au mood = part x ton

# ---------- 5) articles les plus négatifs / positifs ----------
dom = (art_root.sort_values("n_ev", ascending=False).drop_duplicates(["cc", "SOURCEURL"])  # famille dominante de chaque article
       [["cc", "SOURCEURL", "root"]].rename(columns={"root": "event_root"}))  # colonnes utiles
actors = ev.groupby(["cc", "SOURCEURL"], as_index=False).agg(  # acteurs de chaque article
    actor1=("actor1", "first"), actor2=("actor2", "first"))  # premier acteur non vide
art_full = articles.merge(dom, on=["cc", "SOURCEURL"], how="left").merge(actors, on=["cc", "SOURCEURL"], how="left")  # article + famille + acteurs
neg = art_full[art_full["tone"] < 0].sort_values("tone", ascending=True).groupby("cc").head(5).copy()  # 5 plus négatifs par pays
neg["kind"] = "neg"  # type
pos = art_full[art_full["tone"] > 0].sort_values("tone", ascending=False).groupby("cc").head(5).copy()  # 5 plus positifs par pays
pos["kind"] = "pos"  # type
top = pd.concat([neg, pos], ignore_index=True)  # un seul tableau
top["rank"] = top.groupby(["cc", "kind"]).cumcount() + 1  # rang 1 à 5 dans chaque pays et type

# ---------- 6) lignes à envoyer ----------
def clean(v):  # remplace NaN par None (JSON n'accepte pas NaN)
    return None if pd.isna(v) else v  # None si valeur manquante

now_iso = datetime.now(timezone.utc).isoformat()  # heure de la mise à jour
rows_live = [{"country_code": r.cc, "n_articles": int(r.n_articles), "avg_tone": float(r.avg_tone),  # pays, articles, mood
              "nb_pos": int(r.nb_pos), "nb_neg": int(r.nb_neg), "mood_ratio": float(r.mood_ratio),  # positifs, négatifs, ratio
              "window_start": window_start, "window_end": window_end, "updated_at": now_iso}  # fenêtre et heure
             for r in live.itertuples()]  # une ligne par pays
rows_causes = [{"scope": "live", "country_code": r.cc, "event_root": r.root,  # périmètre, pays, famille
                "event_label": LABELS.get(r.root, "Autre"),  # nom lisible
                "n_articles": int(r.n_articles), "share": float(r.share),  # articles et part
                "avg_tone": float(r.avg_tone), "contribution": float(r.contribution),  # ton et contribution
                "updated_at": now_iso} for r in causes.itertuples()]  # heure de mise à jour
rows_articles = [{"scope": "live", "country_code": r.cc, "kind": r.kind, "rank": int(r.rank),  # périmètre, pays, type, rang
                  "url": r.SOURCEURL, "tone": float(r.tone), "event_root": clean(r.event_root),  # lien, ton, famille
                  "actor1": clean(r.actor1), "actor2": clean(r.actor2), "updated_at": now_iso}  # acteurs, heure
                 for r in top.itertuples()]  # une ligne par article retenu
print(len(rows_live), "pays |", len(rows_causes), "causes |", len(rows_articles), "articles")  # taille de chaque tableau

# ---------- 7) envoi à Supabase ----------
if DRY_RUN:  # mode test : on s'arrête avant l'envoi
    print("DRY_RUN : rien n'est envoyé")  # message
    sys.exit(0)  # fin normale

from supabase import create_client  # connexion Supabase (importé ici pour que DRY_RUN fonctionne sans la bibliothèque)
client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])  # URL et clé secrète lues dans les secrets GitHub

def envoyer(table, rows, conflict):  # envoie des lignes par lots de 500 avec upsert
    for i in range(0, len(rows), 500):  # lot par lot
        client.table(table).upsert(rows[i:i + 500], on_conflict=conflict).execute()  # remplace les lignes existantes

envoyer("mood_live", rows_live, "country_code")  # met à jour le mood live
envoyer("mood_causes", rows_causes, "scope,country_code,event_root")  # met à jour les causes
envoyer("mood_articles", rows_articles, "scope,country_code,kind,rank")  # met à jour les articles
client.table("mood_causes").delete().eq("scope", "live").lt("updated_at", now_iso).execute()  # supprime les anciennes causes
client.table("mood_articles").delete().eq("scope", "live").lt("updated_at", now_iso).execute()  # supprime les anciens articles
print("Live + causes + articles envoyés à Supabase")  # confirmation
