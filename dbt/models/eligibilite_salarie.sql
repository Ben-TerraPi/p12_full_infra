-- Une ligne par salarié : éligibilité et coût des deux avantages.
--   Prime sportive   : mode de déplacement sportif ET distance domicile-travail validée.
--   Journées bien-être : au moins N activités sur les 12 derniers mois.
-- Tous les paramètres viennent de clean.config_parametres (valeur en vigueur aujourd'hui).
with params as (
    select
        max(valeur::numeric) filter (where cle = 'taux_prime') as taux_prime,
        max(valeur::numeric) filter (where cle = 'min_activites_bien_etre') as min_activites,
        max(valeur::numeric) filter (where cle = 'jours_bien_etre') as jours,
        max(valeur::numeric) filter (where cle = 'jours_travailles_par_an') as jours_travailles
    from (
        select distinct on (cle) cle, valeur
        from {{ source('clean', 'config_parametres') }}
        where date_effet <= current_date
        order by cle, date_effet desc
    ) en_vigueur
),

activites as (
    select id_salarie, count(*) as nb_activites
    from {{ source('clean', 'fact_activite') }}
    where date_debut >= current_date - interval '12 months'
    group by id_salarie
),

base as (
    select
        d.id_salarie,
        d.bu,
        d.salaire_brut,
        d.moyen_deplacement,
        coalesce(t.statut, 'non_verifiable') as statut_trajet,
        (coalesce(m.eligible_prime, false) and coalesce(t.statut = 'valide', false)) as eligible_prime,
        coalesce(a.nb_activites, 0) as nb_activites_12m
    from {{ source('clean', 'dim_salarie') }} d
    left join {{ source('clean', 'ref_mode_deplacement') }} m using (moyen_deplacement)
    left join {{ source('clean', 'fact_trajet_valide') }} t using (id_salarie)
    left join activites a using (id_salarie)
)

select
    b.id_salarie,
    b.bu,
    b.salaire_brut,
    b.moyen_deplacement,
    b.statut_trajet,
    b.eligible_prime,
    case when b.eligible_prime then round(b.salaire_brut * p.taux_prime, 2) else 0 end as montant_prime,
    b.nb_activites_12m,
    (b.nb_activites_12m >= p.min_activites) as eligible_bien_etre,
    case when b.nb_activites_12m >= p.min_activites then p.jours else 0 end as jours_accordes,
    case
        when b.nb_activites_12m >= p.min_activites
            then round(p.jours * b.salaire_brut / p.jours_travailles, 2)
        else 0
    end as cout_jours,
    p.taux_prime
from base b
cross join params p
