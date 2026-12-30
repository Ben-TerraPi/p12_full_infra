-- Pratique sportive par mois, BU et type d'activité.
select
    date_trunc('month', a.date_debut at time zone 'Europe/Paris')::date as mois,
    d.bu,
    a.type_activite,
    count(*) as nb_activites,
    count(distinct a.id_salarie) as nb_salaries_actifs,
    round(sum(a.distance_m) / 1000.0, 1) as distance_km,
    round(sum(a.duree_s) / 3600.0, 1) as duree_h
from {{ source('clean', 'fact_activite') }} a
join {{ source('clean', 'dim_salarie') }} d using (id_salarie)
group by 1, 2, 3
