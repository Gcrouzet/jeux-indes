"""Fabrique index.html : les jeux indés Steam qui viennent de quitter l'accès anticipé."""
import html, json, re, sys, time, urllib.parse, urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

JOURS_VERIFIES = 7     # sorties réexaminées à chaque passage
JOURS_AFFICHES = 30    # durée de présence sur le site
DONNEES = Path("jeux.json")
AUJOURDHUI = datetime.now(ZoneInfo("Europe/Paris")).date()


def lire(url, essais=4):
    for i in range(essais):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                resultat = json.load(r)
            time.sleep(1.5)  # on reste poli avec Steam
            return resultat
        except Exception as e:
            if i == essais - 1:
                raise
            print("Nouvel essai :", e)
            time.sleep(30 * (i + 1))


def date_steam(texte):
    for forme in ("%d %b, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(texte.strip(), forme).date()
        except ValueError:
            pass
    return None


def sorties_recentes(depuis):
    """Jeux au tag Indé (492) sortis depuis la date donnée."""
    trouves, debut = {}, 0
    while debut < 3000:
        page = lire("https://store.steampowered.com/search/results/?" + urllib.parse.urlencode({
            "sort_by": "Released_DESC", "tags": 492, "category1": 998,
            "infinite": 1, "start": debut, "count": 100, "l": "english", "cc": "fr"}))
        blocs = page.get("results_html", "").split("<a ")[1:]
        dates = []
        for bloc in blocs:
            appid = re.search(r'data-ds-appid="(\d+)"', bloc)
            sortie = re.search(r'search_released[^>]*>([^<]*)<', bloc)
            jour = date_steam(sortie.group(1)) if sortie else None
            if appid and jour:
                dates.append(jour)
                if depuis <= jour <= AUJOURDHUI:
                    trouves[appid.group(1)] = jour
        if not blocs or (dates and max(dates) < depuis):
            break
        if debut == 0 and not dates:
            sys.exit("Format de la recherche Steam non reconnu : site laissé tel quel.")
        debut += 100
    return trouves


def a_ete_en_acces_anticipe(appid):
    """Vrai si au moins un avis a été écrit pendant l'accès anticipé."""
    curseur = "*"
    for _ in range(10):
        page = lire(f"https://store.steampowered.com/appreviews/{appid}?" + urllib.parse.urlencode({
            "json": 1, "filter": "recent", "language": "all", "purchase_type": "all",
            "num_per_page": 100, "cursor": curseur}))
        avis = page.get("reviews", [])
        if any(a.get("written_during_early_access") for a in avis):
            return True
        suivant = page.get("cursor")
        if len(avis) < 100 or not suivant or suivant == curseur:
            break
        curseur = suivant
    return False


def fiche(appid, jour):
    rep = lire(f"https://store.steampowered.com/api/appdetails?appids={appid}&l=french&cc=fr")
    infos = (rep or {}).get(str(appid), {})
    if not infos.get("success"):
        return None
    d = infos["data"]
    genres = d.get("genres", [])
    if d.get("type") != "game" or any(str(g["id"]) == "70" for g in genres):  # 70 = accès anticipé
        return None
    return {"nom": d["name"], "image": d.get("header_image", ""),
            "resume": html.unescape(d.get("short_description", "")),
            "prix": "Gratuit" if d.get("is_free") else d.get("price_overview", {}).get("final_formatted", ""),
            "genres": [g["description"] for g in genres if str(g["id"]) != "23"][:3],
            "date": jour.isoformat()}


MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()


def en_francais(d):
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def page_html(jeux):
    e = html.escape
    par_jour = {}
    for appid, j in jeux.items():
        par_jour.setdefault(j["date"], []).append((appid, j))
    sections = ""
    if AUJOURDHUI.isoformat() not in par_jour:
        sections += "<p>Aucune sortie 1.0 repérée pour aujourd'hui pour le moment.</p>"
    for jour in sorted(par_jour, reverse=True):
        cartes = "".join(
            f'<a class="jeu" href="https://store.steampowered.com/app/{a}/" target="_blank" rel="noopener">'
            f'<img src="{e(j["image"])}" alt="{e(j["nom"])}" loading="lazy">'
            f'<div><h3>{e(j["nom"])}</h3><p>{e(j["resume"])}</p>'
            f'<small>{e(" · ".join(j["genres"]))}</small><strong>{e(j["prix"])}</strong></div></a>'
            for a, j in sorted(par_jour[jour], key=lambda x: x[1]["nom"].lower()))
        sections += f'<h2>{en_francais(date.fromisoformat(jour))}</h2><div class="grille">{cartes}</div>'
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sorties 1.0 indés</title>
<style>
body{{margin:0 auto;max-width:1100px;padding:20px;background:#10141c;color:#e6e9ef;font-family:system-ui,sans-serif}}
h1{{margin-bottom:4px}} h2{{margin-top:36px;border-bottom:1px solid #2b3342;padding-bottom:8px}}
.grille{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px}}
.jeu{{background:#1a2030;border-radius:10px;overflow:hidden;color:inherit;text-decoration:none}}
.jeu:hover{{outline:2px solid #66c0f4}} img{{width:100%;display:block;aspect-ratio:460/215;object-fit:cover}}
.jeu div{{padding:12px}} h3{{margin:0 0 6px}} p{{font-size:14px;color:#b7bfcc}}
small{{display:block;color:#8b95a7}} strong{{display:block;margin-top:8px;color:#a4d007}}
</style></head><body>
<h1>Jeux indés : de l'accès anticipé à la 1.0</h1>
<small>Mis à jour le {en_francais(AUJOURDHUI)} · données et images : Steam</small>
{sections}
</body></html>"""


def main():
    jeux = json.loads(DONNEES.read_text(encoding="utf-8")) if DONNEES.exists() else {}
    jours = JOURS_VERIFIES if DONNEES.exists() else JOURS_AFFICHES
    sorties = sorties_recentes(AUJOURDHUI - timedelta(days=jours))
    print(len(sorties), "sorties indés à examiner")
    for appid, jour in sorties.items():
        if appid in jeux:
            continue
        try:
            if a_ete_en_acces_anticipe(appid):
                f = fiche(appid, jour)
                if f:
                    jeux[appid] = f
                    print("1.0 :", f["nom"])
        except Exception as e:
            print("Jeu ignoré cette fois :", appid, e)
    limite = (AUJOURDHUI - timedelta(days=JOURS_AFFICHES)).isoformat()
    jeux = {a: j for a, j in jeux.items() if j["date"] >= limite}
    DONNEES.write_text(json.dumps(jeux, ensure_ascii=False, indent=1), encoding="utf-8")
    Path("index.html").write_text(page_html(jeux), encoding="utf-8")
    print(len(jeux), "jeux sur le site")


if __name__ == "__main__":
    main()
