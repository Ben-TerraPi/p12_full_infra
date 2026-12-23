-- Activités générées en direct (mode live pour la démo)
select
    a.id_activite,
    a.date_debut at time zone 'Europe/Paris' as horodatage,
    a.id_salarie,
    d.bu,
    a.type_activite,
    round(a.distance_m / 1000.0, 1) as distance_km,
    round(a.duree_s / 60.0) as duree_minutes,
    a.commentaire,
    a.slack_envoye
from {{ source('clean', 'fact_activite') }} a
join {{ source('clean', 'dim_salarie') }} d using (id_salarie)
where a.source = 'live'
order by a.date_debut desc