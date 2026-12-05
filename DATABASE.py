"""
DATABASE.py
Logique métier et accès à la base SQLite du logiciel de gestion de stock pharmaceutique.

Aucune fonction ici n'affiche ni ne demande quoi que ce soit à l'utilisateur :
elles reçoivent des paramètres, renvoient des résultats (listes de dictionnaires)
ou lèvent une ValueError avec un message lisible par l'utilisateur final.
"""

import sqlite3
import os
from datetime import datetime, date

# Listes de valeurs proposées dans les menus déroulants de l'interface
STATUTS_VALIDES = ("actif", "inactif")
SERVICES = ("Production", "Qualité", "Magasin", "Logistique", "Administration")
TYPES_CLIENTS = ("Pharmacie", "Hôpital", "Clinique", "Grossiste", "Autre")


# ============================================================
# CONNEXION
# ============================================================

def connecter_bd():
    chemin_bd = os.path.join(os.path.dirname(os.path.abspath(__file__)), "DATABASE.db")
    conn = sqlite3.connect(chemin_bd)
    curs = conn.cursor()
    return conn, curs


# ============================================================
# OUTILS DE VALIDATION (usage interne)
# ============================================================

def _valider_date(valeur, nom_champ="date"):
    """Retourne la date au format AAAA-MM-JJ ou lève une ValueError."""
    try:
        return datetime.strptime(str(valeur), "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ValueError(
            f"Format de {nom_champ} non pris en charge (attendu : AAAA-MM-JJ)."
        )


def _valider_quantite(qte):
    """Retourne la quantité sous forme d'entier strictement positif, ou lève une ValueError."""
    try:
        qte_int = int(qte)
    except (TypeError, ValueError):
        raise ValueError("La quantité doit être un nombre entier.")
    if qte_int != qte or qte_int <= 0:
        raise ValueError("La quantité doit être un entier strictement positif.")
    return qte_int


def _colonne_existe(curs, table, colonne):
    curs.execute(f'PRAGMA table_info("{table}")')
    return any(ligne[1].upper() == colonne.upper() for ligne in curs.fetchall())


# ============================================================
# CRÉATION / MISE À JOUR DES TABLES AU DÉMARRAGE
# ============================================================

