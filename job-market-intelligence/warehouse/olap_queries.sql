-- 1. Nombre d'offres par mois
SELECT dt.mois, dt.annee, COUNT(*) AS nb_offres
FROM fait_offres f
JOIN dim_temps dt ON dt.id_temps = f.id_temps
GROUP BY dt.mois, dt.annee
ORDER BY dt.annee, dt.mois;

-- 2. Salaire moyen par secteur
SELECT ds.secteur, AVG((f.salaire_min_mad + f.salaire_max_mad) / 2.0) AS salaire_moyen
FROM fait_offres f
JOIN dim_secteur ds ON ds.id_secteur = f.id_secteur
GROUP BY ds.secteur
ORDER BY salaire_moyen DESC;

-- 3. Offres par ville et région
SELECT dl.ville, dl.region, COUNT(*) AS nb_offres
FROM fait_offres f
JOIN dim_lieu dl ON dl.id_lieu = f.id_lieu
GROUP BY dl.ville, dl.region
ORDER BY nb_offres DESC;

-- 4. Top compétences demandées
SELECT dc.libelle, COUNT(*) AS nb_mentions
FROM offre_competence oc
JOIN dim_competence dc ON dc.id_competence = oc.id_competence
GROUP BY dc.libelle
ORDER BY nb_mentions DESC
LIMIT 10;

-- 5. Part des offres CDI vs CDD
SELECT contrat, COUNT(*) AS nb_offres
FROM fait_offres
GROUP BY contrat
ORDER BY nb_offres DESC;

-- 6. Distribution par niveau d'études
SELECT niveau_etudes, COUNT(*) AS nb_offres
FROM fait_offres
GROUP BY niveau_etudes
ORDER BY nb_offres DESC;

-- 7. Salaire par entreprise
SELECT de.nom, AVG((f.salaire_min_mad + f.salaire_max_mad) / 2.0) AS salaire_moyen
FROM fait_offres f
JOIN dim_entreprise de ON de.id_entreprise = f.id_entreprise
GROUP BY de.nom
ORDER BY salaire_moyen DESC;

-- 8. Drill-down par secteur et ville
SELECT ds.secteur, dl.ville, COUNT(*) AS nb_offres
FROM fait_offres f
JOIN dim_secteur ds ON ds.id_secteur = f.id_secteur
JOIN dim_lieu dl ON dl.id_lieu = f.id_lieu
GROUP BY ds.secteur, dl.ville
ORDER BY ds.secteur, nb_offres DESC;

-- 9. Analyse des compétences obligatoires
SELECT dc.libelle, COUNT(*) AS nb_offres_obligatoires
FROM offre_competence oc
JOIN dim_competence dc ON dc.id_competence = oc.id_competence
WHERE oc.est_obligatoire = TRUE
GROUP BY dc.libelle
ORDER BY nb_offres_obligatoires DESC;

-- 10. Coût salarial moyen par région
SELECT dl.region, AVG((f.salaire_min_mad + f.salaire_max_mad) / 2.0) AS salaire_moyen
FROM fait_offres f
JOIN dim_lieu dl ON dl.id_lieu = f.id_lieu
GROUP BY dl.region
ORDER BY salaire_moyen DESC;
