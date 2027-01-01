"""Fabrique un calendrier mensuel des jeux indés Steam en version complète."""
import html, json, re, sys, time, urllib.parse, urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

DEPART = date(2026, 12, 1)        # premier jour du calendrier
DONNEES = Path("sorties.json")    # sorties déjà repérées
AUJOURDHUI = date.today()
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()


def lire(url, essais=7):
    for i in range(essais):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                texte = r.read().decode("utf-8", "replace")
            try:
                resultat = json.loads(texte)
            except ValueError:
                raise ValueError(f"réponse illisible : {texte[:150]!r}")
            time.sleep(3 if "store." in url else 1.5)  # on reste poli avec Steam
            return resultat
        except Exception as e:
            if i == essais - 1:
                raise
            print("Nouvel essai :", urllib.parse.urlparse(url).netloc + urllib.parse.urlparse(url).path, "->", e)
            attente = min(60 * (i + 1), 300)
            print(f"  Pause de {attente} secondes, ne ferme pas la fenêtre...")
            time.sleep(attente)


def date_steam(texte):
    for forme in ("%d %b, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(texte.strip(), forme).date()
        except ValueError:
            pass
    return None


def chercher(criteres, depuis=None, maximum=10000):
    """Parcourt la recherche Steam. Renvoie {appid: fiche} pour les jeux à date précise."""
    trouves, debut = {}, 0
    while debut < maximum:
        page = lire("https://store.steampowered.com/search/results/?" + urllib.parse.urlencode({
            **criteres, "category1": 998, "infinite": 1, "start": debut, "count": 100,
            "l": "english", "cc": "fr"}))
        blocs = page.get("results_html", "").split("<a ")[1:]
        dates = []
        for bloc in blocs:
            appid = re.search(r'data-ds-appid="(\d+)"', bloc)
            nom = re.search(r'class="title">([^<]*)<', bloc)
            sortie = re.search(r'search_released[^>]*>([^<]*)<', bloc)
            image = re.search(r'<img src="([^"]+)"', bloc)
            jour = date_steam(sortie.group(1)) if sortie else None
            if jour:
                dates.append(jour)
            if appid and nom and jour:
                trouves[appid.group(1)] = {
                    "nom": html.unescape(nom.group(1)), "date": jour.isoformat(),
                    "image": html.unescape(image.group(1)) if image else "",
                    "note": "search_review_summary" in bloc}
        print(f"  {debut + len(blocs)} résultats lus")
        if not blocs or (depuis and dates and max(dates) < depuis):
            break
        debut += 100
    return trouves


def a_ete_en_acces_anticipe(appid):
    """Vrai si, parmi les avis les plus utiles, un date de l'accès anticipé."""
    rep = lire("https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/?" + urllib.parse.urlencode({
        "input_json": json.dumps({"appid": int(appid), "filter": 0, "day_range": 365,
                                  "languages": ["all"], "purchase_type": 1, "num_per_page": 100})}), essais=3)
    page = rep.get("response", rep)
    return any(a.get("written_during_early_access") for a in page.get("reviews", []))


def ajouter_grandes_images(jeux):
    """Demande à Steam l'adresse exacte des grandes images, 50 jeux par requête."""
    manquants = [a for a, j in jeux.items() if not j.get("hd")]
    print(f"Grandes images : {len(manquants)} jeux...")
    for i in range(0, len(manquants), 50):
        demande = {"ids": [{"appid": int(a)} for a in manquants[i:i + 50]],
                   "context": {"language": "english", "country_code": "FR"},
                   "data_request": {"include_assets": True}}
        try:
            rep = lire("https://api.steampowered.com/IStoreBrowseService/GetItems/v1/?"
                       + urllib.parse.urlencode({"input_json": json.dumps(demande)}), essais=3)
        except Exception as erreur:
            print("Grandes images indisponibles pour l'instant :", erreur)
            return
        for article in rep.get("response", {}).get("store_items", []):
            a, fichiers = str(article.get("appid")), article.get("assets", {})
            modele = fichiers.get("asset_url_format")
            nom = fichiers.get("header_2x") or fichiers.get("header")
            if a in jeux and modele and nom:
                jeux[a]["hd"] = ("https://shared.akamai.steamstatic.com/store_item_assets/"
                                 + modele.replace("${FILENAME}", nom))


def en_francais(d):
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def page_html(jeux, mois, tous_les_mois):
    e = html.escape
    nom_mois = lambda m: f"{MOIS[int(m[5:]) - 1].capitalize()} {m[:4]}"
    i = tous_les_mois.index(mois)
    prec = f'<a href="{tous_les_mois[i - 1]}.html">« Préc.</a>' if i > 0 else "<i></i>"
    suiv = f'<a href="{tous_les_mois[i + 1]}.html">Suiv. »</a>' if i + 1 < len(tous_les_mois) else "<i></i>"
    par_jour = {}
    for appid, j in jeux.items():
        if j["date"].startswith(mois):
            par_jour.setdefault(j["date"], []).append((appid, j))
    sections = "" if par_jour else "<p>Aucun jeu repéré ce mois-ci pour le moment.</p>"
    for jour in sorted(par_jour):   # le plus récent en bas
        cartes = ""
        for a, j in sorted(par_jour[jour], key=lambda x: x[1]["nom"].lower()):
            grande = j.get("hd") or re.sub(r"capsule_[^./]+\.jpg", "header.jpg", j["image"])
            secours = "this.onerror=null;this.src=this.dataset.petite"
            cartes += (f'<a class="jeu" href="https://store.steampowered.com/app/{a}/" target="_blank" rel="noopener">'
                       f'<img src="{e(grande)}" data-petite="{e(j["image"])}" onerror="{secours}" alt="" loading="lazy">'
                       f'<h3>{e(j["nom"])}</h3></a>')
        d = date.fromisoformat(jour)
        ici = ' class="aujourdhui"' if d == AUJOURDHUI else ""
        sections += f'<section{ici}><h2>{d:%d/%m/%Y}</h2><div class="grille">{cartes}</div></section>'
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Calendrier indé · {nom_mois(mois)}</title>
<style>
body{{margin:0 auto;max-width:1100px;padding:20px;background:#1a1b1d;color:#e8e8e8;font-family:"Open Sans Condensed","Roboto Condensed","Arial Narrow",system-ui,sans-serif}}
h1{{margin:0 0 4px;text-transform:uppercase}} small{{color:#999}}
nav{{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;background:#a00027;border-radius:6px;padding:8px 16px;margin:16px 0 24px;font-weight:bold}}
nav a{{color:inherit;text-decoration:none;font-size:20px}} nav a:last-child{{justify-self:end}}
nav span{{font-size:28px;text-transform:uppercase}}
section{{position:relative;margin-left:8px;padding:0 0 36px 34px;border-left:1px solid #a00027}}
section::before{{content:"";position:absolute;left:-9px;top:10px;width:17px;height:17px;border-radius:50%;background:#a00027}}
h2{{display:inline-block;margin:0 0 6px;padding:2px 10px;background:#a00027;font-size:28px}}
.aujourdhui h2::after{{content:" · aujourd’hui";font-size:18px}}
.grille{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}}
@media(max-width:700px){{.grille{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}
@media(max-width:450px){{.grille{{grid-template-columns:1fr}}}}
.jeu{{position:relative;background:#000;color:inherit;text-decoration:none}}
.jeu img{{width:100%;display:block;aspect-ratio:460/215;object-fit:cover;border-bottom:2px solid #a00027}}
h3{{margin:0;padding:8px 16px;font-size:17px;text-transform:uppercase}}
.jeu:hover h3{{background:#a00027}}
.jeu b{{position:absolute;top:6px;right:6px;background:#a00027;border:1px solid #fff;border-radius:4px;padding:2px 8px;font-size:16px}}
</style></head><body>
<h1>Calendrier des sorties 1.0 indés</h1>
<small>Mis à jour le {en_francais(AUJOURDHUI)} · données et images : Steam</small>
<nav>{prec}<span>{nom_mois(mois)}</span>{suiv}</nav>
{sections}
</body></html>"""


def main():
    sorties = json.loads(DONNEES.read_text(encoding="utf-8")) if DONNEES.exists() else {}
    depuis = max(DEPART, AUJOURDHUI - timedelta(days=21)) if sorties else DEPART

    print("Jeux déjà sortis...")
    par_date = {"sort_by": "Released_DESC"}
    recents = chercher({**par_date, "tags": "492"}, depuis)          # 492 = Indé
    if not recents:
        sys.exit("Format de la recherche Steam non reconnu : site laissé tel quel.")
    print("Accès anticipé (à retirer)...")
    anticipes = chercher({**par_date, "tags": "492,493"}, depuis)    # 493 = accès anticipé
    for a, j in recents.items():
        jour = date.fromisoformat(j["date"])
        # "note" : Steam affiche une évaluation, ce qui écarte les jeux quasi sans avis
        if j["note"] and DEPART <= jour <= AUJOURDHUI and a not in anticipes:
            for cle in ("v1", "hd"):   # on garde ce qui a déjà été trouvé
                if cle in sorties.get(a, {}):
                    j[cle] = sorties[a][cle]
            sorties[a] = j
    sorties = {a: j for a, j in sorties.items() if a not in anticipes}

    a_verifier = [a for a, j in sorties.items() if "v1" not in j]
    print(f"Recherche des 1.0 : {len(a_verifier)} jeux à vérifier...")
    echecs, debut = 0, time.monotonic()
    for n, a in enumerate(a_verifier, 1):
        try:
            sorties[a]["v1"] = a_ete_en_acces_anticipe(a)
            echecs = 0
        except Exception as erreur:
            echecs += 1
            print("Jeu non vérifié :", a, erreur)
        if n % 25 == 0:
            publier(sorties)
            print(f"  {n}/{len(a_verifier)}")
        if echecs == 3 or time.monotonic() - debut > 30 * 60:
            print("J'arrête la vérification ici, la suite au prochain lancement.")
            break
    publier(sorties)
    print(sum(bool(j.get("v1")) for j in sorties.values()), "jeux en 1.0. Ouvre index.html.")


def publier(sorties):
    jeux = {a: j for a, j in sorties.items() if j.get("v1")}   # uniquement les 1.0
    ajouter_grandes_images(jeux)
    DONNEES.write_text(json.dumps(sorties, ensure_ascii=False, indent=1), encoding="utf-8")
    courant = AUJOURDHUI.isoformat()[:7]
    # tous les mois sans trou, de décembre 2026 au dernier mois annoncé (12 mois d'avance au plus)
    fin = max([courant] + [j["date"][:7] for j in jeux.values()])
    fin = min(fin, f"{AUJOURDHUI.year + 1}-{AUJOURDHUI.month:02d}")
    mois, a, m = [], DEPART.year, DEPART.month
    while f"{a}-{m:02d}" <= fin:
        mois.append(f"{a}-{m:02d}")
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    for nom in mois:
        Path(f"{nom}.html").write_text(page_html(jeux, nom, mois), encoding="utf-8")
    Path("index.html").write_text(page_html(jeux, courant, mois), encoding="utf-8")


if __name__ == "__main__":
    main()