def creer_tables():
    """Crée les tables manquantes et met à niveau une ancienne base (sans rien effacer)."""
    conn, curs = connecter_bd()

    curs.execute("""
        CREATE TABLE IF NOT EXISTS "produits" (
            "id" INTEGER NOT NULL UNIQUE,
            "nomProduit" TEXT NOT NULL UNIQUE,
            "dosage" INTEGER,
            "SEUIL" INTEGER,
            "STOCK" INTEGER NOT NULL,
            PRIMARY KEY("id" AUTOINCREMENT)
        )
    """)

    curs.execute("""
        CREATE TABLE IF NOT EXISTS "SORTIES" (
            "id" INTEGER NOT NULL UNIQUE,
            "REFERENCE" INTEGER UNIQUE,
            "IDPRODUIT" INTEGER NOT NULL,
            "NOMPRODUIT" TEXT NOT NULL,
            "QUANTITESortie" INTEGER NOT NULL,
            "Date" TEXT NOT NULL,
            "IDEMPLOYE" INTEGER,
            "IDCLIENT" INTEGER,
            PRIMARY KEY("id" AUTOINCREMENT)
        )
    """)

    curs.execute("""
        CREATE TABLE IF NOT EXISTS "LOTS" (
            "IDLots" INTEGER NOT NULL UNIQUE,
            "IDPRODUIT" INTEGER NOT NULL,
            "NOMPRODUIT" TEXT NOT NULL,
            "DATEPEREMPTION" TEXT NOT NULL,
            "QUANTITE" INTEGER NOT NULL,
            "REFERENCELOT" TEXT,
            PRIMARY KEY("IDLots" AUTOINCREMENT)
        )
    """)

    curs.execute("""
        CREATE TABLE IF NOT EXISTS "ENTREES" (
            "IDLots" INTEGER NOT NULL UNIQUE,
            "IDPRODUITS" INTEGER NOT NULL,
            "NOMPRODUIT" TEXT,
            "QUANTITE" INTEGER NOT NULL,
            "DATEENTREE" TEXT NOT NULL,
            "DATEPEREMPTION" TEXT NOT NULL,
            PRIMARY KEY("IDLots" AUTOINCREMENT)
        )
    """)

    curs.execute("""
        CREATE TABLE IF NOT EXISTS "EMPLOYES" (
            "IDEMPLOYE" INTEGER NOT NULL UNIQUE,
            "NOM" TEXT NOT NULL,
            "PRENOM" TEXT NOT NULL,
            "POSTE" TEXT,
            "SERVICE" TEXT,
            "TELEPHONE" TEXT,
            "DATEEMBAUCHE" TEXT,
            "STATUT" TEXT NOT NULL DEFAULT 'actif',
            PRIMARY KEY("IDEMPLOYE" AUTOINCREMENT)
        )
    """)

    curs.execute("""
        CREATE TABLE IF NOT EXISTS "CLIENTS" (
            "IDCLIENT" INTEGER NOT NULL UNIQUE,
            "NOM" TEXT NOT NULL UNIQUE,
            "TYPECLIENT" TEXT,
            "VILLE" TEXT,
            "TELEPHONE" TEXT,
            "STATUT" TEXT NOT NULL DEFAULT 'actif',
            PRIMARY KEY("IDCLIENT" AUTOINCREMENT)
        )
    """)

    # Détail des lots réellement utilisés par chaque sortie (traçabilité lot -> client)
    curs.execute("""
        CREATE TABLE IF NOT EXISTS "SORTIES_LOTS" (
            "IDSORTIELOT" INTEGER NOT NULL UNIQUE,
            "IDSORTIE" INTEGER NOT NULL,
            "IDLOT" INTEGER NOT NULL,
            "QUANTITE" INTEGER NOT NULL,
            PRIMARY KEY("IDSORTIELOT" AUTOINCREMENT)
        )
    """)

    # Mise à niveau d'une ancienne table SORTIES (créée avant l'ajout employés/clients)
    if not _colonne_existe(curs, "SORTIES", "IDEMPLOYE"):
        curs.execute('ALTER TABLE "SORTIES" ADD COLUMN "IDEMPLOYE" INTEGER')
    if not _colonne_existe(curs, "SORTIES", "IDCLIENT"):
        curs.execute('ALTER TABLE "SORTIES" ADD COLUMN "IDCLIENT" INTEGER')

    # Renseigne la référence des anciens lots qui n'en avaient pas
    curs.execute("""
        UPDATE LOTS SET REFERENCELOT = 'LOT-' || printf('%04d', IDLots)
        WHERE REFERENCELOT IS NULL OR REFERENCELOT = ''
    """)

    conn.commit()
    conn.close()


# ============================================================
# PRODUITS ET LOTS
# ============================================================

def inserer_lot(curs, id_prod, nom, qte, date_entree, perim):
    """
    Insère un lot dans LOTS et dans ENTREES (avec le même identifiant) et renseigne
    sa référence. Usage interne : ne fait PAS de commit, c'est à l'appelant de le faire.
    """
    curs.execute(
        "insert into LOTS(IDPRODUIT,NOMPRODUIT,QUANTITE,DATEPEREMPTION) values(?,?,?,?)",
        (id_prod, nom, qte, perim),
    )
    id_lot = curs.lastrowid
    curs.execute(
        "update LOTS set REFERENCELOT=? where IDLots=?", (f"LOT-{id_lot:04d}", id_lot)
    )
    curs.execute(
        "insert into ENTREES(IDLots,IDPRODUITS,NOMPRODUIT,QUANTITE,DATEENTREE,DATEPEREMPTION) "
        "values(?,?,?,?,?,?)",
        (id_lot, id_prod, nom, qte, date_entree, perim),
    )
    return id_lot


