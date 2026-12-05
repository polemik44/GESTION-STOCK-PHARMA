"""
app.py
Interface Streamlit du logiciel de gestion d'une usine pharmaceutique :
produits et stock (FEFO), employés, clients, sorties, traçabilité des lots.

Lancement : streamlit run app.py
"""

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from DATABASE import (
    SERVICES,
    TYPES_CLIENTS,
    STATUTS_VALIDES,
    creer_tables,
    afficher_table_produits,
    nouveau_produit,
    enreg_entree,
    enreg_sortie,
    afficher_sorties,
    sorties_produit,
    sorties_employe,
    sorties_client,
    afficher_employes,
    ajouter_employe,
    rechercher_employe,
    changer_statut_employe,
    afficher_clients,
    ajouter_client,
    rechercher_client,
    changer_statut_client,
    afficher_entrees,
    afficher_LOTS,
    alerte_stock,
    alerte_peremption,
    alerte_perime,
    tracer_lot,
    sorties_du_lot,
)
from seed import peupler_donnees_demo

st.set_page_config(page_title="Gestion de stock pharmaceutique", layout="wide")

FORMAT_DATE = "DD/MM/YYYY"  # affichage dans le calendrier (la base garde AAAA-MM-JJ)

# --- Préparation de la base au démarrage ---
# Crée les tables manquantes, et peuple la base de démo si elle est vide
# (indispensable en ligne, où le fichier .db repart de zéro à chaque redéploiement).
creer_tables()
if not afficher_table_produits():
    peupler_donnees_demo()


# ============================================================
# OUTILS D'AFFICHAGE
# ============================================================

def libelle_produit(p):
    return f"{p['nom']} {p['dosage']} mg" if p["dosage"] else p["nom"]


def libelle_employe(e):
    nom_complet = f"{e['prénom']} {e['nom']}"
    return f"{nom_complet} ({e['poste']})" if e["poste"] else nom_complet


def libelle_client(c):
    return f"{c['nom']} ({c['ville']})" if c["ville"] else c["nom"]


def tableau_ou_info(lignes, message_vide):
    """Affiche un tableau, ou un message d'information si la liste est vide."""
    if lignes:
        st.dataframe(lignes, hide_index=True)
    else:
        st.info(message_vide)


def message_et_rafraichir(message):
    """Mémorise un message de succès, puis relance la page pour afficher des données à jour."""
    st.session_state["flash"] = message
    st.rerun()


# ============================================================
# PAGE : TABLEAU DE BORD
# ============================================================

def page_tableau_de_bord():
    st.header("Tableau de bord")

    produits = afficher_table_produits()
    stock_bas = alerte_stock()
    proches = alerte_peremption(30)
    perimes = alerte_perime()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Produits référencés", len(produits))
    c2.metric("Produits sous le seuil", len(stock_bas))
    c3.metric("Lots périmant sous 30 jours", len(proches))
    c4.metric("Lots périmés en stock", len(perimes))

    st.subheader("Alertes")
    t_bas, t_proche, t_perime = st.tabs([
        f"Stock bas ({len(stock_bas)})",
        f"Péremption proche ({len(proches)})",
        f"Lots périmés ({len(perimes)})",
    ])
    with t_bas:
        if stock_bas:
            st.dataframe(stock_bas, hide_index=True)
        else:
            st.success("Aucun produit sous son seuil d'alerte.")
    with t_proche:
        if proches:
            st.dataframe(proches, hide_index=True)
        else:
            st.success("Aucun lot ne périme dans les 30 prochains jours.")
    with t_perime:
        if perimes:
            st.dataframe(perimes, hide_index=True)
        else:
            st.success("Aucun lot périmé en stock.")

    st.subheader("Stock par produit")
    if produits:
        gauche, droite = st.columns([3, 2])
        with gauche:
            st.bar_chart(pd.DataFrame(produits).set_index("nom")["quantite"])
        with droite:
            st.dataframe(produits, hide_index=True)
    else:
        st.info("Aucun produit enregistré.")


# ============================================================
# PAGE : PRODUITS ET STOCK
# ============================================================

