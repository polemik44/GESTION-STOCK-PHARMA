"""
seed.py
Peuple la base de données avec un jeu de données de démonstration réaliste.
À lancer isolément avec : python seed.py  (ou via la page Réinitialisation de l'application)

Les dates sont calculées à partir du jour où le script est lancé, puis enregistrées en
clair dans la base au format AAAA-MM-JJ. Ainsi, quel que soit le jour où l'application
est testée, les lots "périmés" sont bien périmés et les lots "qui périment bientôt" le sont
bien. dans(30) = dans 30 jours ; il_y_a(30) = il y a 30 jours.
"""

from datetime import date, timedelta
from DATABASE import (
    connecter_bd,
    creer_tables,
    inserer_lot,
    ajouter_employe,
    ajouter_client,
    changer_statut_employe,
    changer_statut_client,
    enreg_sortie,
)


def dans(jours):
    return (date.today() + timedelta(days=jours)).isoformat()


def il_y_a(jours):
    return (date.today() - timedelta(days=jours)).isoformat()


def peupler_donnees_demo():
    creer_tables()
    conn, curs = connecter_bd()

    # --- 1. Vider toutes les tables et remettre les compteurs d'identifiants à zéro ---
    tables = ("SORTIES_LOTS", "SORTIES", "LOTS", "ENTREES", "produits", "EMPLOYES", "CLIENTS")
    for table in tables:
        curs.execute(f"DELETE FROM {table}")
    noms = ",".join(f"'{t}'" for t in tables)
    curs.execute(f"DELETE FROM sqlite_sequence WHERE name IN ({noms})")

    # --- 2. Produits : (nom, dosage en mg, seuil d'alerte) ---
    produits = [
        ("Paracétamol", 500, 50),
        ("Ibuprofène", 200, 30),
        ("Amoxicilline", 500, 40),
        ("Doliprane", 1000, 40),
        ("Aspirine", 500, 25),
        ("Oméprazole", 20, 20),
        ("Ventoline", 100, 15),
        ("Insuline Lantus", 100, 10),
    ]
    id_produit = {}
    for nom, dosage, seuil in produits:
        curs.execute(
            "INSERT INTO produits (nomProduit, dosage, SEUIL, STOCK) VALUES (?, ?, ?, 0)",
            (nom, dosage, seuil),
        )
        id_produit[nom] = curs.lastrowid

    # --- 3. Lots : (quantité, date de péremption, date d'entrée) ---
    lots_par_produit = {
        "Paracétamol": [
            (200, dans(300), il_y_a(60)),   # normal
            (80, il_y_a(15), il_y_a(200)),  # déjà périmé
            (15, dans(20), il_y_a(30)),     # périme bientôt
            (0, dans(400), il_y_a(90)),     # épuisé
        ],
        "Ibuprofène": [
            (10, dans(250), il_y_a(40)),
            (5, dans(500), il_y_a(10)),
            (12, dans(12), il_y_a(2)),      # périme bientôt ; total 27 < seuil 30 : STOCK BAS
        ],
        "Amoxicilline": [
            (150, dans(180), il_y_a(30)),
            (90, dans(400), il_y_a(20)),
            (60, dans(25), il_y_a(15)),     # périme bientôt
            (40, il_y_a(8), il_y_a(100)),   # déjà périmé
        ],
        "Doliprane": [
            (300, dans(350), il_y_a(45)),
            (120, dans(500), il_y_a(15)),
            (0, dans(200), il_y_a(120)),    # épuisé
        ],
        "Aspirine": [
            (8, dans(300), il_y_a(25)),
            (9, dans(18), il_y_a(10)),      # périme bientôt ; total 17 < seuil 25 : STOCK BAS
        ],
        "Oméprazole": [
            (40, dans(400), il_y_a(60)),
            (30, il_y_a(3), il_y_a(150)),   # déjà périmé
            (25, dans(28), il_y_a(20)),     # périme bientôt
        ],
        "Ventoline": [
            (12, dans(300), il_y_a(20)),
            (35, dans(500), il_y_a(5)),
        ],
        "Insuline Lantus": [
            (5, dans(15), il_y_a(3)),       # périme bientôt
            (3, dans(400), il_y_a(40)),     # total 8 < seuil 10 : STOCK BAS
        ],
    }
    for nom_produit, lots in lots_par_produit.items():
        for quantite, date_peremption, date_entree in lots:
            inserer_lot(
                curs, id_produit[nom_produit], nom_produit,
                quantite, date_entree, date_peremption,
            )

    # Stock total de chaque produit = somme de ses lots
    curs.execute(
        "UPDATE produits SET STOCK = "
        "(SELECT COALESCE(SUM(QUANTITE), 0) FROM LOTS WHERE IDPRODUIT = produits.id)"
    )
    conn.commit()
    conn.close()  # connexion fermée avant d'utiliser les fonctions ci-dessous (qui ouvrent la leur)

    # --- 4. Employés : (nom, prénom, poste, service, téléphone, embauché il y a N jours) ---
    employes = [
        ("Kouassi", "Aya", "Pharmacienne responsable", "Qualité", "+225 07 00 00 00 01", 1500),
        ("Traoré", "Ibrahim", "Magasinier", "Magasin", "+225 07 00 00 00 02", 900),
        ("Koné", "Mariam", "Technicienne de production", "Production", "+225 07 00 00 00 03", 700),
        ("N'Guessan", "Yao", "Responsable logistique", "Logistique", "+225 07 00 00 00 04", 1200),
        ("Bamba", "Fatou", "Contrôleuse qualité", "Qualité", "+225 07 00 00 00 05", 400),
        ("Ouattara", "Moussa", "Magasinier", "Magasin", "+225 07 00 00 00 06", 2000),
    ]
    id_employe = {}
    for nom, prenom, poste, service, tel, anciennete in employes:
        id_employe[nom] = ajouter_employe(nom, prenom, poste, service, tel, il_y_a(anciennete))
    changer_statut_employe(id_employe["Ouattara"], "inactif")  # employé parti : démontre le statut

    # --- 5. Clients : (nom, type, ville, téléphone) ---
    clients = [
        ("Pharmacie Centrale d'Abidjan", "Pharmacie", "Abidjan", "+225 27 00 00 00 01"),
        ("Hôpital Général de Bouaké", "Hôpital", "Bouaké", "+225 27 00 00 00 02"),
        ("Grossiste PharmaDistrib", "Grossiste", "Abidjan", "+225 27 00 00 00 03"),
        ("Clinique Les Palmiers", "Clinique", "San-Pédro", "+225 27 00 00 00 04"),
        ("Pharmacie Saint-Joseph", "Pharmacie", "Yamoussoukro", "+225 27 00 00 00 05"),
        ("Pharmacie de l'Ancien Marché", "Pharmacie", "Abidjan", "+225 27 00 00 00 06"),
    ]
    id_client = {}
    for nom, type_client, ville, tel in clients:
        id_client[nom] = ajouter_client(nom, type_client, ville, tel)
    changer_statut_client(id_client["Pharmacie de l'Ancien Marché"], "inactif")  # client fermé

    # --- 6. Sorties de démonstration (logique FEFO réelle, historique daté) ---
    sorties_demo = [
        # (produit, quantité, employé, client, il y a N jours)
        ("Paracétamol", 40, "Traoré", "Pharmacie Centrale d'Abidjan", 10),
        ("Amoxicilline", 30, "Traoré", "Hôpital Général de Bouaké", 5),
        ("Doliprane", 60, "N'Guessan", "Grossiste PharmaDistrib", 2),
        ("Paracétamol", 25, "N'Guessan", "Clinique Les Palmiers", 1),
    ]
    for produit, quantite, employe, client, anciennete in sorties_demo:
        enreg_sortie(
            id_produit[produit], quantite,
            id_employe=id_employe[employe], id_client=id_client[client],
            date_sortie=il_y_a(anciennete),
        )

    return {
        "produits": len(produits),
        "lots": sum(len(v) for v in lots_par_produit.values()),
        "employes": len(employes),
        "clients": len(clients),
        "sorties": len(sorties_demo),
    }


if __name__ == "__main__":
    bilan = peupler_donnees_demo()
    print(
        f"Base peuplée : {bilan['produits']} produits, {bilan['lots']} lots, "
        f"{bilan['employes']} employés, {bilan['clients']} clients, "
        f"{bilan['sorties']} sorties de démo."
    )
    print("Relance ce script à tout moment pour réinitialiser les données de démo.")