def enreg_entree(id_prod, qte, date, perim):
    """Réceptionne un nouveau lot pour un produit existant. Retourne la référence du lot."""
    qte = _valider_quantite(qte)
    date_sql = _valider_date(date, "date d'entrée")
    perim_sql = _valider_date(perim, "date de péremption")

    conn, curs = connecter_bd()
    try:
        curs.execute("select nomProduit from produits where id=?", [id_prod])
        res = curs.fetchone()
        if res is None:
            raise ValueError("Aucun produit correspondant à cet identifiant.")
        nom = res[0]

        id_lot = inserer_lot(curs, id_prod, nom, qte, date_sql, perim_sql)
        curs.execute("update produits set STOCK = STOCK + ? where id=?", (qte, id_prod))
        conn.commit()
        return f"LOT-{id_lot:04d}"
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def nouveau_produit(nom, qte, qte_seuil, date, perim, dosage=None):
    """Crée un nouveau produit avec son premier lot. Retourne l'identifiant du produit."""
    nom = str(nom).strip()
    if nom == "":
        raise ValueError("Le nom du produit ne peut pas être vide.")
    qte = _valider_quantite(qte)
    try:
        qte_seuil = int(qte_seuil)
    except (TypeError, ValueError):
        raise ValueError("Le seuil d'alerte doit être un nombre entier.")
    if qte_seuil < 0:
        raise ValueError("Le seuil d'alerte ne peut pas être négatif.")
    date_sql = _valider_date(date, "date d'entrée")
    perim_sql = _valider_date(perim, "date de péremption")
    dosage = int(dosage) if dosage else None  # un dosage à 0 n'a pas de sens : on ne l'enregistre pas

    conn, curs = connecter_bd()
    try:
        curs.execute("select 1 from produits where lower(nomProduit)=lower(?)", (nom,))
        if curs.fetchone():
            raise ValueError("Un produit portant ce nom existe déjà.")

        curs.execute(
            "insert into produits(nomProduit,dosage,SEUIL,STOCK) values(?,?,?,?)",
            (nom, dosage, qte_seuil, qte),
        )
        id_prod = curs.lastrowid
        inserer_lot(curs, id_prod, nom, qte, date_sql, perim_sql)
        conn.commit()
        return id_prod
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def afficher_table_produits():
    conn, curs = connecter_bd()
    curs.execute("select id,nomproduit,dosage,stock,seuil from produits")
    produits = []
    for i, j, d, k, l in curs.fetchall():
        produits.append(
            {"identifiant": i, "nom": j, "dosage": d, "quantite": k, "seuil": l}
        )
    conn.close()
    return produits


# ============================================================
# EMPLOYÉS
# ============================================================

def _changer_statut(table, colonne_id, identifiant, statut, libelle):
    if statut not in STATUTS_VALIDES:
        raise ValueError("Statut invalide (attendu : actif ou inactif).")
    conn, curs = connecter_bd()
    try:
        curs.execute(
            f"update {table} set STATUT=? where {colonne_id}=?", (statut, identifiant)
        )
        if curs.rowcount == 0:
            raise ValueError(f"Aucun {libelle} correspondant à cet identifiant.")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ajouter_employe(nom, prenom, poste="", service="", telephone="", date_embauche=None):
    """Enregistre un employé (statut actif). Retourne son identifiant."""
    nom = str(nom).strip()
    prenom = str(prenom).strip()
    if nom == "" or prenom == "":
        raise ValueError("Le nom et le prénom de l'employé sont obligatoires.")
    embauche_sql = _valider_date(date_embauche, "date d'embauche") if date_embauche else None

    conn, curs = connecter_bd()
    try:
        curs.execute(
            "select 1 from EMPLOYES where lower(NOM)=lower(?) and lower(PRENOM)=lower(?)",
            (nom, prenom),
        )
        if curs.fetchone():
            raise ValueError("Un employé portant ce nom et ce prénom existe déjà.")

        curs.execute(
            "insert into EMPLOYES(NOM,PRENOM,POSTE,SERVICE,TELEPHONE,DATEEMBAUCHE,STATUT) "
            "values(?,?,?,?,?,?,'actif')",
            (nom, prenom, str(poste).strip(), str(service).strip(),
             str(telephone).strip(), embauche_sql),
        )
        conn.commit()
        return curs.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _lignes_employes(condition="", params=()):
    conn, curs = connecter_bd()
    curs.execute(
        f"""select IDEMPLOYE, NOM, PRENOM, POSTE, SERVICE, TELEPHONE, DATEEMBAUCHE, STATUT
            from EMPLOYES {condition} order by NOM, PRENOM""",
        params,
    )
    resultat = []
    for i, nom, prenom, poste, service, tel, embauche, statut in curs.fetchall():
        resultat.append({
            "identifiant": i, "nom": nom, "prénom": prenom, "poste": poste,
            "service": service, "téléphone": tel, "date d'embauche": embauche,
            "statut": statut,
        })
    conn.close()
    return resultat