def page_produits_stock():
    st.header("Produits et stock")
    onglet_reception, onglet_nouveau = st.tabs(["Réception de lot", "Nouveau produit"])

    # --- Réception d'un lot pour un produit existant ---
    with onglet_reception:
        produits = afficher_table_produits()
        if not produits:
            st.info("Aucun produit enregistré : crée d'abord un produit (onglet Nouveau produit).")
        else:
            libelles = {p["identifiant"]: libelle_produit(p) for p in produits}
            with st.form("form_reception"):
                id_prod = st.selectbox("Produit", options=list(libelles), format_func=libelles.get)
                quantite = st.number_input("Quantité reçue", min_value=1, step=1, value=1)
                date_entree = st.date_input("Date d'entrée", value=date.today(), format=FORMAT_DATE)
                date_perim = st.date_input(
                    "Date de péremption", value=date.today() + timedelta(days=365), format=FORMAT_DATE
                )
                valider = st.form_submit_button("Enregistrer la réception")

            if valider:
                if date_perim <= date_entree:
                    st.error("La date de péremption doit être postérieure à la date d'entrée.")
                else:
                    try:
                        reference = enreg_entree(id_prod, quantite, str(date_entree), str(date_perim))
                        st.success(f"Lot {reference} enregistré pour {libelles[id_prod]}.")
                    except ValueError as e:
                        st.error(str(e))

    # --- Création d'un nouveau produit avec son premier lot ---
    with onglet_nouveau:
        with st.form("form_nouveau_produit"):
            nom = st.text_input("Nom du produit")
            dosage = st.number_input("Dosage (mg) — 0 si non applicable", min_value=0, step=1, value=0)
            seuil = st.number_input("Seuil d'alerte (stock minimal)", min_value=0, step=1, value=0)
            quantite = st.number_input("Quantité du premier lot", min_value=1, step=1, value=1)
            date_entree = st.date_input("Date d'entrée", value=date.today(), format=FORMAT_DATE, key="np_entree")
            date_perim = st.date_input(
                "Date de péremption", value=date.today() + timedelta(days=365),
                format=FORMAT_DATE, key="np_perim",
            )
            creer = st.form_submit_button("Créer le produit")

        if creer:
            if date_perim <= date_entree:
                st.error("La date de péremption doit être postérieure à la date d'entrée.")
            else:
                try:
                    nouveau_produit(nom, quantite, seuil, str(date_entree), str(date_perim), dosage)
                    st.success(f"Produit « {nom.strip()} » créé avec son premier lot.")
                except ValueError as e:
                    st.error(str(e))


# ============================================================
# PAGE : SORTIES
# ============================================================

def page_sorties():
    st.header("Sorties de stock")

    produits = afficher_table_produits()
    employes_actifs = afficher_employes(actifs_seulement=True)
    clients_actifs = afficher_clients(actifs_seulement=True)

    st.subheader("Nouvelle sortie")
    if not produits:
        st.info("Aucun produit enregistré.")
    elif not employes_actifs or not clients_actifs:
        st.warning(
            "Il faut au moins un employé actif et un client actif pour enregistrer une sortie "
            "(voir les pages Employés et Clients)."
        )
    else:
        lib_produits = {p["identifiant"]: libelle_produit(p) for p in produits}
        lib_employes = {e["identifiant"]: libelle_employe(e) for e in employes_actifs}
        lib_clients = {c["identifiant"]: libelle_client(c) for c in clients_actifs}

        with st.form("form_sortie"):
            id_prod = st.selectbox("Produit", options=list(lib_produits), format_func=lib_produits.get)
            quantite = st.number_input("Quantité à sortir", min_value=1, step=1, value=1)
            id_employe = st.selectbox(
                "Employé responsable de la sortie", options=list(lib_employes), format_func=lib_employes.get
            )
            id_client = st.selectbox(
                "Client destinataire", options=list(lib_clients), format_func=lib_clients.get
            )
            valider = st.form_submit_button("Valider la sortie")

        if valider:
            try:
                reference = enreg_sortie(id_prod, quantite, id_employe, id_client)
                st.success(
                    f"Sortie {reference} enregistrée : {quantite} × {lib_produits[id_prod]} "
                    f"pour {lib_clients[id_client]}, par {lib_employes[id_employe]}."
                )
            except ValueError as e:
                st.error(str(e))

    # --- Historique (affiché après l'enregistrement, donc toujours à jour) ---
    st.subheader("Historique des sorties")
    h_tout, h_produit, h_employe, h_client = st.tabs(
        ["Toutes", "Par produit", "Par employé", "Par client"]
    )

    with h_tout:
        tableau_ou_info(afficher_sorties(), "Aucune sortie enregistrée.")

    with h_produit:
        produits = afficher_table_produits()
        if produits:
            lib = {p["identifiant"]: libelle_produit(p) for p in produits}
            choix = st.selectbox("Produit", options=list(lib), format_func=lib.get, key="hist_produit")
            tableau_ou_info(sorties_produit(choix), "Aucune sortie enregistrée pour ce produit.")

    with h_employe:
        tous_employes = afficher_employes()
        if tous_employes:
            lib = {e["identifiant"]: libelle_employe(e) for e in tous_employes}
            choix = st.selectbox("Employé", options=list(lib), format_func=lib.get, key="hist_employe")
            tableau_ou_info(sorties_employe(choix), "Aucune sortie enregistrée par cet employé.")

    with h_client:
        tous_clients = afficher_clients()
        if tous_clients:
            lib = {c["identifiant"]: libelle_client(c) for c in tous_clients}
            choix = st.selectbox("Client", options=list(lib), format_func=lib.get, key="hist_client")
            tableau_ou_info(sorties_client(choix), "Aucune sortie enregistrée pour ce client.")


