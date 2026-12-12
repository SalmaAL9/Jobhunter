CREATE TABLE IF NOT EXISTS dim_temps (
    id_temps SERIAL PRIMARY KEY,
    date_offre DATE NOT NULL,
    mois INT NOT NULL,
    trimestre INT NOT NULL,
    annee INT NOT NULL,
    UNIQUE(date_offre)
);

CREATE TABLE IF NOT EXISTS dim_lieu (
    id_lieu SERIAL PRIMARY KEY,
    ville VARCHAR(120) NOT NULL,
    region VARCHAR(120) NOT NULL,
    UNIQUE(ville, region)
);

CREATE TABLE IF NOT EXISTS dim_secteur (
    id_secteur SERIAL PRIMARY KEY,
    secteur VARCHAR(120) NOT NULL,
    domaine VARCHAR(120),
    UNIQUE(secteur, domaine)
);

CREATE TABLE IF NOT EXISTS dim_entreprise (
    id_entreprise SERIAL PRIMARY KEY,
    nom VARCHAR(200) NOT NULL,
    taille VARCHAR(80),
    type_entreprise VARCHAR(80),
    UNIQUE(nom)
);

CREATE TABLE IF NOT EXISTS dim_competence (
    id_competence SERIAL PRIMARY KEY,
    libelle VARCHAR(120) NOT NULL,
    categorie VARCHAR(80),
    UNIQUE(libelle)
);

CREATE TABLE IF NOT EXISTS fait_offres (
    id_offre VARCHAR(120) PRIMARY KEY,
    id_temps INT REFERENCES dim_temps(id_temps),
    id_lieu INT REFERENCES dim_lieu(id_lieu),
    id_secteur INT REFERENCES dim_secteur(id_secteur),
    id_entreprise INT REFERENCES dim_entreprise(id_entreprise),
    salaire_min_mad INT,
    salaire_max_mad INT,
    experience_annees INT,
    contrat VARCHAR(30),
    niveau_etudes VARCHAR(40),
    score_risque NUMERIC(5,2)
);

CREATE TABLE IF NOT EXISTS offre_competence (
    id_offre VARCHAR(120) REFERENCES fait_offres(id_offre),
    id_competence INT REFERENCES dim_competence(id_competence),
    est_obligatoire BOOLEAN DEFAULT FALSE,
    PRIMARY KEY (id_offre, id_competence)
);
