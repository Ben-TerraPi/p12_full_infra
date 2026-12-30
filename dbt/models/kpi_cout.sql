-- Coût des deux avantages par BU (colonnes additives : les totaux se calculent dans Superset).
select
    bu,
    count(*) as nb_salaries,
    sum(salaire_brut) as masse_salariale,
    count(*) filter (where eligible_prime) as nb_beneficiaires_prime,
    sum(montant_prime) as cout_prime,
    count(*) filter (where eligible_bien_etre) as nb_beneficiaires_bien_etre,
    sum(jours_accordes) as jours_bien_etre,
    sum(cout_jours) as cout_jours,
    sum(montant_prime) + sum(cout_jours) as cout_total,
    round(100 * (sum(montant_prime) + sum(cout_jours)) / sum(salaire_brut), 2) as part_masse_salariale_pct,
    max(taux_prime) as taux_prime
from {{ ref('eligibilite_salarie') }}
group by bu