# ============================================================
# PAGE : EMPLOYÉS
# ============================================================

def page_employes():
    st.header("Employés")
    onglet_liste, onglet_ajout, onglet_statut = st.tabs(
        ["Liste et recherche", "Ajouter un employé", "Activer / désactiver"]
    )

    with onglet_liste:
        col_recherche, col_filtre = st.columns([3, 1])
        recherche = col_recherche.text_input("Rechercher (nom, prénom, poste, service)", key="rech_employe")
        actifs_seuls = col_filtre.checkbox("Actifs uniquement", key="actifs_employe")

        lignes = rechercher_employe(recherche) if recherche.strip() else afficher_employes()
        if actifs_seuls:
            lignes = [e for e in lignes if e["statut"] == "actif"]
        st.caption(f"{len(lignes)} employé(s)")
        tableau_ou_info(lignes, "Aucun employé trouvé.")

    with onglet_ajout:
        with st.form("form_employe"):
            nom = st.text_input("Nom")
            prenom = st.text_input("Prénom")
            poste = st.text_input("Poste")
            service = st.selectbox("Service", SERVICES)
            telephone = st.text_input("Téléphone")
            date_embauche = st.date_input("Date d'embauche", value=date.today(), format=FORMAT_DATE)
            valider = st.form_submit_button("Enregistrer l'employé")

        if valider:
            try:
                ajouter_employe(nom, prenom, poste, service, telephone, str(date_embauche))
                st.success(f"Employé {prenom.strip()} {nom.strip()} enregistré.")
            except ValueError as e:
                st.error(str(e))

    with onglet_statut:
        st.caption(
            "Un employé inactif n'apparaît plus dans les menus de sortie, mais son historique est conservé."
        )
        tous = afficher_employes()
        if not tous:
            st.info("Aucun employé enregistré.")
        else:
            lib = {e["identifiant"]: f"{libelle_employe(e)} — {e['statut']}" for e in tous}
            id_emp = st.selectbox("Employé", options=list(lib), format_func=lib.get, key="statut_employe")
            actuel = next(e["statut"] for e in tous if e["identifiant"] == id_emp)
            nouveau = st.radio(
                "Nouveau statut", STATUTS_VALIDES, index=STATUTS_VALIDES.index(actuel),
                horizontal=True, key=f"radio_employe_{id_emp}_{actuel}",
            )
            if st.button("Appliquer", key="appliquer_employe"):
                try:
                    changer_statut_employe(id_emp, nouveau)
                    message_et_rafraichir("Statut de l'employé mis à jour.")
                except ValueError as e:
                    st.error(str(e))


# ============================================================
# PAGE : CLIENTS
# ============================================================