def afficher_employes(actifs_seulement=False):
    """Liste des employés (utiliser actifs_seulement=True pour les menus déroulants)."""
    if actifs_seulement:
        return _lignes_employes("where STATUT='actif'")
    return _lignes_employes()


def rechercher_employe(texte):
    """Recherche par nom, prénom, poste ou service. Liste vide si rien trouvé."""
    motif = f"%{str(texte).strip()}%"
    return _lignes_employes(
        "where NOM like ? or PRENOM like ? or POSTE like ? or SERVICE like ?",
        (motif, motif, motif, motif),
    )


def changer_statut_employe(id_employe, statut):
    _changer_statut("EMPLOYES", "IDEMPLOYE", id_employe, statut, "employé")


# ============================================================
# CLIENTS
# ============================================================

def ajouter_client(nom, type_client="", ville="", telephone=""):
    """Enregistre un client (statut actif). Retourne son identifiant."""
    nom = str(nom).strip()
    if nom == "":
        raise ValueError("Le nom du client est obligatoire.")

    conn, curs = connecter_bd()
    try:
        curs.execute("select 1 from CLIENTS where lower(NOM)=lower(?)", (nom,))
        if curs.fetchone():
            raise ValueError("Un client portant ce nom existe déjà.")

        curs.execute(
            "insert into CLIENTS(NOM,TYPECLIENT,VILLE,TELEPHONE,STATUT) values(?,?,?,?,'actif')",
            (nom, str(type_client).strip(), str(ville).strip(), str(telephone).strip()),
        )
        conn.commit()
        return curs.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _lignes_clients(condition="", params=()):
    conn, curs = connecter_bd()
    curs.execute(
        f"""select IDCLIENT, NOM, TYPECLIENT, VILLE, TELEPHONE, STATUT
            from CLIENTS {condition} order by NOM""",
        params,
    )
    resultat = []
    for i, nom, type_client, ville, tel, statut in curs.fetchall():
        resultat.append({
            "identifiant": i, "nom": nom, "type": type_client, "ville": ville,
            "téléphone": tel, "statut": statut,
        })
    conn.close()
    return resultat


def afficher_clients(actifs_seulement=False):
    """Liste des clients (utiliser actifs_seulement=True pour les menus déroulants)."""
    if actifs_seulement:
        return _lignes_clients("where STATUT='actif'")
    return _lignes_clients()


def rechercher_client(texte):
    """Recherche par nom, type ou ville. Liste vide si rien trouvé."""
    motif = f"%{str(texte).strip()}%"
    return _lignes_clients(
        "where NOM like ? or TYPECLIENT like ? or VILLE like ?", (motif, motif, motif)
    )


def changer_statut_client(id_client, statut):
    _changer_statut("CLIENTS", "IDCLIENT", id_client, statut, "client")


# ============================================================
# SORTIES (FEFO) ET HISTORIQUES
# ============================================================