def page_clients():
    st.header("Clients")
    onglet_liste, onglet_ajout, onglet_statut = st.tabs(
        ["Liste et recherche", "Ajouter un client", "Activer / désactiver"]
    )

    with onglet_liste:
        col_recherche, col_filtre = st.columns([3, 1])
        recherche = col_recherche.text_input("Rechercher (nom, type, ville)", key="rech_client")
        actifs_seuls = col_filtre.checkbox("Actifs uniquement", key="actifs_client")

        lignes = rechercher_client(recherche) if recherche.strip() else afficher_clients()
        if actifs_seuls:
            lignes = [c for c in lignes if c["statut"] == "actif"]
        st.caption(f"{len(lignes)} client(s)")
        tableau_ou_info(lignes, "Aucun client trouvé.")

    with onglet_ajout:
        with st.form("form_client"):
            nom = st.text_input("Nom du client")
            type_client = st.selectbox("Type", TYPES_CLIENTS)
            ville = st.text_input("Ville")
            telephone = st.text_input("Téléphone")
            valider = st.form_submit_button("Enregistrer le client")

        if valider:
            try:
                ajouter_client(nom, type_client, ville, telephone)
                st.success(f"Client « {nom.strip()} » enregistré.")
            except ValueError as e:
                st.error(str(e))

    with onglet_statut:
        st.caption(
            "Un client inactif n'apparaît plus dans les menus de sortie, mais son historique est conservé."
        )
        tous = afficher_clients()
        if not tous:
            st.info("Aucun client enregistré.")
        else:
            lib = {c["identifiant"]: f"{libelle_client(c)} — {c['statut']}" for c in tous}
            id_cli = st.selectbox("Client", options=list(lib), format_func=lib.get, key="statut_client")
            actuel = next(c["statut"] for c in tous if c["identifiant"] == id_cli)
            nouveau = st.radio(
                "Nouveau statut", STATUTS_VALIDES, index=STATUTS_VALIDES.index(actuel),
                horizontal=True, key=f"radio_client_{id_cli}_{actuel}",
            )
            if st.button("Appliquer", key="appliquer_client"):
                try:
                    changer_statut_client(id_cli, nouveau)
                    message_et_rafraichir("Statut du client mis à jour.")
                except ValueError as e:
                    st.error(str(e))


# ============================================================
# PAGE : TRAÇABILITÉ ET HISTORIQUE
# ============================================================

def page_tracabilite():
    st.header("Traçabilité et historique")
    onglet_recherche, onglet_entrees, onglet_lots = st.tabs(
        ["Recherche de lot", "Entrées", "État des lots"]
    )

    with onglet_recherche:
        st.caption("Les références des lots sont visibles dans l'onglet « État des lots ».")
        with st.form("form_tracabilite"):
            ref_lot = st.text_input("Référence du lot", placeholder="LOT-0001")
            chercher = st.form_submit_button("Rechercher")

        if chercher:
            if ref_lot.strip() == "":
                st.warning("Saisis une référence de lot.")
            else:
                fiche = tracer_lot(ref_lot)
                if not fiche:
                    st.info(f"Aucun lot trouvé pour la référence « {ref_lot.strip()} ».")
                else:
                    st.subheader("Fiche du lot")
                    st.dataframe(fiche, hide_index=True)
                    st.subheader("tracage")
                    tableau_ou_info(
                        sorties_du_lot(ref_lot), "Aucune sortie n'a encore puisé dans ce lot."
                    )

    with onglet_entrees:
        tableau_ou_info(afficher_entrees(), "Aucune entrée enregistrée.")

    with onglet_lots:
        masquer_epuises = st.checkbox("Masquer les lots épuisés", key="masquer_epuises")
        lots = afficher_LOTS()
        if masquer_epuises:
            lots = [l for l in lots if l["quantité"] > 0]
        tableau_ou_info(lots, "Aucun lot à afficher.")


# ============================================================
# NAVIGATION
# ============================================================

PAGES = {
    "Tableau de bord": page_tableau_de_bord,
    "Produits et stock": page_produits_stock,
    "Sorties": page_sorties,
    "Employés": page_employes,
    "Clients": page_clients,
    "Traçabilité et historique": page_tracabilite,
}


def reinitialiser():
    peupler_donnees_demo()
    st.session_state["flash"] = "Les données de démonstration ont été réinitialisées."
    st.session_state["confirme_reset"] = False


st.sidebar.title("Navigation")
choix_page = st.sidebar.radio("Aller à", list(PAGES), label_visibility="collapsed")

st.title("Gestion de stock pharmaceutique")
if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

PAGES[choix_page]()

with st.sidebar.expander("Réinitialiser les données de démo"):
    st.warning(
        "Toutes les données actuelles (produits, lots, employés, clients, sorties) "
        "seront effacées et remplacées par le jeu de démonstration d'origine."
    )
    confirme = st.checkbox("Je comprends que cette action est irréversible", key="confirme_reset")
    st.button("Réinitialiser", disabled=not confirme, on_click=reinitialiser)