def enreg_sortie(id_prod, qte, id_employe=None, id_client=None, date_sortie=None):
    """
    Enregistre une sortie de stock en puisant d'abord dans les lots qui périment le plus
    tôt (FEFO), en ignorant les lots périmés ou épuisés. L'employé et le client sont
    facultatifs (anciennes sorties). date_sortie est réservé aux données de démonstration.
    Retourne la référence de la sortie (ex. SOR-0004).
    """
    qte = _valider_quantite(qte)
    jour = _valider_date(date_sortie, "date de sortie") if date_sortie else date.today().isoformat()

    conn, curs = connecter_bd()
    try:
        curs.execute("select nomProduit from produits where id=?", [id_prod])
        res = curs.fetchone()
        if res is None:
            raise ValueError("Aucun produit correspondant à cet identifiant.")
        nom = res[0]

        if id_employe is not None:
            curs.execute("select STATUT from EMPLOYES where IDEMPLOYE=?", [id_employe])
            emp = curs.fetchone()
            if emp is None:
                raise ValueError("Aucun employé correspondant à cet identifiant.")
            if emp[0] != "actif":
                raise ValueError("Cet employé est inactif : il ne peut pas enregistrer de sortie.")

        if id_client is not None:
            curs.execute("select STATUT from CLIENTS where IDCLIENT=?", [id_client])
            cli = curs.fetchone()
            if cli is None:
                raise ValueError("Aucun client correspondant à cet identifiant.")
            if cli[0] != "actif":
                raise ValueError("Ce client est inactif : aucune sortie ne peut lui être destinée.")

        # Lots utilisables : non épuisés, non périmés, le plus urgent en premier
        curs.execute(
            "select IDLots,QUANTITE from LOTS where IDPRODUIT=? AND QUANTITE > 0 "
            "AND DATEPEREMPTION >= ? ORDER BY DATEPEREMPTION ASC, IDLots ASC",
            (id_prod, jour),
        )
        lots_dispo = curs.fetchall()
        total = sum(lot[1] for lot in lots_dispo)
        if qte > total:
            raise ValueError(
                f"Stock insuffisant : {total} unité(s) disponible(s) (hors lots périmés), "
                f"{qte} demandée(s)."
            )

        # Plan de prélèvement lot par lot
        reste = qte
        prelevements = []
        for id_lot, quantite_lot in lots_dispo:
            if reste == 0:
                break
            prelevee = min(reste, quantite_lot)
            prelevements.append((id_lot, prelevee))
            reste -= prelevee

        # Enregistrement de la sortie, puis application du plan
        curs.execute(
            "insert into SORTIES(IDPRODUIT,NOMPRODUIT,QUANTITESortie,Date,IDEMPLOYE,IDCLIENT) "
            "values(?,?,?,?,?,?)",
            (id_prod, nom, qte, jour, id_employe, id_client),
        )
        id_sortie = curs.lastrowid
        reference = f"SOR-{id_sortie:04d}"
        curs.execute("update SORTIES set REFERENCE=? where id=?", (reference, id_sortie))

        for id_lot, prelevee in prelevements:
            curs.execute(
                "update LOTS set QUANTITE = QUANTITE - ? where IDLots=?", (prelevee, id_lot)
            )
            curs.execute(
                "insert into SORTIES_LOTS(IDSORTIE,IDLOT,QUANTITE) values(?,?,?)",
                (id_sortie, id_lot, prelevee),
            )

        curs.execute("update produits set STOCK = STOCK - ? where id=?", (qte, id_prod))
        conn.commit()  # tout ou rien : un seul commit pour l'ensemble de l'opération
        return reference
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _requete_sorties(condition="", params=()):
    conn, curs = connecter_bd()
    curs.execute(
        f"""select s.REFERENCE, s.IDPRODUIT, s.NOMPRODUIT, s.QUANTITESortie, s.Date,
                   coalesce(e.PRENOM || ' ' || e.NOM, 'Non renseigné'),
                   coalesce(c.NOM, 'Non renseigné')
            from SORTIES s
            left join EMPLOYES e on e.IDEMPLOYE = s.IDEMPLOYE
            left join CLIENTS c on c.IDCLIENT = s.IDCLIENT
            {condition}
            order by s.id desc""",
        params,
    )
    sortie = []
    for i, j, k, l, m, emp, cli in curs.fetchall():
        sortie.append({
            "reference": i, "id_produit": j, "nom": k, "quantite sortie": l,
            "Date": m, "employé": emp, "client": cli,
        })
    conn.close()
    return sortie


def afficher_sorties():
    return _requete_sorties()


def sorties_produit(id_prod):
    return _requete_sorties("where s.IDPRODUIT=?", [id_prod])


def sorties_employe(id_employe):
    return _requete_sorties("where s.IDEMPLOYE=?", [id_employe])


def sorties_client(id_client):
    return _requete_sorties("where s.IDCLIENT=?", [id_client])


# ============================================================
# ALERTES
# ============================================================

def alerte_stock():
    conn, curs = connecter_bd()
    curs.execute("select nomProduit, STOCK from produits where STOCK < SEUIL")
    alerte = []
    for i, j in curs.fetchall():
        alerte.append({"Nom du produit": i, "Stock actuel": j})
    conn.close()
    return alerte


def alerte_peremption(seuil_jours=30):
    """Lots non épuisés qui périment dans les seuil_jours prochains jours."""
    conn, curs = connecter_bd()
    curs.execute(
        "select IDLots,NOMPRODUIT,QUANTITE,DATEPEREMPTION from LOTS where QUANTITE > 0"
    )
    today = date.today()
    resultats = []
    for i, j, k, l in curs.fetchall():
        jours_restants = (date.fromisoformat(l) - today).days
        if 0 <= jours_restants <= seuil_jours:
            resultats.append({
                "reference LOTS": f"LOT-{i:04d}",
                "produit": j,
                "date de peremption": l,
                "quantite": k,
                "jours restants": jours_restants,
            })
    conn.close()
    return resultats


def alerte_perime():
    """Lots non épuisés dont la date de péremption est dépassée."""
    conn, curs = connecter_bd()
    curs.execute(
        "select IDLots,NOMPRODUIT,QUANTITE,DATEPEREMPTION from LOTS where QUANTITE > 0"
    )
    today = date.today()
    resultats = []
    for i, j, k, l in curs.fetchall():
        jours = (date.fromisoformat(l) - today).days
        if jours < 0:
            resultats.append({
                "reference LOTS": f"LOT-{i:04d}",
                "produit": j,
                "date de peremption": l,
                "quantite": k,
                "périmé depuis": f"{-jours} jour(s)",
            })
    conn.close()
    return resultats


# ============================================================
# HISTORIQUES D'ENTRÉES ET ÉTAT DES LOTS
# ============================================================

def afficher_entrees():
    conn, curs = connecter_bd()
    curs.execute(
        "select IDLots,idproduits,nomproduit,quantite,dateentree,dateperemption from ENTREES"
    )
    entree = []
    for i, j, k, l, m, n in curs.fetchall():
        entree.append({
            "Reference_entrée": f"ENT-{i:04d}",
            "identifiant produit": j,
            "nom": k,
            "quantite": l,
            "date d'enregistrement": m,
            "date de peremption": n,
        })
    conn.close()
    return entree


def afficher_LOTS():
    conn, curs = connecter_bd()
    curs.execute("select IDLOTS, nomproduit, quantite, dateperemption from LOTS")
    lots = []
    for i, j, k, l in curs.fetchall():
        lots.append({
            "Reference_lot": f"LOT-{i:04d}",
            "nom": j,
            "quantité": k,
            "date de peremeption": l,
        })
    conn.close()
    return lots


# ============================================================
# TRAÇABILITÉ D'UN LOT
# ============================================================

def tracer_lot(ref_Lot):
    """Fiche d'un lot à partir de sa référence (ex. LOT-0012). Liste vide si introuvable."""
    ref = str(ref_Lot).strip()
    if ref == "":
        return []

    conn, curs = connecter_bd()
    curs.execute(
        "select REFERENCELOT,IDLots,NOMPRODUIT,QUANTITE,DATEPEREMPTION from LOTS "
        "where upper(REFERENCELOT)=upper(?)",
        [ref],
    )
    resultat = []
    for ref_lot, id_lot, nom, quantite, perim in curs.fetchall():
        curs.execute("select DATEENTREE from ENTREES where IDLots=?", [id_lot])
        ligne = curs.fetchone()
        resultat.append({
            "reference Lot": ref_lot,
            "id Lot": id_lot,
            "nom": nom,
            "quantite": quantite,
            "DATE ENTREE": ligne[0] if ligne else "Non renseignée",
            "DATE DE PEREMPTION": perim,
        })
    conn.close()
    return resultat


def sorties_du_lot(ref_Lot):
    """
    Où est parti ce lot ? Une ligne par sortie ayant puisé dans ce lot, avec l'employé
    et le client concernés. Liste vide si le lot n'a jamais servi (ou est introuvable).
    """
    ref = str(ref_Lot).strip()
    if ref == "":
        return []

    conn, curs = connecter_bd()
    curs.execute(
        """select s.REFERENCE, s.Date, sl.QUANTITE,
                  coalesce(e.PRENOM || ' ' || e.NOM, 'Non renseigné'),
                  coalesce(c.NOM, 'Non renseigné')
           from SORTIES_LOTS sl
           join LOTS l on l.IDLots = sl.IDLOT
           join SORTIES s on s.id = sl.IDSORTIE
           left join EMPLOYES e on e.IDEMPLOYE = s.IDEMPLOYE
           left join CLIENTS c on c.IDCLIENT = s.IDCLIENT
           where upper(l.REFERENCELOT)=upper(?)
           order by s.id""",
        [ref],
    )
    resultat = []
    for reference, jour, quantite, emp, cli in curs.fetchall():
        resultat.append({
            "reference sortie": reference,
            "date": jour,
            "quantité prélevée": quantite,
            "employé": emp,
            "client": cli,
        })
    conn.close()
    return resultat
